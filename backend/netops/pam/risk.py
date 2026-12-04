"""PAM 命令风险解释与行为分析。

命令风险等级、动作分类与策略判定已由引擎 ``pam_audit_service`` 在写入
``pam_command_events`` 时算好；本模块只做只读聚合，把等级翻译成中文解释，
并从会话内命令序列识别被阻断、待确认、重复执行、配置密集等行为模式。
"""
from __future__ import annotations

import json

from netops.core.db import engine_connection

RISK_LEVELS = ('L1', 'L2', 'L3', 'L4')
LEVEL_BANDS = {'L1': 'low', 'L2': 'medium', 'L3': 'high', 'L4': 'critical'}
SEVERITY_RANK = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1, 'info': 0}
MAX_SESSION_COMMANDS = 500
MAX_COMMAND_EVENT_ID = 128
DEFAULT_TENANT = 'tenant-default'

ACTION_LABELS = {
    'CREDENTIAL_INPUT': '凭据输入',
    'DESTRUCTIVE_CHANGE': '破坏性变更',
    'CONFIG_CHANGE': '配置变更',
    'READ_FULL_CONFIGURATION': '完整配置读取',
    'READ_OPERATIONAL_STATE': '只读运维',
    'OTHER_COMMAND': '未分类命令',
    'EMPTY': '空命令',
}

ACTION_EXPLANATIONS = {
    'CREDENTIAL_INPUT': '命令疑似包含明文口令或密钥，引擎按 L4 阻断，避免凭据进入审计与录像。',
    'DESTRUCTIVE_CHANGE': '重启、格式化、删除或清空类命令可能造成业务中断，引擎按 L4 阻断。',
    'CONFIG_CHANGE': '配置变更会改变设备行为，L3 级命令通常需要变更窗口或审批确认。',
    'READ_FULL_CONFIGURATION': '读取完整配置可能暴露拓扑、地址与凭据，L3 级命令需要确认。',
    'READ_OPERATIONAL_STATE': '只读运维查询，仅记录命令，不改变设备状态。',
    'OTHER_COMMAND': '未命中已知动作分类，按 L2 记录并建议人工复核。',
    'EMPTY': '空命令不计入风险分析。',
}


def _level(value):
    code = str(value or '').upper()
    return code if code in RISK_LEVELS else 'L1'


