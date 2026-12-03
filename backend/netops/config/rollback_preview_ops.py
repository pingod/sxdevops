"""配置漂移回滚预览。

对齐上游 ``POST /config-drift/rollback-preview``：只生成候选命令、阻断项
与静态风险守卫结果，不写库、不连接设备、不下发配置。外部命令扫描规则
与上游 ``api/change_orders/helpers.py`` 保持同一口径（清空/恢复出厂等
直接阻断，重启/控制面/账号变更要求审批）。
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from .diff_service import compute_diff

RISK_RANK = {'low': 0, 'high': 1, 'critical': 2}
BLOCKED_PATTERNS = (
    (r'\bwrite\s+erase\b', '清空启动配置'),
    (r'\berase\s+startup-config\b', '清空启动配置'),
    (r'\breset\s+saved-configuration\b', '清空已保存配置'),
    (r'\bfactory[- ]?reset\b', '恢复出厂设置'),
    (r'(^|\s)format(\s|$)', '格式化存储'),
    (r'\brm\s+-rf\s+/(?:\s|$)', '递归删除根目录'),
    (r'\bdel\s+/[sq]\b', 'Windows 递归删除'),
)
HIGH_PATTERNS = (
    (r'(^|\s)(reload|reboot)(\s|$)', '设备重启'),
    (r'(^|\s)(shutdown|undo\s+shutdown|no\s+shutdown)(\s|$)', '接口或系统启停'),
    (r'\b(no|undo|delete)\s+(router|protocols?|bgp|ospf|isis|aaa|ssh)\b', '关键控制面删除'),
    (r'\b(access-list|acl|firewall|traffic-policy|route-policy)\b', '安全或路由策略变更'),
    (r'\b(username|local-user|aaa|authentication|authorization)\b', '账号或认证配置变更'),
    (r'\b(management|mgmt|vty|ssh)\b', '管理通道变更'),
)
MAX_SELECTED_LINES = 5000


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _require(value: Any, label: str) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text[:128]


def _selected_lines(value) -> list[int]:
    if value in (None, ''):
        return []
    if not isinstance(value, list):
        raise ValueError('selected_lines 必须是正整数数组。')
    lines = []
    seen = set()
    for raw in value:
        if isinstance(raw, bool):
            raise ValueError('selected_lines 必须是正整数数组。')
        try:
            number = int(raw)
        except (TypeError, ValueError):
            raise ValueError('selected_lines 必须是正整数数组。') from None
        if number < 1:
            raise ValueError('selected_lines 必须是正整数数组。')
        if number in seen:
            continue
        seen.add(number)
        lines.append(number)
    if len(lines) > MAX_SELECTED_LINES:
        raise ValueError(f'selected_lines 一次最多 {MAX_SELECTED_LINES} 行。')
    return lines


def _read_content(snapshot):
    from netops.engine.services.config_snapshot_storage import read_snapshot_content

    return read_snapshot_content(snapshot)


def scan_change_commands(commands, platform: str = '') -> dict[str, Any]:
    """静态扫描候选命令，返回可解释的守卫证据。"""
    flattened = []
    for command in commands or []:
        flattened.extend(str(command or '').splitlines())
    findings = []
    for index, raw_line in enumerate(flattened, start=1):
        line = raw_line.strip()
        if not line or line.startswith(('#', '!', '//')):
            continue
        lowered = line.lower()
        for pattern, reason in BLOCKED_PATTERNS:
            if re.search(pattern, lowered):
                findings.append({
                    'line': index,
                    'command': line,
                    'risk': 'critical',
                    'action': 'block',
                    'reason': reason,
                })
                break
        else:
            for pattern, reason in HIGH_PATTERNS:
                if re.search(pattern, lowered):
                    findings.append({
                        'line': index,
                        'command': line,
                        'risk': 'high',
                        'action': 'require_approval',
                        'reason': reason,
                    })
                    break
    max_risk = max(
        (item['risk'] for item in findings),
        key=lambda value: RISK_RANK[value],
        default='low',
    )
    return {
        'platform': platform or 'unknown',
        'scanned_lines': len(flattened),
        'max_risk': max_risk,
        'blocked': any(item['action'] == 'block' for item in findings),
        'findings': findings,
    }


def preview(conn, data=None) -> dict[str, Any]:
    """生成回滚预览；只读取快照与设备状态，不写库。"""
    data = data if isinstance(data, dict) else {}
    device_id = _require(data.get('device_id'), '设备 ID')
    snapshot_id = _require(data.get('snapshot_id'), '快照 ID')
    selected = _selected_lines(data.get('selected_lines'))

    snapshot = _row(conn.execute(
        'SELECT * FROM config_snapshots WHERE id = ?', (snapshot_id,),
    ).fetchone())
    if not snapshot:
        raise LookupError('快照不存在。')
    if str(snapshot.get('device_id') or '') != device_id:
        raise ValueError('快照不属于该设备。')

    device = _row(conn.execute(
        'SELECT id, hostname, ip_address, platform, status '
        'FROM devices WHERE id = ?',
        (device_id,),
    ).fetchone())
    if not device:
        raise LookupError('设备不存在。')

    current = _row(conn.execute(
        'SELECT * FROM config_snapshots WHERE device_id = ? '
        'ORDER BY "timestamp" DESC LIMIT 1',
        (device_id,),
    ).fetchone())

    baseline_content = _read_content(snapshot)
    if not baseline_content:
        raise ValueError('无法读取目标快照内容。')
    current_content = _read_content(current) if current else ''

    platform = str(device.get('platform') or '')
    blockers = []
    if str(snapshot.get('integrity_status') or 'unknown') != 'verified':
        blockers.append('目标快照尚未通过 SHA-256 完整性校验')
    if not str(device.get('ip_address') or '').strip():
        blockers.append('设备缺少可验证的备用管理地址')
    if str(device.get('status') or '').lower() not in {'online', 'active'}:
        blockers.append('设备当前不是在线状态')

    base = {
        'plan_id': f'recovery-{uuid.uuid4().hex}',
        'device_id': device_id,
        'hostname': str(device.get('hostname') or ''),
        'snapshot_id': snapshot_id,
        'snapshot_hash': str(snapshot.get('raw_hash') or ''),
        'integrity_status': str(snapshot.get('integrity_status') or 'unknown'),
        'blockers': blockers,
        'requires_change_order': True,
        'requires_mfa': True,
        'requires_pre_restore_backup': True,
        'requires_rollback_timer': True,
    }

    if not selected:
        commands = baseline_content.splitlines()
        guard = scan_change_commands(commands, platform)
        return {
            **base,
            'mode': 'full',
            'commands': commands,
            'line_count': len(commands),
            'executable': False,
            'guard': guard,
            'warning': (
                '全量配置不能作为逐行 CLI 直接下发；必须由厂商恢复驱动、'
                '审批工单和恢复保护执行。'
            ),
        }

    diff = compute_diff(current_content, baseline_content)
    commands = []
    line_index = 0
    for block in diff.get('blocks') or []:
        for line in block.get('lines') or []:
            if line.get('type') != 'add':
                continue
            line_index += 1
            if line_index in selected:
                commands.append(str(line.get('content') or '').rstrip())
    guard = scan_change_commands(commands, platform)
    return {
        **base,
        'mode': 'selective',
        'commands': commands,
        'line_count': len(commands),
        'executable': not blockers and not guard['blocked'],
        'guard': guard,
    }
