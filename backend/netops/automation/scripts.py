"""Wave 5 脚本库：语法校验、风险扫描与审批流转。

脚本内容只保存在 ``nexora.scripts``，不在 Django 侧另建模型。写操作由本
模块显式提交；审批人必须来自 Django 账号，并在 nexora.users 中落到同一桥接
身份，保证审计与作业执行引用一致。
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import datetime, timezone

from netops.core.db import engine_connection

SCRIPT_TYPES = ('shell', 'python', 'cli')
SCRIPT_TYPE_LABELS = {'shell': 'Shell', 'python': 'Python', 'cli': 'CLI 命令集'}
SCRIPT_STATUSES = ('draft', 'pending_audit', 'released', 'rejected')
SCRIPT_STATUS_LABELS = {
    'draft': '草稿',
    'pending_audit': '待审批',
    'released': '已发布',
    'rejected': '已驳回',
}
SCRIPT_ID_RE = re.compile(r'^[a-zA-Z0-9_-]+$')

PLATFORM_GROUPS = {
    'linux': ('linux', 'ubuntu', 'centos', 'debian', 'redhat'),
    'cisco': ('cisco_ios', 'cisco_nxos', 'cisco_xr', 'cisco_asa', 'cisco'),
    'huawei': ('huawei_vrp', 'huawei_vrpv8', 'huawei'),
    'h3c': ('h3c_comware', 'h3c'),
    'juniper': ('juniper_junos', 'juniper'),
    'arista': ('arista_eos', 'arista'),
    'ruijie': ('ruijie_rgos', 'ruijie'),
}
SERVER_PLATFORMS = ('linux', 'ubuntu', 'centos', 'debian', 'redhat', 'windows')


def platform_matches(script_platform, device_platform):
    """脚本平台是否适用于设备平台；脚本未声明平台时视为通用。"""
    script_platform = str(script_platform or '').strip().lower()
    device_platform = str(device_platform or '').strip().lower()
    if not script_platform or script_platform in ('all', 'any', 'mixed'):
        return True
    if not device_platform:
        return False
    if device_platform == script_platform:
        return True
    group = PLATFORM_GROUPS.get(script_platform)
    if group:
        return device_platform in group
    return device_platform.startswith(f'{script_platform}_') or device_platform.startswith(script_platform)


CREATE_FIELDS = (
    'name', 'platform', 'description', 'content', 'script_type', 'category',
    'version', 'approver_username', 'parent_script_id',
)
UPDATE_FIELDS = (
    'name', 'platform', 'description', 'content', 'script_type', 'category',
    'version', 'approver_username',
)

_HIGH_RISK_PATTERNS = (
    (r'(?i)\brm\s+-[a-z]*r[a-z]*f\b|\brm\s+-[a-z]*f[a-z]*r\b', '强制递归删除文件 (rm -rf)'),
    (r'(?i)\bmkfs(?:\.[a-z0-9]+)?\b', '格式化磁盘分区 (mkfs)'),
    (r'(?i)\bdd\s+if=.*\bof=/dev/', '直接覆写块设备 (dd of=/dev/)'),
    (r'(?i)\b(?:reboot|shutdown|poweroff|halt|init\s+[06])\b', '主机重启或关机指令'),
    (
        r'(?i)\breset\s+saved-configuration\b|\bwrite\s+erase\b|\berase\s+startup-config\b',
        '清空网络设备启动配置',
    ),
    (r'(?i)\b(?:reload|format\s+flash:|delete\s+/unreserved)\b', '网络设备重启或不可恢复删除'),
    (r'(?i)\biptables\s+-F\b|\bufw\s+disable\b', '清空或关闭主机防火墙'),
)

_MEDIUM_RISK_PATTERNS = (
    (r'(?i)\bdisplay\s+ip\s+routing-table\s+verbose\b', '拉取全量详细路由表（大网易超时）'),
    (r'(?i)\bsystemctl\s+(?:stop|restart|disable)\b|\bservice\s+\S+\s+(?:stop|restart)\b', '停止或重启系统服务'),
    (r'(?i)\bkill\s+-9\b|\bpkill\s+-9\b', '强制终止进程 (kill -9)'),
    (r'(?i)^\s*(?:system-view|configure\s+terminal)\b', '进入网络设备配置视图'),
)


class ScriptConflict(Exception):
    """脚本状态冲突（HTTP 409）。"""

    status_code = 409


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def content_hash(content):
    return hashlib.sha256(str(content or '').encode('utf-8')).hexdigest()


# ──────────────────────────────────────────────
# 校验与风险扫描（纯函数）
# ──────────────────────────────────────────────

def scan_risks(content):
    """按高危/中危模式扫描脚本内容；注释行不参与判定。"""
    text = str(content or '')
    effective = '\n'.join(
        line for line in text.splitlines() if not line.lstrip().startswith('#')
    )
    high_hits = [label for pattern, label in _HIGH_RISK_PATTERNS if re.search(pattern, effective, re.MULTILINE)]
    medium_hits = [label for pattern, label in _MEDIUM_RISK_PATTERNS if re.search(pattern, effective, re.MULTILINE)]
    if high_hits:
        return {'risk_level': 'high', 'risk_findings': high_hits + medium_hits}
    if medium_hits:
        return {'risk_level': 'medium', 'risk_findings': medium_hits}
    return {'risk_level': 'low', 'risk_findings': []}


def _validate_shell_syntax(content):
    """Shell 轻量语法检查：引号、Heredoc 与流程块配对。"""
    errors = []
    in_heredoc = None
    quote = None
    quote_start_line = 0
    if_depth = loop_depth = case_depth = 0

    for lineno, raw_line in enumerate(content.splitlines(), 1):
        stripped = raw_line.strip()
        if in_heredoc is not None:
            if stripped == in_heredoc:
                in_heredoc = None
            continue
        if quote is None and (not stripped or stripped.startswith('#')):
            continue

        escaped = False
        cleaned_chars = []
        for ch in raw_line:
            if quote is None and ch == '#':
                break
            if escaped:
                escaped = False
                continue
            if ch == '\\' and quote != "'":
                escaped = True
                continue
            if quote is None:
                if ch in ("'", '"'):
                    quote = ch
                    quote_start_line = lineno
                    cleaned_chars.append(' ')
                else:
                    cleaned_chars.append(ch)
            else:
                if ch == quote:
                    quote = None
                    cleaned_chars.append(' ')
        cleaned = ''.join(cleaned_chars)

        if quote is None:
            heredoc = re.search(r'''<<-?\s*['"]?([A-Za-z_][A-Za-z0-9_]*)['"]?''', raw_line)
            if heredoc and not re.search(r'<<<', raw_line):
                in_heredoc = heredoc.group(1)

        tokens = re.findall(
            r'(?:^|[;&|()]\s*|\s)(if|fi|for|while|until|done|case|esac)(?=$|[;&|()\s])',
            cleaned,
        )
        for token in tokens:
            if token == 'if':
                if_depth += 1
            elif token == 'fi':
                if_depth -= 1
                if if_depth < 0:
                    errors.append(f'Shell 语法错误（第 {lineno} 行）：出现多余的 fi（缺少匹配的 if）')
                    if_depth = 0
            elif token in ('for', 'while', 'until'):
                loop_depth += 1
            elif token == 'done':
                loop_depth -= 1
                if loop_depth < 0:
                    errors.append(f'Shell 语法错误（第 {lineno} 行）：出现多余的 done（缺少匹配的 for/while/until）')
                    loop_depth = 0
            elif token == 'case':
                case_depth += 1
            elif token == 'esac':
                case_depth -= 1
                if case_depth < 0:
                    errors.append(f'Shell 语法错误（第 {lineno} 行）：出现多余的 esac（缺少匹配的 case）')
                    case_depth = 0

    if quote is not None:
        errors.append(f'Shell 语法错误（第 {quote_start_line} 行起）：引号 {quote} 未闭合')
    if in_heredoc is not None:
        errors.append(f'Shell 语法错误：Heredoc 区块 <<{in_heredoc} 未闭合')
    if if_depth > 0:
        errors.append(f'Shell 语法错误：有 {if_depth} 个 if 语句缺少闭合的 fi')
    if loop_depth > 0:
        errors.append(f'Shell 语法错误：有 {loop_depth} 个循环语句缺少闭合的 done')
    if case_depth > 0:
        errors.append(f'Shell 语法错误：有 {case_depth} 个 case 语句缺少闭合的 esac')
    return errors


def validate_syntax(content, script_type='shell'):
    """返回 ``(errors, warnings)``；未知类型按 shell 处理。"""
    errors = []
    warnings = []
    script_type = str(script_type or 'shell').strip().lower()
    text = str(content or '')
    if not text.strip():
        return ['脚本内容不能为空'], []

    if script_type == 'python':
        try:
            ast.parse(text)
        except SyntaxError as exc:
            line_hint = f'第 {exc.lineno} 行' if exc.lineno else '未知行'
            errors.append(f'Python 语法错误（{line_hint}）：{exc.msg}')
    elif script_type == 'cli':
        lines = [
            line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith('#')
        ]
        if not lines:
            errors.append('CLI 命令集至少需要包含一条可执行命令')
        for index, line in enumerate(lines, 1):
            if re.search(r'(?i)(?:y/n|\[y/n\])', line):
                warnings.append(f'第 {index} 行可能触发交互确认提示：{line}')
    else:
        errors.extend(_validate_shell_syntax(text))
        if not text.lstrip().startswith('#!'):
            warnings.append('建议在首行添加 Shebang（如 #!/bin/bash）以明确解释器')
    return errors, warnings


def validate_output(sample_output, contract):
    """按运维定义的输出契约校验样例 stdout。"""
    config = contract if isinstance(contract, dict) else {}
    fmt = str(config.get('format') or 'any').strip().lower()
    must_contain = [str(item).strip() for item in (config.get('must_contain') or []) if str(item).strip()]
    must_not_contain = [str(item).strip() for item in (config.get('must_not_contain') or []) if str(item).strip()]
    regex_pattern = str(config.get('regex') or '').strip()

    text = str(sample_output or '')
    checks = []
    passed = True

    if fmt == 'json':
        try:
            json.loads(text)
            checks.append({'rule': 'JSON 格式校验', 'passed': True, 'detail': '输出为合法 JSON'})
        except Exception as exc:  # noqa: BLE001 - 解析失败就是校验失败
            passed = False
            checks.append({'rule': 'JSON 格式校验', 'passed': False, 'detail': f'JSON 解析失败：{exc}'})
    elif fmt == 'key_value':
        kv_lines = [
            line for line in text.splitlines()
            if re.match(r'^\s*[A-Za-z0-9_.-]+\s*[:=]\s*.+$', line)
        ]
        ok = len(kv_lines) > 0
        if not ok:
            passed = False
        checks.append({
            'rule': 'KEY=VALUE / KEY:VALUE 键值校验',
            'passed': ok,
            'detail': f'识别到 {len(kv_lines)} 行键值指标' if ok else '未识别到任何 KEY=VALUE 或 KEY:VALUE 格式行',
        })
    elif fmt == 'numeric':
        match = re.search(r'(?m)^\s*(?:[A-Za-z0-9_]+[:=]\s*)?(-?\d+(?:\.\d+)?)\s*$', text)
        ok = match is not None
        if not ok:
            passed = False
        checks.append({
            'rule': '纯数值指标校验',
            'passed': ok,
            'detail': f'提取到数值：{match.group(1)}' if ok else '未提取到合法数值输出（如 42.50 或 KEY:42.50）',
        })

    for keyword in must_contain:
        ok = keyword in text
        if not ok:
            passed = False
        checks.append({
            'rule': f'必须包含关键字「{keyword}」',
            'passed': ok,
            'detail': '命中' if ok else f'输出中缺少「{keyword}」',
        })

    for keyword in must_not_contain:
        ok = keyword.lower() not in text.lower()
        if not ok:
            passed = False
        checks.append({
            'rule': f'禁止包含异常词「{keyword}」',
            'passed': ok,
            'detail': '未触发异常词' if ok else f'检测到异常关键词「{keyword}」',
        })

    if regex_pattern:
        try:
            ok = re.search(regex_pattern, text, re.MULTILINE) is not None
            if not ok:
                passed = False
            checks.append({
                'rule': f'正则匹配 /{regex_pattern}/',
                'passed': ok,
                'detail': '正则匹配成功' if ok else '输出未匹配指定正则表达式',
            })
        except re.error as exc:
            passed = False
            checks.append({'rule': '正则表达式合法性', 'passed': False, 'detail': f'正则语法错误：{exc}'})

    return {'passed': passed, 'checks': checks}


def validate_script(payload):
    """组合语法、风险与输出契约校验，供编辑器实时调用。"""
    data = payload or {}
    content = str(data.get('content') or '')
    script_type = str(data.get('script_type') or 'shell').strip().lower()
    if script_type not in SCRIPT_TYPES:
        raise ValueError(f'未知脚本类型: {script_type}')
    syntax_errors, syntax_warnings = validate_syntax(content, script_type)
    risk = scan_risks(content)
    output_result = None
    if data.get('sample_output') is not None and data.get('output_contract') is not None:
        output_result = validate_output(
            str(data.get('sample_output') or ''), data.get('output_contract')
        )
    return {
        'valid': len(syntax_errors) == 0 and (output_result['passed'] if output_result is not None else True),
        'syntax_errors': syntax_errors,
        'syntax_warnings': syntax_warnings,
        'risk_level': risk['risk_level'],
        'risk_findings': risk['risk_findings'],
        'output_validation': output_result,
    }


# ──────────────────────────────────────────────
# 查询
# ──────────────────────────────────────────────

def _enrich(row):
    item = dict(row)
    item['content'] = item.get('content') or ''
    item['status_label'] = SCRIPT_STATUS_LABELS.get(str(item.get('status') or ''), item.get('status') or '')
    item['script_type_label'] = SCRIPT_TYPE_LABELS.get(str(item.get('script_type') or ''), item.get('script_type') or '')
    item.update(scan_risks(item.get('content')))
    item.pop('content', None)
    return item


def _filters(*, q='', platform='', category='', script_type='', status='', domain=''):
    clauses = []
    params = []
    q = str(q or '').strip()
    if q:
        fuzzy = f'%{q.lower()}%'
        clauses.append("(LOWER(id) LIKE ? OR LOWER(name) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)")
        params.extend([fuzzy, fuzzy, fuzzy])

    platform = str(platform or '').strip().lower()
    if platform and platform not in ('all', 'any'):
        values = PLATFORM_GROUPS.get(platform, (platform,))
        placeholders = ','.join('?' for _ in values)
        clauses.append(f"LOWER(COALESCE(platform, '')) IN ({placeholders})")
        params.extend(values)

    category = str(category or '').strip().lower()
    if category and category not in ('all', 'any'):
        if category == 'inspection':
            clauses.append("LOWER(COALESCE(category, '')) IN ('inspection', 'standard')")
        elif category == 'system':
            clauses.append(
                "(LOWER(COALESCE(submitter_name, '')) = 'system' OR LOWER(COALESCE(author, '')) = 'system')"
            )
        else:
            clauses.append("LOWER(COALESCE(category, '')) = ?")
            params.append(category)

    script_type = str(script_type or '').strip().lower()
    if script_type and script_type not in ('all', 'any'):
        if script_type not in SCRIPT_TYPES:
            raise ValueError(f'未知脚本类型: {script_type}')
        clauses.append("LOWER(COALESCE(script_type, '')) = ?")
        params.append(script_type)

    status = str(status or '').strip().lower()
    if status and status not in ('all', 'any'):
        if status not in SCRIPT_STATUSES:
            raise ValueError(f'未知脚本状态: {status}')
        clauses.append("LOWER(COALESCE(status, '')) = ?")
        params.append(status)

    domain = str(domain or '').strip().lower()
    server_placeholders = ','.join('?' for _ in SERVER_PLATFORMS)
    if domain == 'network':
        clauses.append(
            f"(LOWER(COALESCE(platform, '')) NOT IN ({server_placeholders}) "
            "OR LOWER(COALESCE(id, '')) LIKE '%network%')"
        )
        params.extend(SERVER_PLATFORMS)
    elif domain == 'server':
        clauses.append(
            f"(LOWER(COALESCE(platform, '')) IN ({server_placeholders}) "
            "AND LOWER(COALESCE(id, '')) NOT LIKE '%network%')"
        )
        params.extend(SERVER_PLATFORMS)
    return clauses, params


def list_scripts(*, q='', platform='', category='', script_type='', status='', domain='', page=1, page_size=20):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    clauses, params = _filters(
        q=q, platform=platform, category=category,
        script_type=script_type, status=status, domain=domain,
    )
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        total_row = conn.execute(f'SELECT COUNT(*) AS total FROM scripts{where}', tuple(params)).fetchone()
        total = int(dict(total_row).get('total') or 0) if total_row else 0
        rows = conn.execute(
            f'SELECT * FROM scripts{where} ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?',
            tuple(params + [page_size, (page - 1) * page_size]),
        ).fetchall()
    return {
        'items': [_enrich(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def summary():
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT status, COUNT(*) AS count FROM scripts GROUP BY status'
        ).fetchall()
    by_status = {}
    total = 0
    for row in rows:
        item = dict(row)
        count = int(item.get('count') or 0)
        by_status[str(item.get('status') or 'draft')] = count
        total += count
    return {'total': total, 'by_status': by_status}


def get_script(script_id):
    script_id = str(script_id or '').strip()
    if not script_id:
        raise ValueError('脚本 ID 不能为空')
    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM scripts WHERE id = ?', (script_id,)).fetchone()
    if not row:
        raise LookupError('脚本不存在')
    item = dict(row)
    item['content'] = item.get('content') or ''
    item['status_label'] = SCRIPT_STATUS_LABELS.get(str(item.get('status') or ''), item.get('status') or '')
    item['script_type_label'] = SCRIPT_TYPE_LABELS.get(str(item.get('script_type') or ''), item.get('script_type') or '')
    item.update(scan_risks(item.get('content')))
    return item


# ──────────────────────────────────────────────
# 审批人
# ──────────────────────────────────────────────

def list_approvers():
    """列出可担任脚本审批人的 Django 账号。"""
    from django.contrib.auth import get_user_model

    from netops.core.users import netops_role, netops_user_id
    from rbac.services import user_has_permissions

    items = []
    for user in get_user_model().objects.filter(is_active=True).order_by('username'):
        if not user_has_permissions(user, ['netops.script.approve']):
            continue
        items.append({
            'id': netops_user_id(user.get_username()),
            'username': user.get_username(),
            'role': netops_role(user),
        })
    return {'items': items}


def _resolve_approver(username, requester_id):
    username = str(username or '').strip()
    if not username:
        raise ValueError('请选择脚本审批人')
    from django.contrib.auth import get_user_model

    from netops.core.users import netops_user_id, sync_netops_user
    from rbac.services import user_has_permissions

    user = get_user_model().objects.filter(username=username, is_active=True).first()
    if user is None:
        raise ValueError('审批人必须是有效账号')
    if not user_has_permissions(user, ['netops.script.approve']):
        raise ValueError('审批人缺少脚本审批权限')
    approver_id = sync_netops_user(user)
    if approver_id == str(requester_id or ''):
        raise PermissionError('审批回避原则：审核人不能是提单人本人')
    return {'id': approver_id, 'username': user.get_username()}


# ──────────────────────────────────────────────
# 写入
# ──────────────────────────────────────────────

def _normalize_type(value):
    script_type = str(value or 'shell').strip().lower()
    if script_type not in SCRIPT_TYPES:
        raise ValueError(f'未知脚本类型: {script_type}')
    return script_type


def _payload(data, allowed):
    data = data if isinstance(data, dict) else {}
    return {key: data[key] for key in allowed if key in data}


def create_script(payload, *, actor):
    data = payload if isinstance(payload, dict) else {}
    actor_id = str((actor or {}).get('id') or '').strip()
    submitter = str((actor or {}).get('username') or '').strip()
    if not actor_id or not submitter:
        raise PermissionError('脚本操作需要稳定的用户身份')

    script_id = str(data.get('id') or '').strip()
    if not script_id:
        raise ValueError('脚本标识（Code ID）不能为空')
    if not SCRIPT_ID_RE.match(script_id):
        raise ValueError('标识码(Code ID)仅支持英文、数字、下划线和短横线')

    name = str(data.get('name') or '').strip()
    if not name:
        raise ValueError('脚本名称不能为空')
    status = str(data.get('status') or 'draft').strip().lower()
    if status not in ('draft', 'pending_audit'):
        raise ValueError('新脚本必须先保存草稿或提交独立审批')

    script_type = _normalize_type(data.get('script_type'))
    content = str(data.get('content') or '')
    approver_username = ''
    approver_id = ''
    content_sha256 = ''
    if status == 'pending_audit':
        approver = _resolve_approver(data.get('approver_username'), actor_id)
        approver_username = approver['username']
        approver_id = approver['id']
        if not content.strip():
            raise ValueError('提交审批的脚本内容不能为空')
        syntax_errors, _warnings = validate_syntax(content, script_type)
        if syntax_errors:
            raise ValueError('；'.join(syntax_errors))
        content_sha256 = content_hash(content)

    now = now_iso()
    try:
        with engine_connection() as conn:
            conn.execute(
                '''
                INSERT INTO scripts (
                    id, name, platform, description, content,
                    script_type, category, author, version, status,
                    submitter_id, submitter_name, approver_username, created_at, updated_at,
                    created_by_id, tenant_id, approver_id, approved_by_id, content_sha256,
                    parent_script_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    script_id,
                    name,
                    str(data.get('platform') or '').strip(),
                    str(data.get('description') or '').strip(),
                    content,
                    script_type,
                    str(data.get('category') or 'custom').strip() or 'custom',
                    submitter,
                    str(data.get('version') or 'v1.0.0').strip() or 'v1.0.0',
                    status,
                    actor_id,
                    submitter,
                    approver_username,
                    now,
                    now,
                    actor_id,
                    'tenant-default',
                    approver_id,
                    '',
                    content_sha256,
                    str(data.get('parent_script_id') or '').strip(),
                ),
            )
            conn.commit()
    except Exception as exc:  # noqa: BLE001 - 唯一键冲突转 409
        if 'unique' in str(exc).lower() or 'duplicate' in str(exc).lower():
            raise FileExistsError(f'脚本标识已存在: {script_id}') from exc
        raise
    return {'success': True, 'id': script_id, 'status': status}


def update_script(script_id, payload, *, actor, can_admin=False):
    """编辑草稿或驳回脚本；提交审批时校验审批人、语法与内容快照。"""
    script_id = str(script_id or '').strip()
    data = payload if isinstance(payload, dict) else {}
    actor_id = str((actor or {}).get('id') or '').strip()
    actor_name = str((actor or {}).get('username') or '').strip()
    if not actor_id:
        raise PermissionError('脚本操作需要稳定的用户身份')

    fields = _payload(data, UPDATE_FIELDS)
    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM scripts WHERE id = ?', (script_id,)).fetchone()
        if not row:
            raise LookupError('脚本不存在')
        current = dict(row)
        current_status = str(current.get('status') or 'draft').strip().lower()
        target_status = str(data.get('status') or current_status).strip().lower()

        if current_status == 'released':
            raise ScriptConflict('已发布脚本不可修改；请以新脚本 ID 提交新版本')
        if current_status not in ('draft', 'rejected'):
            raise ScriptConflict('待审批脚本只能由指定审批人批准或驳回')

        if not can_admin and str(current.get('created_by_id') or '') != actor_id:
            raise PermissionError('只有脚本提交人或管理员可以编辑草稿')
        if target_status not in ('draft', 'pending_audit'):
            raise ValueError('草稿必须先提交独立审批，不能直接发布')

        script_type = _normalize_type(fields.get('script_type', current.get('script_type')))
        content = str(fields.get('content', current.get('content')) or '')
        approver_username = ''
        approver_id = ''
        content_sha256 = ''
        if target_status == 'pending_audit':
            approver = _resolve_approver(
                fields.get('approver_username') or current.get('approver_username') or '',
                actor_id,
            )
            if not content.strip():
                raise ValueError('提交审批的脚本内容不能为空')
            syntax_errors, _warnings = validate_syntax(content, script_type)
            if syntax_errors:
                raise ValueError('；'.join(syntax_errors))
            approver_username = approver['username']
            approver_id = approver['id']
            content_sha256 = content_hash(content)

        updated = {
            'name': str(fields.get('name', current.get('name')) or '').strip(),
            'platform': str(fields.get('platform', current.get('platform')) or '').strip(),
            'description': str(fields.get('description', current.get('description')) or '').strip(),
            'content': content,
            'script_type': script_type,
            'category': str(fields.get('category', current.get('category')) or 'custom').strip() or 'custom',
            'version': str(fields.get('version', current.get('version')) or 'v1.0.0').strip() or 'v1.0.0',
            'status': target_status,
            'approver_username': approver_username,
            'approver_id': approver_id,
            'approved_by_id': '',
            'content_sha256': content_sha256,
            'rejected_reason': '',
            'updated_at': now_iso(),
        }
        if not updated['name']:
            raise ValueError('脚本名称不能为空')
        conn.execute(
            'UPDATE scripts SET ' + ', '.join(f'{key} = ?' for key in updated) + ' WHERE id = ?',
            (*updated.values(), script_id),
        )
        conn.commit()

    return {
        'success': True,
        'id': script_id,
        'status': target_status,
        'submitted': target_status == 'pending_audit',
        'action': 'submit' if target_status == 'pending_audit' else 'update',
        'actor': actor_name,
    }


def review_script(script_id, payload, *, actor, can_admin=False):
    """指定审批人批准或驳回待审批脚本。"""
    script_id = str(script_id or '').strip()
    data = payload if isinstance(payload, dict) else {}
    actor_id = str((actor or {}).get('id') or '').strip()
    if not actor_id:
        raise PermissionError('脚本审批需要稳定的用户身份')
    action = str(data.get('action') or '').strip().lower()
    if action not in ('approve', 'reject'):
        raise ValueError('审批动作只能是 approve 或 reject')
    reason = str(data.get('reason') or '').strip()[:2000]
    if action == 'reject' and not reason:
        raise ValueError('驳回必须填写原因')

    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM scripts WHERE id = ?', (script_id,)).fetchone()
        if not row:
            raise LookupError('脚本不存在')
        current = dict(row)
        if str(current.get('status') or '').strip().lower() != 'pending_audit':
            raise ScriptConflict('只有待审批脚本可以审批')
        approver_id = str(current.get('approver_id') or '')
        if approver_id != actor_id and not can_admin:
            raise PermissionError('当前账号不是该脚本的指定审批人')
        actual_hash = content_hash(current.get('content'))
        if actual_hash != str(current.get('content_sha256') or ''):
            raise ScriptConflict('待审批脚本内容与提交快照不一致，必须重新提交')

        target_status = 'released' if action == 'approve' else 'rejected'
        conn.execute(
            '''
            UPDATE scripts
               SET status = ?, approved_by_id = ?, rejected_reason = ?, updated_at = ?
             WHERE id = ?
            ''',
            (
                target_status,
                actor_id if action == 'approve' else '',
                '' if action == 'approve' else reason,
                now_iso(),
                script_id,
            ),
        )
        conn.commit()
    return {
        'success': True,
        'id': script_id,
        'status': target_status,
        'action': action,
        'content_sha256': content_hash(current.get('content')),
    }


def delete_script(script_id, *, can_admin=False):
    script_id = str(script_id or '').strip()
    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM scripts WHERE id = ?', (script_id,)).fetchone()
        if not row:
            raise LookupError('脚本不存在')
        current = dict(row)
        status = str(current.get('status') or '').strip().lower()
        if status in ('released', 'pending_audit') and not can_admin:
            raise PermissionError('已发布或待审批脚本只能由管理员删除')
        conn.execute('DELETE FROM scripts WHERE id = ?', (script_id,))
        conn.commit()
    return {'success': True, 'id': script_id, 'name': current.get('name') or script_id}