def _dimensions(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _action(value):
    action = str(value or '').strip().upper()
    return action if action in ACTION_LABELS else 'OTHER_COMMAND'


def explain_command(action, dimensions=None):
    """返回单条命令的中文风险解释；风险维度作为补充说明。"""
    action = _action(action)
    explanation = ACTION_EXPLANATIONS.get(action, ACTION_EXPLANATIONS['OTHER_COMMAND'])
    dimensions = dimensions if isinstance(dimensions, dict) else {}
    notes = []
    repeats = dimensions.get('history_repeats')
    try:
        repeats = int(repeats or 0)
    except (TypeError, ValueError):
        repeats = 0
    if repeats > 0:
        notes.append(f'会话内重复 {repeats} 次')
    criticality = str(dimensions.get('asset_criticality') or '')
    if criticality in {'critical', 'high'}:
        notes.append(f'资产重要度 {criticality}')
    context = str(dimensions.get('context') or '')
    if context and context not in {'normal', 'approved', 'change_window'}:
        notes.append(f'上下文 {context}')
    elif context == 'change_window':
        notes.append('处于变更窗口')
    if notes:
        explanation = f'{explanation}（{"；".join(notes)}）'
    return explanation


def _finding(kind, severity, title, detail, items):
    indexes = [item['index'] for item in items]
    samples = [item['text'] for item in items[:5]]
    return {
        'kind': kind,
        'severity': severity,
        'title': title,
        'detail': detail,
        'command_indexes': indexes[:50],
        'command_samples': samples,
    }


def _findings(commands, summary):
    findings = []
    blocked = [item for item in commands if item['policy_decision'] == 'BLOCK']
    pending = [item for item in commands if item['pending_confirmation']]
    destructive = [item for item in commands if item['action'] == 'DESTRUCTIVE_CHANGE']
    credential = [item for item in commands if item['action'] == 'CREDENTIAL_INPUT']
    config = [item for item in commands if item['action'] == 'CONFIG_CHANGE']
    full_config = [item for item in commands if item['action'] == 'READ_FULL_CONFIGURATION']
    unclassified = [item for item in commands if item['action'] == 'OTHER_COMMAND']

    if blocked:
        severity = 'critical' if any(item['level'] == 'L4' for item in blocked) else 'high'
        findings.append(_finding(
            'blocked_commands', severity, f'{len(blocked)} 条命令被策略阻断',
            '引擎在命令进入执行前即判定为高风险，需结合会话上下文复核操作者意图。',
            blocked,
        ))
    if credential:
        findings.append(_finding(
            'credential_input', 'critical', f'{len(credential)} 次疑似凭据输入',
            '命令文本包含口令或密钥特征，已被脱敏；应确认是否存在明文凭据操作习惯。',
            credential,
        ))
    if destructive:
        findings.append(_finding(
            'destructive_commands', 'high', f'{len(destructive)} 条破坏性变更命令',
            '包含重启、删除、格式化等动作，建议核对变更单与业务影响。',
            destructive,
        ))
    if pending:
        findings.append(_finding(
            'pending_confirmation', 'high', f'{len(pending)} 条变更命令仍待确认',
            '这些命令需要审批或人工确认后才能继续，未确认即结束会话可能表示流程未闭环。',
            pending,
        ))
    if len(config) >= 5:
        findings.append(_finding(
            'config_burst', 'high', f'配置变更密集（{len(config)} 条）',
            '单个会话内出现大量配置变更命令，建议核对是否按变更窗口分批执行。',
            config,
        ))
    if full_config:
        findings.append(_finding(
            'full_config_read', 'medium', f'读取完整配置 {len(full_config)} 次',
            '完整配置可能包含地址、邻居与凭据信息，读取行为应可追溯到工单或巡检任务。',
            full_config,
        ))
    repeated = {}
    for item in commands:
        if item['action'] == 'READ_OPERATIONAL_STATE':
            continue
        repeated.setdefault(item['text'].lower(), []).append(item)
    repeats = [items for items in repeated.values() if len(items) >= 3]
    if repeats:
        repeats.sort(key=len, reverse=True)
        top = [items[0] for items in repeats[:5]]
        detail = '；'.join(
            f'「{items[0]["text"]}」{len(items)} 次' for items in repeats[:5]
        )
        severity = 'high' if any(
            item['level'] in {'L3', 'L4'} for items in repeats for item in items
        ) else 'medium'
        findings.append(_finding(
            'repeated_commands', severity, f'{len(repeats)} 组命令重复执行',
            f'{detail}。重复执行可能来自脚本重试，也可能是人工反复尝试，需结合输出复核。',
            [item for items in repeats for item in items][:20] or top,
        ))
    if len(unclassified) >= 3:
        findings.append(_finding(
            'unclassified_commands', 'low', f'{len(unclassified)} 条命令未命中动作分类',
            '未分类命令不会自动阻断，建议补充命令风险规则或人工抽样复核。',
            unclassified,
        ))
    total = summary['total']
    risky = summary['risky']
    if total >= 3 and risky and risky / total >= 0.3:
        findings.append(_finding(
            'risky_ratio', 'high' if risky / total >= 0.5 else 'medium',
            f'高风险命令占比 {risky * 100 // total}%',
            f'{risky}/{total} 条命令为 L3 及以上，会话整体风险偏高。',
            [item for item in commands if item['level'] in {'L3', 'L4'}],
        ))
    findings.sort(key=lambda item: -SEVERITY_RANK.get(item['severity'], 0))
    return findings


def _session_summary(session):
    return {
        'id': str(session.get('id') or ''),
        'target_hostname': str(session.get('target_hostname') or ''),
        'status': str(session.get('status') or ''),
        'risk_level': str(session.get('risk_level') or ''),
        'risk_summary': str(session.get('risk_summary') or ''),
        'command_count': int(session.get('command_count') or 0),
        'started_at': session.get('connected_at') or session.get('created_at'),
        'ended_at': session.get('closed_at'),
    }


def build_analysis(session, rows):
    """聚合命令事件；``session`` 与 ``rows`` 都是数据库行的字典视图。"""
    commands = []
    level_counts = {code: 0 for code in RISK_LEVELS}
    action_counts = {}
    for row in rows:
        text = str(row.get('command_safe') or '').strip()
        if not text:
            continue
        level = _level(row.get('risk_level'))
        action = _action(row.get('canonical_action'))
        dimensions = _dimensions(row.get('risk_dimensions_json'))
        policy = str(row.get('policy_decision') or '').upper()
        confirmation = row.get('confirmation_required')
        pending_confirmation = bool(confirmation) and str(row.get('accepted_state') or '') == 'pending'
        commands.append({
            'index': int(row.get('command_index') or len(commands) + 1),
            'text': text,
            'action': action,
            'action_label': ACTION_LABELS[action],
            'risk_level': level,
            'level': LEVEL_BANDS[level],
            'policy_decision': policy,
            'execution_status': str(row.get('execution_status') or ''),
            'pending_confirmation': pending_confirmation,
            'dimensions': dimensions,
            'explanation': explain_command(action, dimensions),
            'created_at': row.get('created_at'),
        })
        level_counts[level] += 1
        action_counts[action] = action_counts.get(action, 0) + 1
    total = len(commands)
    risky = level_counts['L3'] + level_counts['L4']
    summary = {
        'total': total,
        'levels': level_counts,
        'blocked': sum(1 for item in commands if item['policy_decision'] == 'BLOCK'),
        'pending_confirmation': sum(1 for item in commands if item['pending_confirmation']),
        'risky': risky,
        'risky_ratio': round(risky / total, 4) if total else 0.0,
        'actions': action_counts,
    }
    return {
        'session': _session_summary(session),
        'summary': summary,
        'findings': _findings(commands, summary),
        'commands': commands,
        'truncated': total >= MAX_SESSION_COMMANDS,
    }


def analyze_session(session_id):
    with engine_connection() as conn:
        session = conn.execute(
            'SELECT id, target_hostname, status, risk_level, risk_summary, command_count, '
            'created_at, connected_at, closed_at FROM pam_sessions WHERE id = ?',
            (str(session_id),),
        ).fetchone()
        if not session:
            raise LookupError('PAM 会话不存在')
        rows = conn.execute(
            'SELECT command_index, command_safe, canonical_action, risk_level, '
            'risk_dimensions_json, policy_decision, confirmation_required, accepted_state, '
            'execution_status, created_at FROM pam_command_events '
            'WHERE session_id = ? ORDER BY command_index ASC LIMIT ?',
            (str(session_id), MAX_SESSION_COMMANDS),
        ).fetchall()
    return build_analysis(dict(session), [dict(row) for row in rows])

def _event_dimensions(value):
    if isinstance(value, dict):
        return value
    return {}


def _event_reasons(value):
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item or '').strip()]


def explain_command_event(command_event_id, tenant_id=DEFAULT_TENANT):
    """按命令事件返回引擎的确定性风险解释，只投影白名单字段。"""
    key = str(command_event_id or '').strip()
    if not key:
        raise ValueError('command_event_id 不能为空。')
    if len(key) > MAX_COMMAND_EVENT_ID:
        raise ValueError('command_event_id 不能超过 128 个字符。')
    from netops.engine.services import pam_audit_service

    try:
        payload = pam_audit_service.explain_command_risk(
            command_event_id=key, tenant_id=tenant_id,
        )
    except ValueError as exc:
        raise LookupError('命令事件不存在') from exc
    data = payload if isinstance(payload, dict) else {}
    return {
        'command_event_id': str(data.get('command_event_id') or key),
        'risk_level': str(data.get('risk_level') or '').strip().upper(),
        'policy_decision': str(data.get('policy_decision') or '').strip().upper(),
        'confirmation_required': bool(data.get('confirmation_required')),
        'reasons': _event_reasons(data.get('reasons')),
        'dimensions': _event_dimensions(data.get('dimensions')),
        'generated_by': str(data.get('generated_by') or ''),
    }
