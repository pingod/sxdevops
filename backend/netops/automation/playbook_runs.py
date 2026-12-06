"""Playbook 实时执行：执行记录、后台运行器与 WebSocket 事件。

一次执行在 Django 进程的后台线程中运行，使用 vendored 引擎的
``AutomationService``（Netmiko/Scrapli）逐条下发命令；命令输出通过
Channels 组播给订阅同一执行记录的 WebSocket，结束后按
``playbook_output_service`` 加密写回 ``playbook_executions.results_encrypted``。

命令输出可能包含设备配置，运行器只把完整结果写入加密列，事件流中仅用于
前端实时展示；列表接口不返回设备输出，详情接口经授权后才解密返回。
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from django.conf import settings

from netops.core.db import engine_connection

logger = logging.getLogger('netops.automation')

MAX_EXECUTION_DEVICES = 200
MAX_EXECUTION_CONCURRENCY = 20
MAX_EXECUTION_VARIABLES = 64
MAX_EVENT_OUTPUT_CHARS = 120_000

PHASES = ('pre_check', 'execute', 'post_check', 'rollback')
OPEN_STATUSES = ('pending', 'running')
# 等待审批的执行尚未启动，但同样允许取消并释放审批门禁。
CANCELLABLE_STATUSES = ('pending', 'running', 'awaiting_approval')
EXECUTION_STATUSES = (
    'awaiting_approval',
    'approval_rejected',
    'pending',
    'running',
    'success',
    'partial_failure',
    'failed',
    'cancelled',
    'dry_run_complete',
)
STATUS_LABELS = {
    'awaiting_approval': '等待审批',
    'approval_rejected': '审批驳回',
    'pending': '等待执行',
    'running': '执行中',
    'success': '成功',
    'partial_failure': '部分失败',
    'failed': '失败',
    'cancelled': '已取消',
    'dry_run_complete': '预演完成',
}
DEVICE_STATUS_LABELS = {
    'success': '成功',
    'partial': '部分失败',
    'failed': '失败',
    'error': '错误',
    'post_check_failed': '检查失败',
    'cancelled': '已取消',
}
# 与上游 engine 的判定保持一致：只有这些前缀的命令按执行模式下发。
SHOW_PREFIXES = (
    'show ', 'display ', 'ping ', 'traceroute ', 'tracert ',
    'dir ', 'more ', 'terminal ', 'debug ', 'undebug ',
)
SAFE_HOST_RE = re.compile(r'[^A-Za-z0-9_.-]+')

_RUNNING_LOCK = threading.Lock()
_RUNNING: dict[str, dict] = {}
_DEVICE_LOCKS: dict[str, threading.Lock] = {}
_DEVICE_LOCKS_GUARD = threading.Lock()
_DB_STATUS_CACHE: dict[str, tuple[float, bool]] = {}
_DB_STATUS_LOCK = threading.Lock()
DB_STATUS_POLL_SECONDS = 2.0


class ExecutionInProgress(RuntimeError):
    """同一执行记录已在运行。"""


class PlaybookExecutionNotFound(LookupError):
    """执行记录不存在。"""


class PlaybookExecutionConflict(RuntimeError):
    """执行记录状态不允许当前操作。"""


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value=None):
    return (value or _now()).isoformat()


def _json_loads(value, fallback):
    if value in (None, ''):
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def _json_dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def group_name(execution_id):
    return f'netops.playbook.{execution_id}'


def _emit(execution_id, event):
    """向执行组播事件；Redis/进程内层都支持 sync_to_async 风格调用。"""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        layer = get_channel_layer()
        if layer is None:
            return
        async_to_sync(layer.group_send)(
            group_name(execution_id),
            {'type': 'execution.event', 'event': dict(event, execution_id=execution_id)},
        )
    except Exception:  # noqa: BLE001 - 事件总线不可用不能中断设备执行
        logger.warning('Playbook execution event delivery failed', exc_info=True)


def _device_lock(device_id):
    with _DEVICE_LOCKS_GUARD:
        return _DEVICE_LOCKS.setdefault(str(device_id), threading.Lock())


# ──────────────────────────────────────────────
# 参数校验（纯函数，便于单测）
# ──────────────────────────────────────────────

def normalize_device_ids(value):
    if not isinstance(value, list) or not value:
        raise ValueError('请选择至少一台目标设备。')
    ids = [str(item or '').strip() for item in value]
    if any(not item for item in ids):
        raise ValueError('目标设备 ID 不能为空。')
    if len(ids) > MAX_EXECUTION_DEVICES:
        raise ValueError(f'一次最多执行 {MAX_EXECUTION_DEVICES} 台设备。')
    if len(set(ids)) != len(ids):
        raise ValueError('目标设备不能重复。')
    return ids


def normalize_variables(value):
    if value in (None, ''):
        return {}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f'变量不是合法 JSON：{exc}') from exc
    if not isinstance(value, dict):
        raise ValueError('变量必须是 JSON 对象。')
    if len(value) > MAX_EXECUTION_VARIABLES:
        raise ValueError(f'变量最多 {MAX_EXECUTION_VARIABLES} 项。')
    normalized = {}
    for key, item in value.items():
        name = str(key or '').strip()
        if not name:
            raise ValueError('变量名不能为空。')
        if isinstance(item, (dict, list)):
            normalized[name] = item
        else:
            normalized[name] = '' if item is None else str(item)
    return normalized


def normalize_concurrency(value):
    if value in (None, ''):
        return 1
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('并发数必须是整数。') from exc
    if not 1 <= number <= MAX_EXECUTION_CONCURRENCY:
        raise ValueError(f'并发数必须在 1–{MAX_EXECUTION_CONCURRENCY} 之间。')
    return number


def normalize_dry_run(value):
    if isinstance(value, bool):
        return value
    if value in (None, ''):
        return False
    text = str(value).strip().lower()
    if text in {'1', 'true', 'yes', 'on'}:
        return True
    if text in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError('dry_run 必须是布尔值。')


def extract_phases(value):
    """从版本定义或场景目录中取出阶段配置。"""
    if not isinstance(value, dict) or not value:
        raise ValueError('Playbook 定义缺少阶段（phases）。')
    if isinstance(value.get('phases'), dict):
        value = value['phases']
    if not isinstance(value, dict):
        raise ValueError('Playbook 定义格式不正确。')
    direct = any(key in value for key in PHASES)
    catalog = any(isinstance(item, dict) and any(key in item for key in PHASES)
                  for item in value.values())
    if not direct and not catalog:
        raise ValueError('Playbook 定义未包含 pre_check/execute/post_check/rollback 阶段。')
    return value


def validate_phases(value, *, allow_raw_commands=False):
    """校验阶段语法；内置场景沿用历史命令步骤，自定义定义只允许受控动作。"""
    from netops.engine.playbook_scenarios import validate_controlled_phases

    phases = extract_phases(value)
    errors = validate_controlled_phases(phases)
    if allow_raw_commands:
        errors = [
            item for item in errors
            if item.get('code') != 'RAW_COMMAND_DISABLED'
        ]
    if errors:
        message = errors[0].get('code') or 'INVALID_PLAYBOOK_DEFINITION'
        raise ValueError(f'Playbook 定义不合法：{message}')
    return phases


def split_phase_steps(steps, variables, device):
    """拆分一条阶段中的命令、平台动作与通知步骤。"""
    from netops.engine.playbook_scenarios import (
        _render_phase_commands,
        select_controlled_steps,
    )

    selected = select_controlled_steps(steps or [], variables=variables, device=device)
    commands = _render_phase_commands(selected, variables)
    actions = []
    notifications = []
    for step in selected:
        if not isinstance(step, dict):
            continue
        code = str(step.get('action_code') or '').strip()
        if code:
            actions.append({
                'action_code': code,
                'parameters': step.get('parameters') if isinstance(step.get('parameters'), dict) else {},
            })
        elif str(step.get('type') or '').strip() == 'notification':
            notifications.append({
                'title': str(step.get('title') or '').strip(),
                'message': str(step.get('message') or '').strip(),
                'severity': str(step.get('severity') or 'info').strip(),
            })
    return commands, actions, notifications


def _needs_config_mode(commands):
    if not commands:
        return False
    return not all(
        any(command.lower().strip().startswith(prefix) for prefix in SHOW_PREFIXES)
        for command in commands
        if command.strip()
    )


def _truncate(text, limit=MAX_EVENT_OUTPUT_CHARS):
    value = str(text or '')
    if len(value) <= limit:
        return value
    return value[:limit] + f'\n...（输出已截断，完整内容见执行详情）'


# ──────────────────────────────────────────────
# 查询
# ──────────────────────────────────────────────

def _decorate(row):
    value = dict(row)
    value['status_label'] = STATUS_LABELS.get(str(value.get('status')), value.get('status') or '')
    value['device_ids'] = _json_loads(value.get('device_ids'), [])
    value['variables'] = _json_loads(value.get('variables'), {})
    value['dry_run'] = bool(value.get('dry_run'))
    value.pop('results_encrypted', None)
    value['results_json'] = '{}'
    value['total_devices'] = int(value.get('total_devices') or 0)
    value['success_count'] = int(value.get('success_count') or 0)
    value['failed_count'] = int(value.get('failed_count') or 0)
    value['partial_count'] = int(value.get('partial_count') or 0)
    value['change_order_id'] = value.get('change_order_id') or ''
    value['change_order_number'] = value.get('change_order_number') or ''
    value['mfa_verified_at'] = value.get('mfa_verified_at') or ''
    value['command_check'] = _json_loads(value.get('command_check_json'), {})
    value.setdefault('approval_total', 0)
    value.setdefault('approval_pending', 0)
    value.setdefault('approval_rejected', 0)
    return value


def list_executions(*, user=None, page=1, page_size=20, status='', q=''):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    where = []
    params = []
    status_text = str(status or '').strip()
    if status_text:
        if status_text not in EXECUTION_STATUSES:
            raise ValueError(f'未知的执行状态：{status_text}')
        where.append('status = ?')
        params.append(status_text)
    keyword = str(q or '').strip()
    if keyword:
        where.append(
            '(LOWER(scenario_id) LIKE ? OR LOWER(scenario_name) LIKE ? '
            'OR LOWER(author) LIKE ? OR LOWER(COALESCE(change_order_number, \'\')) LIKE ?)'
        )
        like = f'%{keyword.lower()}%'
        params.extend([like, like, like, like])
    clause = f"WHERE {' AND '.join(where)}" if where else ''
    with engine_connection() as conn:
        total = int(conn.execute(
            f'SELECT COUNT(*) AS total FROM playbook_executions {clause}', tuple(params)
        ).fetchone()['total'] or 0)
        rows = conn.execute(
            f'''SELECT * FROM playbook_executions {clause}
                 ORDER BY created_at DESC, id DESC
                 LIMIT ? OFFSET ?''',
            (*params, page_size, (page - 1) * page_size),
        ).fetchall()
        counts = _approval_counts(conn, [str(row['id']) for row in rows])
    items = []
    for row in rows:
        item = _decorate(row)
        item.update(counts.get(str(row['id']), {}))
        items.append(item)
    return {
        'items': items,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def _approval_counts(conn, execution_ids):
    """按页汇总审批门禁数量，避免列表接口逐行查询。"""
    if not execution_ids:
        return {}
    placeholders = ','.join('?' for _ in execution_ids)
    rows = conn.execute(
        f'''SELECT execution_id, status, COUNT(*) AS total
              FROM playbook_execution_approvals
             WHERE execution_id IN ({placeholders})
             GROUP BY execution_id, status''',
        tuple(execution_ids),
    ).fetchall()
    counts = {}
    for row in rows:
        entry = counts.setdefault(
            str(row['execution_id']),
            {'approval_total': 0, 'approval_pending': 0, 'approval_rejected': 0},
        )
        amount = int(row['total'] or 0)
        entry['approval_total'] += amount
        if row['status'] == 'PENDING':
            entry['approval_pending'] += amount
        elif row['status'] == 'REJECTED':
            entry['approval_rejected'] += amount
    return counts


def _load_execution(conn, execution_id):
    row = conn.execute(
        'SELECT * FROM playbook_executions WHERE id = ?', (str(execution_id),)
    ).fetchone()
    return dict(row) if row else None


APPROVAL_SELECT_COLUMNS = (
    'id, execution_id, step_path, title, message, required_role, status, '
    'requested_by, requested_by_username, requested_by_role, decided_by, '
    'decided_by_username, decision_reason, created_at, decided_at, updated_at'
)


def _load_approval_rows(conn, execution_id):
    rows = conn.execute(
        f'''SELECT {APPROVAL_SELECT_COLUMNS}
              FROM playbook_execution_approvals
             WHERE execution_id = ?
             ORDER BY created_at, step_path''',
        (str(execution_id),),
    ).fetchall()
    return [dict(row) for row in rows]


def load_execution_record(execution_id):
    with engine_connection() as conn:
        return _load_execution(conn, execution_id)


def get_execution(execution_id, *, user=None):
    with engine_connection() as conn:
        row = _load_execution(conn, execution_id)
        approvals = (
            _load_approval_rows(conn, execution_id) if row else []
        )
    if not row:
        return None
    payload = _decorate(row)
    payload['approvals'] = approvals
    payload['approval_total'] = len(approvals)
    payload['approval_pending'] = sum(
        1 for item in approvals if item.get('status') == 'PENDING'
    )
    payload['approval_rejected'] = sum(
        1 for item in approvals if item.get('status') == 'REJECTED'
    )
    payload['approval_approved'] = sum(
        1 for item in approvals if item.get('status') == 'APPROVED'
    )
    results = {}
    ciphertext = row.get('results_encrypted')
    if ciphertext:
        from netops.engine.services.playbook_output_service import load_output

        try:
            results = load_output(ciphertext, row.get('results_json'))
        except Exception:  # noqa: BLE001 - 密文不可读时保留状态，不泄露原文
            logger.warning('Playbook execution output cannot be decrypted', exc_info=True)
            results = {}
    payload['results'] = results if isinstance(results, dict) else {}
    payload['phases'] = _json_loads(row.get('phases_json'), {})
    return payload


def execution_ws_snapshot(execution_id):
    """WebSocket 连接时返回的最小状态快照（含审批门禁状态）。"""
    with engine_connection() as conn:
        row = _load_execution(conn, execution_id)
        approvals = _load_approval_rows(conn, execution_id) if row else []
    if not row:
        return None
    return {
        'execution_id': str(row.get('id')),
        'status': str(row.get('status') or ''),
        'status_label': STATUS_LABELS.get(str(row.get('status')), row.get('status') or ''),
        'scenario_name': row.get('scenario_name') or '',
        'total_devices': int(row.get('total_devices') or 0),
        'success_count': int(row.get('success_count') or 0),
        'failed_count': int(row.get('failed_count') or 0),
        'partial_count': int(row.get('partial_count') or 0),
        'dry_run': bool(row.get('dry_run')),
        'change_order_id': row.get('change_order_id') or '',
        'change_order_number': row.get('change_order_number') or '',
        'mfa_verified_at': row.get('mfa_verified_at') or '',
        'command_check': _json_loads(row.get('command_check_json'), {}),
        'approval_snapshot_hash': row.get('approval_snapshot_hash') or '',
        'approval_total': len(approvals),
        'approval_pending': sum(
            1 for item in approvals if item.get('status') == 'PENDING'
        ),
        'approval_rejected': sum(
            1 for item in approvals if item.get('status') == 'REJECTED'
        ),
        'approvals': approvals,
    }


# ──────────────────────────────────────────────
# 创建、启动与取消
# ──────────────────────────────────────────────

def _find_scenario(scenario_id, user):
    from netops.engine.core.tenant_policy import tenant_scope_for_user
    from netops.engine.playbook_scenarios import _all_scenarios

    scope = tenant_scope_for_user(user)
    for scenario in _all_scenarios(scope):
        if str(scenario.get('id')) == str(scenario_id):
            return scenario
    return None


def _approval_service():
    from netops.engine.services import playbook_execution_approval_service

    return playbook_execution_approval_service


def _approval_user(user):
    """引擎审批服务读取的账号字段；补齐 id 与租户。"""
    value = dict(user or {})
    value['id'] = value.get('id') or ''
    value['tenant_id'] = value.get('tenant_id') or ''
    return value


def _change_order_device_ids(value):
    """变更工单目标设备支持 id 字符串或设备字典两种历史格式。"""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError):
            return []
    if not isinstance(value, list):
        return []
    ids = []
    for item in value:
        if isinstance(item, dict):
            candidate = str(item.get('id') or item.get('device_id') or '').strip()
        else:
            candidate = str(item or '').strip()
        if candidate:
            ids.append(candidate)
    return ids


def _command_lines(value):
    """把一条工单命令拆成与实际下发一致的行；脚本块保持整体。"""
    text = str(value or '').replace('\r\n', '\n').replace('\r', '\n').strip()
    if not text:
        return []
    if text.startswith('#!'):
        return [text]
    return [line.strip() for line in text.split('\n') if line.strip()]


def _change_order_commands(value):
    """解析变更工单冻结命令；兼容字符串、字典与嵌套列表三种历史格式。"""
    data = value
    if isinstance(data, str):
        data = _json_loads(data, [])
    if isinstance(data, dict):
        data = data.get('commands') or data.get('items') or [data]
    if not isinstance(data, list):
        return []
    commands = []

    def append(item):
        if isinstance(item, str):
            commands.extend(_command_lines(item))
            return
        if not isinstance(item, dict):
            return
        nested = item.get('commands')
        if isinstance(nested, list):
            for child in nested:
                append(child)
            return
        for key in ('command', 'cmd', 'content', 'text'):
            if item.get(key):
                commands.extend(_command_lines(item[key]))
                return

    for item in data:
        append(item)
    return commands


def _render_execute_commands(phases, variables, device):
    """按设备平台渲染 execute 阶段实际会下发的命令。"""
    from netops.engine.playbook_scenarios import resolve_platform_phases

    device_phases, platform = resolve_platform_phases(
        phases, device.get('platform'), device.get('vendor'),
    )
    commands, actions, _notifications = split_phase_steps(
        device_phases.get('execute') or [], variables, device,
    )
    return commands, actions, platform


def evaluate_change_order_commands(phases, variables, device_ids, order_commands):
    """把 Playbook 实际 execute 命令与工单冻结命令逐设备比对。"""
    result = {
        'checked': False,
        'matched': None,
        'order_commands': list(order_commands or []),
        'playbook_commands': [],
        'devices': [],
        'checked_at': _iso(),
    }
    if not result['order_commands']:
        result['reason'] = '变更工单未登记冻结命令，未执行命令比对。'
        return result

    devices = _load_devices(device_ids) if device_ids else {}
    targets = []
    for device_id in device_ids:
        device = devices.get(str(device_id))
        if device:
            targets.append(device)
        else:
            result['devices'].append({
                'device_id': str(device_id),
                'hostname': '',
                'platform': '',
                'matched': None,
                'reason': '设备不存在，未执行命令比对。',
                'commands': [],
                'missing_commands': [],
                'unexpected_commands': [],
            })
    if not targets:
        targets = [{'id': '', 'hostname': '', 'platform': '', 'vendor': ''}]

    expected = Counter(result['order_commands'])
    seen_playbook_commands = []
    evaluated = 0
    for device in targets:
        device_id = str(device.get('id') or '')
        hostname = str(device.get('hostname') or device.get('ip_address') or device_id)
        try:
            commands, actions, platform = _render_execute_commands(
                phases, variables, device,
            )
        except KeyError as exc:
            result['devices'].append({
                'device_id': device_id,
                'hostname': hostname,
                'platform': str(device.get('platform') or ''),
                'matched': None,
                'reason': f'无法解析设备平台，未执行命令比对：{exc}',
                'commands': [],
                'actions': [],
                'missing_commands': [],
                'unexpected_commands': [],
            })
            continue
        normalized_commands = []
        for command in commands:
            normalized_commands.extend(_command_lines(command))
        commands = normalized_commands
        action_codes = [item.get('action_code') for item in actions if item.get('action_code')]
        if not commands and action_codes:
            result['devices'].append({
                'device_id': device_id,
                'hostname': hostname,
                'platform': platform,
                'matched': None,
                'reason': 'execute 阶段仅包含平台动作，未执行命令级比对。',
                'commands': [],
                'actions': action_codes,
                'missing_commands': [],
                'unexpected_commands': [],
            })
            continue
        actual = Counter(commands)
        evaluated += 1
        for command in commands:
            if command not in seen_playbook_commands:
                seen_playbook_commands.append(command)
        result['devices'].append({
            'device_id': device_id,
            'hostname': hostname,
            'platform': platform,
            'matched': actual == expected,
            'reason': '',
            'commands': commands,
            'actions': action_codes,
            'missing_commands': list((expected - actual).elements()),
            'unexpected_commands': list((actual - expected).elements()),
        })

    result['playbook_commands'] = seen_playbook_commands
    if not evaluated:
        result['reason'] = '没有可解析的目标设备，未执行命令比对。'
        return result
    result['checked'] = True
    result['matched'] = all(
        item.get('matched') for item in result['devices']
        if item.get('matched') is not None
    )
    return result


def command_check_error(check):
    """把命令比对差异整理成可返回给用户的错误文案。"""
    differences = []
    for item in check.get('devices') or []:
        if item.get('matched') is not False:
            continue
        detail = []
        if item.get('missing_commands'):
            detail.append('缺少 ' + ' / '.join(item['missing_commands'][:3]))
        if item.get('unexpected_commands'):
            detail.append('多出 ' + ' / '.join(item['unexpected_commands'][:3]))
        name = item.get('hostname') or item.get('device_id') or '设备'
        differences.append(f'{name}（{"；".join(detail) or "命令不一致"}）')
    suffix = '；'.join(differences[:3])
    if len(differences) > 3:
        suffix += f' 等 {len(differences)} 台设备'
    return f'Playbook 命令与变更工单冻结命令不一致：{suffix or "存在未登记命令"}。'


def require_change_order_mfa(request_user, code):
    """关联变更工单的实际执行需要 MFA；10 分钟验证窗口可直接复用。"""
    from netops.core import mfa

    if request_user is None:
        raise PermissionError('关联变更工单执行需要 MFA 动态码校验。')
    expires = mfa.recent_verification(request_user)
    if expires is not None:
        return _iso(expires)
    if not str(code or '').strip():
        raise PermissionError(
            '关联变更工单执行需要 MFA 动态码；10 分钟内完成过验证可留空。'
        )
    result = mfa.verify(request_user, code)
    return result.get('verified_until') or _iso()


def resolve_change_order_binding(conn, reference, device_ids, *, user, dry_run=False):
    """校验并返回执行要绑定的配置变更工单；空引用返回 None。"""
    from netops.engine.core.tenant_policy import tenant_id_for_write

    text = str(reference or '').strip()
    if not text:
        return None
    if len(text) > 128 or '\x00' in text:
        raise ValueError('变更工单标识不合法。')
    row = conn.execute(
        'SELECT id, order_number, title, order_type, status, target_devices_json, '
        'commands_json, tenant_id '
        'FROM change_orders WHERE id = ? OR order_number = ?',
        (text, text),
    ).fetchone()
    if not row:
        raise ValueError('关联变更工单不存在。')
    order = dict(row)
    if str(order.get('order_type') or '') != 'config_change':
        raise ValueError('只有配置变更工单可以关联 Playbook 执行。')
    if str(order.get('status') or '') != 'implementing':
        raise ValueError('关联变更工单必须处于实施中状态。')
    tenant_id = tenant_id_for_write(user=user)
    order_tenant = str(order.get('tenant_id') or '')
    if order_tenant and tenant_id and order_tenant != tenant_id:
        raise PermissionError('关联变更工单不属于当前租户。')
    targets = _change_order_device_ids(order.get('target_devices_json'))
    if targets and set(targets) != set(device_ids):
        raise ValueError('Playbook 目标设备必须与变更工单目标设备一致。')
    if not dry_run:
        existing = conn.execute(
            """SELECT id FROM playbook_executions
                WHERE change_order_id = ?
                  AND COALESCE(dry_run, 0) = 0
                  AND status NOT IN ('cancelled', 'approval_rejected')
                LIMIT 1""",
            (str(order['id']),),
        ).fetchone()
        if existing:
            raise ValueError('该变更工单已关联过 Playbook 执行，请重新提交变更单。')
    return {
        'id': str(order['id']),
        'order_number': str(order.get('order_number') or ''),
        'title': str(order.get('title') or ''),
        'commands': _change_order_commands(order.get('commands_json')),
    }


def _change_order_binding_error(row):
    """执行启动前复核工单仍在实施中；返回错误文案或空字符串。"""
    reference = str(row.get('change_order_id') or '').strip()
    if not reference:
        return ''
    try:
        with engine_connection() as conn:
            order = conn.execute(
                'SELECT status, commands_json FROM change_orders WHERE id = ?',
                (reference,),
            ).fetchone()
    except Exception:  # noqa: BLE001 - 查询失败按不可执行处理
        logger.warning('Playbook change order revalidation failed', exc_info=True)
        return '关联变更工单校验失败，执行已终止。'
    if not order or str(order['status'] or '') != 'implementing':
        return '关联变更工单已不在实施中状态，执行已终止。'
    check = _json_loads(row.get('command_check_json'), {})
    snapshot = check.get('order_commands')
    if isinstance(snapshot, list):
        current = _change_order_commands(order.get('commands_json'))
        if current != snapshot:
            return '变更工单冻结命令已变更，执行已终止，请重新提交执行。'
    return ''


def execution_approval_snapshot(row, *, order_commands=None):
    """审批快照的规范化哈希。

    覆盖执行定义、设备、变量、并发与工单冻结命令；审批后任意一项变化都会
    导致启动前复核失败。``order_commands`` 用于启动前读取工单当前命令。
    """
    row = row if isinstance(row, dict) else {}
    check = _json_loads(row.get('command_check_json'), {})
    commands = (
        order_commands
        if order_commands is not None
        else check.get('order_commands') if isinstance(check, dict) else []
    )
    payload = {
        'execution_id': str(row.get('id') or ''),
        'scenario_id': str(row.get('scenario_id') or ''),
        'platform': str(row.get('platform') or ''),
        'device_ids': _json_loads(row.get('device_ids'), []),
        'variables': _json_loads(row.get('variables'), {}),
        'concurrency': max(1, int(row.get('concurrency') or 1)),
        'dry_run': bool(int(row.get('dry_run') or 0)),
        'phases': _json_loads(row.get('phases_json'), {}),
        'change_order_id': str(row.get('change_order_id') or ''),
        'change_order_number': str(row.get('change_order_number') or ''),
        'order_commands': list(commands or []),
    }
    canonical = _json_dumps(payload)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _approval_snapshot_error(row):
    """启动前复核审批快照；返回错误文案或空字符串。"""
    stored = str(row.get('approval_snapshot_hash') or '').strip()
    if not stored:
        return ''
    reference = str(row.get('change_order_id') or '').strip()
    order_commands = None
    if reference:
        try:
            with engine_connection() as conn:
                order = conn.execute(
                    'SELECT commands_json FROM change_orders WHERE id = ?',
                    (reference,),
                ).fetchone()
        except Exception:  # noqa: BLE001 - 查询失败按不可执行处理
            logger.warning('Playbook approval snapshot revalidation failed', exc_info=True)
            return '关联变更工单校验失败，执行已终止。'
        if not order:
            return '关联变更工单不存在，执行已终止。'
        order_commands = _change_order_commands(order.get('commands_json'))
    current = execution_approval_snapshot(row, order_commands=order_commands)
    if current != stored:
        return '审批快照校验失败：执行内容在审批后发生变化，执行已终止，请重新提交。'
    return ''


def _load_change_order(conn, order_id):
    from netops.engine.services import change_order_service

    return change_order_service.get_change_order(conn, str(order_id or ''))


def _append_change_order_execution_fact(order_id, event):
    """把脱敏后的执行/回滚事实追加到工单 ``result_detail``。

    失败只记日志：工单侧写回不能反过来阻断设备操作。
    """
    order_id = str(order_id or '').strip()
    if not order_id:
        return False
    key = 'rollback_events' if event.get('kind') == 'rollback' else 'playbook_execution_events'
    try:
        with engine_connection() as conn:
            order = _load_change_order(conn, order_id)
            if not order:
                logger.warning('Playbook change order disappeared before fact recording')
                return False
            detail = order.get('result_detail')
            detail = dict(detail) if isinstance(detail, dict) else {}
            records = detail.get(key)
            records = list(records) if isinstance(records, list) else []
            records.append({**event, 'created_at': _iso()})
            detail[key] = records
            conn.execute(
                'UPDATE change_orders SET result_detail_json = ?, updated_at = ? WHERE id = ?',
                (_json_dumps(detail), _iso(), order_id),
            )
            conn.commit()
        return True
    except Exception:  # noqa: BLE001 - 写回失败不影响执行本身
        logger.warning('Playbook change order fact write-back failed', exc_info=True)
        return False


def change_order_authorization_error(conn, row, order, *, now=None):
    """启动前复核工单的单次执行授权；返回中文错误文案或空字符串。

    校验项与引擎一致：工单仍在实施中、审批快照未变化、执行授权尚未被
    消费、变更窗口已打开、实施人身份与执行人一致、终审人独立、目标设备
    与冻结命令未变。
    """
    from netops.changeorders import snapshot

    if not isinstance(order, dict):
        return '关联变更工单不存在，执行已终止。'
    if str(order.get('order_type') or '') != 'config_change':
        return '关联工单不是配置变更工单，执行已终止。'
    if str(order.get('status') or '') != 'implementing':
        return '关联变更工单已不在实施中状态，执行已终止。'
    detail = order.get('result_detail')
    detail = detail if isinstance(detail, dict) else {}
    try:
        approved_hash = snapshot.assert_snapshot_matches(order)
    except (ValueError, PermissionError) as exc:
        return f'{exc}，执行已终止。'
    if str(detail.get('executing_snapshot_hash') or '') != approved_hash:
        return '关联工单缺少执行快照，执行已终止。'
    if str(detail.get('execution_started_at') or '').strip():
        return '关联工单的单次执行授权已被消费，执行已终止。'
    try:
        snapshot.assert_window_open(order, now=now)
    except ValueError as exc:
        return f'{exc}，执行已终止。'

    try:
        implementer = snapshot.resolve_active_implementer(conn, order)
    except (ValueError, PermissionError) as exc:
        return f'{exc}，执行已终止。'
    actor = _execution_actor(row)
    if str(implementer.get('id') or '') != str(actor.get('id') or ''):
        return '只有工单指定的实施人可以启动关联 Playbook，执行已终止。'
    approver_id = str(order.get('final_approver_id') or order.get('approver_id') or '')
    if not approver_id or approver_id == str(actor.get('id') or ''):
        return '关联工单的终审人必须独立于 Playbook 实施人，执行已终止。'
    try:
        snapshot.assert_mfa_valid(order, actor.get('id'), actor.get('username'))
    except PermissionError as exc:
        return f'{exc}，执行已终止。'

    from netops.engine.services.change_order_service import normalize_control_sheet_identity

    control_sheet = normalize_control_sheet_identity(order.get('control_sheet'))
    if not control_sheet.get('implementer'):
        return '关联工单未指定实施人，执行已终止。'

    device_ids = _json_loads(row.get('device_ids'), [])
    targets = _change_order_device_ids(order.get('target_devices'))
    if targets and set(targets) != set(device_ids):
        return 'Playbook 目标设备与工单审批范围不一致，执行已终止。'
    check = _json_loads(row.get('command_check_json'), {})
    snapshot_commands = check.get('order_commands') if isinstance(check, dict) else None
    if isinstance(snapshot_commands, list):
        current = _change_order_commands(order.get('commands'))
        if current != snapshot_commands:
            return '变更工单冻结命令已变更，执行已终止，请重新提交执行。'
    return ''


def _consume_change_order_authorization(row):
    """复核并消费工单的一次性执行授权；无绑定或预演时直接返回空字符串。"""
    reference = str(row.get('change_order_id') or '').strip()
    if not reference or bool(row.get('dry_run')):
        return ''
    with engine_connection() as conn:
        order = _load_change_order(conn, reference)
        error = change_order_authorization_error(conn, row, order)
        if error:
            return error
        actor = _execution_actor(row)
        detail = order.get('result_detail')
        detail = dict(detail) if isinstance(detail, dict) else {}
        now = _iso()
        events = detail.get('playbook_execution_events')
        events = list(events) if isinstance(events, list) else []
        events.append({
            'execution_id': str(row.get('id') or ''),
            'request_hash': str(row.get('approval_snapshot_hash') or ''),
            'status': 'started',
            'actor_id': str(actor.get('id') or ''),
            'actor_username': str(row.get('author') or ''),
            'created_at': now,
        })
        detail['playbook_execution_events'] = events
        detail['execution_started_at'] = now
        detail['execution_started_by'] = str(actor.get('id') or '')
        detail['execution_request_hash'] = str(row.get('approval_snapshot_hash') or '')
        conn.execute(
            'UPDATE change_orders SET result_detail_json = ?, updated_at = ? '
            "WHERE id = ? AND status = 'implementing'",
            (_json_dumps(detail), now, reference),
        )
        conn.commit()
    return ''


def _published_version(version_id, user):
    from netops.engine.services import playbook_version_service

    version = playbook_version_service.get_version(version_id, user)
    if str(version.get('status') or '') != 'PUBLISHED':
        raise ValueError('只有已发布的 Playbook 版本可以执行。')
    return version


def create_execution(payload, *, user, request_user=None):
    data = payload if isinstance(payload, dict) else {}
    device_ids = normalize_device_ids(data.get('device_ids'))
    variables = normalize_variables(data.get('variables'))
    concurrency = normalize_concurrency(data.get('concurrency', 1))
    dry_run = normalize_dry_run(data.get('dry_run', False))

    scenario_id = str(data.get('scenario_id') or '').strip()
    version_id = str(data.get('playbook_version_id') or '').strip()
    platform = str(data.get('platform') or '').strip()
    phases_value = data.get('phases')
    scenario = None
    version = None

    if version_id:
        version = _published_version(version_id, user)
        definition = version.get('definition') or {}
        phases_value = definition.get('phases') or definition
        scenario_id = scenario_id or str(version.get('playbook_id') or '')
        platform = platform or str(definition.get('platform') or '')
        scenario_name = str(version.get('name') or scenario_id or 'Playbook')
    elif scenario_id:
        scenario = _find_scenario(scenario_id, user)
        if not scenario:
            raise ValueError(f'Playbook 场景不存在：{scenario_id}')
        phases_value = scenario.get('platform_phases') or phases_value
        platform = platform or str(scenario.get('default_platform') or '')
        scenario_name = str(
            scenario.get('name_zh') or scenario.get('name') or scenario_id
        )
    else:
        scenario_name = str(data.get('name') or '自定义 Playbook')

    if not phases_value:
        raise ValueError('请提供 Playbook 场景、已发布版本或自定义阶段。')
    phases = validate_phases(
        phases_value,
        allow_raw_commands=bool(scenario and not scenario.get('is_custom')),
    )

    if platform:
        from netops.engine.playbook_scenarios import (
            _normalize_playbook_platform,
            resolve_platform_phases,
        )

        try:
            resolve_platform_phases(phases, platform)
        except KeyError as exc:
            raise ValueError(f'当前 Playbook 不支持平台 {platform}。') from exc
        platform = _normalize_playbook_platform(platform)

    from netops.engine.core.tenant_policy import tenant_id_for_write
    from netops.engine.playbook_scenarios import extract_approval_steps

    approval_steps = extract_approval_steps(phases)
    execution_status = 'awaiting_approval' if approval_steps else 'pending'

    tenant_id = tenant_id_for_write(user=user)
    execution_id = str(uuid.uuid4())
    author = str((user or {}).get('username') or 'system')
    now = _iso()

    change_reference = str(
        data.get('change_order_id') or data.get('change_order_number') or ''
    ).strip()

    approvals = []
    command_check = {}
    mfa_verified_at = ''
    with engine_connection() as conn:
        binding = resolve_change_order_binding(
            conn, change_reference, device_ids, user=user, dry_run=dry_run,
        ) if change_reference else None
        if binding:
            command_check = evaluate_change_order_commands(
                phases, variables, device_ids, binding.get('commands') or [],
            )
            if not dry_run and command_check.get('checked') and not command_check.get('matched'):
                raise ValueError(command_check_error(command_check))
            if not dry_run:
                mfa_verified_at = require_change_order_mfa(
                    request_user, data.get('mfa_code'),
                )
        snapshot_row = {
            'id': execution_id,
            'scenario_id': scenario_id or 'custom',
            'platform': platform or 'custom',
            'device_ids': _json_dumps(device_ids),
            'variables': _json_dumps(variables),
            'concurrency': concurrency,
            'dry_run': int(dry_run),
            'phases_json': _json_dumps(phases),
            'change_order_id': (binding or {}).get('id') or '',
            'change_order_number': (binding or {}).get('order_number') or '',
            'command_check_json': _json_dumps(command_check),
        }
        approval_snapshot_hash = (
            execution_approval_snapshot(snapshot_row)
            if (binding or approval_steps) else ''
        )
        conn.execute(
            '''INSERT INTO playbook_executions
               (id, scenario_id, scenario_name, platform, device_ids, variables,
                status, dry_run, author, concurrency, phases_json, total_devices,
                tenant_id, change_order_id, change_order_number,
                mfa_verified_at, command_check_json, approval_snapshot_hash,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (
                execution_id,
                scenario_id or 'custom',
                scenario_name,
                platform or 'custom',
                _json_dumps(device_ids),
                _json_dumps(variables),
                execution_status,
                int(dry_run),
                author,
                concurrency,
                _json_dumps(phases),
                len(device_ids),
                tenant_id,
                (binding or {}).get('id'),
                (binding or {}).get('order_number'),
                mfa_verified_at,
                _json_dumps(command_check),
                approval_snapshot_hash,
                now,
                now,
            ),
        )
        if approval_steps:
            approvals = _approval_service().create_execution_approvals(
                conn, execution_id, phases, _approval_user(user),
            )
        conn.commit()

    if approvals:
        try:
            from netops.core import notifications

            notifications.notify_roles(
                {str(item.get('required_role') or 'Administrator') for item in approvals},
                exclude_user_id=str((user or {}).get('id') or ''),
                category='playbook',
                title=f'Playbook 待审批：{scenario_name}',
                body=(
                    f'{author} 提交了 {len(device_ids)} 台设备的执行申请，'
                    f'等待 {len(approvals)} 个审批步骤。'
                ),
                link='/netops/playbooks',
                ref_type='playbook_execution',
                ref_id=execution_id,
                dedupe_key=f'playbook-approval:{execution_id}',
            )
        except Exception:  # noqa: BLE001 - 通知失败不阻断执行创建
            logger.warning('playbook approval notification failed', exc_info=True)
        _emit(execution_id, {
            'type': 'approval_required',
            'status': 'awaiting_approval',
            'status_label': STATUS_LABELS['awaiting_approval'],
            'approvals': [
                {
                    'id': item['id'],
                    'step_path': item['step_path'],
                    'title': item['title'],
                    'message': item['message'],
                    'required_role': item['required_role'],
                    'status': item['status'],
                }
                for item in approvals
            ],
            'timestamp': _iso(),
        })
    else:
        start_execution(execution_id)
    return get_execution(execution_id, user=user)


def start_execution(execution_id):
    with _RUNNING_LOCK:
        if execution_id in _RUNNING:
            raise ExecutionInProgress('该 Playbook 执行已在运行。')
        cancel_event = threading.Event()
        thread = threading.Thread(
            target=_run_execution_guarded,
            args=(execution_id, cancel_event),
            name=f'netops-playbook-{execution_id[:8]}',
            daemon=True,
        )
        _RUNNING[execution_id] = {'thread': thread, 'cancel': cancel_event}
    thread.start()
    return execution_id


def cancel_execution(execution_id, *, user=None):
    with engine_connection() as conn:
        row = _load_execution(conn, execution_id)
        if not row:
            raise PlaybookExecutionNotFound('执行记录不存在。')
        status = str(row.get('status') or '')
        if status not in CANCELLABLE_STATUSES:
            raise PlaybookExecutionConflict('只有等待审批、等待或执行中的记录可以取消。')
        now = _iso()
        conn.execute(
            "UPDATE playbook_executions SET status = 'cancelled', updated_at = ? WHERE id = ?",
            (now, execution_id),
        )
        if status == 'awaiting_approval':
            # 执行取消后门禁失效，未决审批统一记为驳回，避免悬挂待办。
            conn.execute(
                '''UPDATE playbook_execution_approvals
                      SET status = 'REJECTED', decision_reason = ?, decided_at = ?, updated_at = ?
                    WHERE execution_id = ? AND status = 'PENDING' ''',
                ('执行已取消', now, now, execution_id),
            )
        conn.commit()
    with _RUNNING_LOCK:
        record = _RUNNING.get(execution_id)
        if record:
            record['cancel'].set()
    _emit(execution_id, {
        'type': 'notice',
        'level': 'warning',
        'message': '取消请求已提交，当前命令结束后停止。',
        'timestamp': _iso(),
    })
    return get_execution(execution_id, user=user)


def list_execution_approvals(execution_id, *, user=None):
    """执行记录上的审批门禁；权限与租户范围由引擎二次校验。"""
    return _approval_service().list_execution_approvals(
        str(execution_id), _approval_user(user),
    )


def decide_execution_approval(execution_id, approval_id, decision, *, user, reason=''):
    """审批或驳回门禁；全部门禁通过后立即启动执行。"""
    result = _approval_service().decide_execution_approval(
        str(execution_id),
        str(approval_id),
        decision,
        _approval_user(user),
        str(reason or ''),
    )
    started = False
    start_error = ''
    if result.get('should_start'):
        try:
            start_execution(execution_id)
            started = True
        except ExecutionInProgress:
            started = True
        except Exception as exc:  # noqa: BLE001 - 启动失败要回写到执行记录
            start_error = str(exc)
            logger.exception(
                'Approved Playbook execution could not start: %s', execution_id
            )
            try:
                _set_status(execution_id, 'failed')
            except Exception:  # noqa: BLE001
                logger.exception(
                    'Failed to mark approved Playbook execution as failed: %s',
                    execution_id,
                )
    payload = get_execution(execution_id, user=user) or {}
    approval = dict(result.get('approval') or {})
    payload['approval'] = approval
    payload['execution_started'] = started
    payload['execution_start_error'] = start_error
    _emit(execution_id, {
        'type': 'approval_decided',
        'approval_id': str(approval_id),
        'decision': str(decision or '').upper(),
        'execution_status': payload.get('status'),
        'status_label': payload.get('status_label'),
        'execution_started': started,
        'execution_start_error': start_error,
        'timestamp': _iso(),
    })
    return payload


def _run_execution_guarded(execution_id, cancel_event):
    try:
        _run_execution(execution_id, cancel_event)
    except Exception:  # noqa: BLE001 - 后台线程不能把异常抛给请求
        logger.exception('Playbook execution failed: %s', execution_id)
        try:
            with engine_connection() as conn:
                conn.execute(
                    "UPDATE playbook_executions SET status = 'failed', updated_at = ? "
                    "WHERE id = ? AND status IN ('pending', 'running')",
                    (_iso(), execution_id),
                )
                conn.commit()
        except Exception:  # noqa: BLE001
            logger.exception('Failed to mark Playbook execution as failed: %s', execution_id)
        _emit(execution_id, {
            'type': 'complete',
            'status': 'failed',
            'error': 'Playbook 执行器异常终止。',
            'timestamp': _iso(),
        })
    finally:
        with _RUNNING_LOCK:
            _RUNNING.pop(execution_id, None)
        with _DB_STATUS_LOCK:
            _DB_STATUS_CACHE.pop(execution_id, None)


def _set_status(execution_id, status):
    with engine_connection() as conn:
        conn.execute(
            'UPDATE playbook_executions SET status = ?, updated_at = ? WHERE id = ?',
            (status, _iso(), execution_id),
        )
        conn.commit()


def _db_status(execution_id):
    row = load_execution_record(execution_id)
    return str((row or {}).get('status') or '')


def _db_cancelled(execution_id):
    """数据库取消标记按 2 秒节流，避免每条命令开一次连接。"""
    import time

    now = time.monotonic()
    with _DB_STATUS_LOCK:
        cached = _DB_STATUS_CACHE.get(execution_id)
        if cached and now - cached[0] < DB_STATUS_POLL_SECONDS:
            return cached[1]
    try:
        value = _db_status(execution_id) == 'cancelled'
    except Exception:  # noqa: BLE001 - 状态查询失败不阻断执行
        value = False
    with _DB_STATUS_LOCK:
        _DB_STATUS_CACHE[execution_id] = (now, value)
    return value


def _cancelled(execution_id, cancel_event):
    if cancel_event.is_set():
        return True
    return _db_cancelled(execution_id)


def _connection_payload(device):
    from netops.engine.services.vault_service import resolve_device_credentials

    resolved = resolve_device_credentials(dict(device))
    username = (
        resolved.get('normal_username')
        or resolved.get('username')
        or device.get('username')
        or ''
    )
    password = (
        resolved.get('normal_password')
        or resolved.get('password')
        or device.get('password')
        or ''
    )
    return {
        'id': str(device.get('id') or ''),
        'hostname': device.get('hostname') or '',
        'ip_address': device.get('ip_address') or '',
        'platform': device.get('platform') or '',
        'vendor': device.get('vendor') or '',
        'username': username,
        'password': password,
        'enable_password': resolved.get('enable_password') or '',
        'management_port': device.get('management_port') or 22,
        'device_category': device.get('device_category') or '',
        'asset_type': device.get('asset_type') or '',
        'use_pool': False,
    }


def _load_devices(device_ids):
    placeholders = ','.join('?' for _ in device_ids)
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT * FROM devices WHERE id IN ({placeholders})', tuple(device_ids)
        ).fetchall()
    return {str(row['id']): dict(row) for row in rows}


def _save_snapshot(hostname, config_text, execution_id):
    from pathlib import Path

    root = Path(
        getattr(settings, 'NETOPS_STORAGE_ROOT', '')
        or (Path(settings.BASE_DIR) / 'netops' / 'data' / 'storage')
    ) / 'playbook_snapshots'
    safe_host = SAFE_HOST_RE.sub('_', str(hostname or 'device'))[:80] or 'device'
    target_dir = root / safe_host
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = target_dir / f"{_now().strftime('%Y%m%d_%H%M%S')}_{str(execution_id)[:8]}_pre_change.txt"
    try:
        filename.write_text(str(config_text or ''), encoding='utf-8')
    except OSError:
        logger.warning('Playbook pre-change snapshot could not be saved', exc_info=True)
        return ''
    return str(filename)


def _format_command_results(commands, results, is_config):
    lines = []
    all_ok = True
    for index, result in enumerate(results or []):
        label = None if is_config else (commands[index] if index < len(commands) else None)
        if not isinstance(result, dict):
            lines.append(str(result))
            continue
        output = result.get('output') or result.get('stdout') or ''
        if result.get('success', False):
            if label:
                lines.append(f'# {label}\n{output}')
            else:
                lines.append(output)
        else:
            error = result.get('error') or result.get('stderr') or ''
            all_ok = False
            if label:
                lines.append(f'# {label}\nERROR: {error}')
            else:
                lines.append(f'ERROR: {error}')
    if is_config and not lines:
        return {'success': True, 'output': '', 'commands': commands}
    return {'success': all_ok, 'output': '\n\n'.join(line for line in lines if line is not None), 'commands': commands}


def _execute_commands_streaming(
    execution_id, device_id, phase, service, connection, commands, is_config, cancel_event,
):
    """逐条执行并即时推送输出；配置模式仍作为一个事务下发。"""
    if not commands:
        return {'success': True, 'output': '', 'commands': []}
    if is_config:
        if _cancelled(execution_id, cancel_event):
            return {'success': False, 'output': '执行已取消', 'commands': commands, 'cancelled': True}
        results = service.execute_commands(connection, commands, is_config=True)
        payload = _format_command_results(commands, results, True)
        _emit(execution_id, {
            'type': 'command_output',
            'device_id': device_id,
            'phase': phase,
            'command': ' | '.join(commands),
            'success': bool(payload.get('success')),
            'output': _truncate(payload.get('output')),
            'timestamp': _iso(),
        })
        return payload

    outputs = []
    all_ok = True
    cancelled = False
    for command in commands:
        if _cancelled(execution_id, cancel_event):
            cancelled = True
            break
        results = service.execute_commands(connection, [command], is_config=False)
        payload = _format_command_results([command], results, False)
        all_ok = all_ok and bool(payload.get('success'))
        outputs.append(payload.get('output') or '')
        _emit(execution_id, {
            'type': 'command_output',
            'device_id': device_id,
            'phase': phase,
            'command': command,
            'success': bool(payload.get('success')),
            'output': _truncate(payload.get('output')),
            'timestamp': _iso(),
        })
    if cancelled:
        all_ok = False
    return {
        'success': all_ok,
        'output': '\n\n'.join(outputs),
        'commands': commands,
        'cancelled': cancelled,
    }


def _execute_actions(execution_id, device_id, phase, actions, *, user, dry_run):
    from netops.engine.services.platform_registry_service import execute_platform_action

    results = []
    for action in actions:
        code = action.get('action_code')
        if dry_run:
            results.append({'action_code': code, 'success': True, 'dry_run': True})
            _emit(execution_id, {
                'type': 'action_output',
                'device_id': device_id,
                'phase': phase,
                'action_code': code,
                'success': True,
                'dry_run': True,
                'timestamp': _iso(),
            })
            continue
        try:
            response = execute_platform_action(
                device_id,
                code,
                user=user or {},
                parameters=action.get('parameters') or {},
            )
            success = bool(response.get('success'))
            item = {
                'action_code': code,
                'success': success,
                'record_count': response.get('count'),
                'error': response.get('error') or response.get('error_code') or '',
            }
        except Exception as exc:  # noqa: BLE001 - 单个动作失败按阶段失败处理
            item = {'action_code': code, 'success': False, 'error': str(exc)}
        results.append(item)
        _emit(execution_id, {
            'type': 'action_output',
            'device_id': device_id,
            'phase': phase,
            **item,
            'timestamp': _iso(),
        })
    return results


def _run_phase(
    execution_id, device_id, device, phase_steps, phase, *,
    service, connection, variables, dry_run, actor, cancel_event,
):
    commands, actions, notifications = split_phase_steps(
        phase_steps, variables, device,
    )
    if not (commands or actions or notifications):
        return None
    _emit(execution_id, {
        'type': 'phase_start',
        'device_id': device_id,
        'hostname': device.get('hostname') or '',
        'phase': phase,
        'commands': commands,
        'actions': [action['action_code'] for action in actions],
        'notifications': [
            {'title': item['title'], 'severity': item['severity']}
            for item in notifications
        ],
        'dry_run': dry_run,
        'timestamp': _iso(),
    })
    output = {'success': True, 'commands': commands, 'output': '', 'actions': []}
    for notification in notifications:
        output.setdefault('notifications', []).append({
            **notification,
            'delivered': 'stream_only',
        })
        _emit(execution_id, {
            'type': 'notification',
            'device_id': device_id,
            'phase': phase,
            **notification,
            'delivered': 'stream_only',
            'timestamp': _iso(),
        })
    if commands:
        if dry_run:
            output['dry_run'] = True
            output['output'] = '[DRY-RUN] 命令未下发：\n' + '\n'.join(commands)
            _emit(execution_id, {
                'type': 'command_output',
                'device_id': device_id,
                'phase': phase,
                'command': '\n'.join(commands),
                'success': True,
                'dry_run': True,
                'output': output['output'],
                'timestamp': _iso(),
            })
        else:
            is_config = phase == 'execute' and _needs_config_mode(commands)
            command_output = _execute_commands_streaming(
                execution_id, device_id, phase, service, connection,
                commands, is_config, cancel_event,
            )
            output['success'] = bool(command_output.get('success'))
            output['output'] = command_output.get('output') or ''
            if command_output.get('cancelled'):
                output['cancelled'] = True
    if actions:
        action_results = _execute_actions(
            execution_id, device_id, phase, actions, user=actor, dry_run=dry_run,
        )
        output['actions'] = action_results
        if any(not item.get('success') for item in action_results):
            output['success'] = False
    _emit(execution_id, {
        'type': 'phase_done',
        'device_id': device_id,
        'phase': phase,
        'output': {
            'success': output['success'],
            'commands': output['commands'],
            'actions': output['actions'],
            'output': _truncate(output['output']),
            'dry_run': bool(output.get('dry_run')),
            'cancelled': bool(output.get('cancelled')),
        },
        'timestamp': _iso(),
    })
    return output


def _run_rollback(
    execution_id, device_id, device, phases, *,
    service, connection, variables, actor, cancel_event,
    change_order_id='', reason='',
):
    rollback_steps = phases.get('rollback') or []
    commands, actions, notifications = split_phase_steps(
        rollback_steps, variables, device,
    )
    if not (commands or actions or notifications):
        _emit(execution_id, {
            'type': 'rollback',
            'device_id': device_id,
            'hostname': device.get('hostname') or '',
            'status': 'no_rollback_defined',
            'timestamp': _iso(),
        })
        return {'success': False, 'status': 'no_rollback_defined'}
    _emit(execution_id, {
        'type': 'rollback_start',
        'device_id': device_id,
        'hostname': device.get('hostname') or '',
        'commands': commands,
        'actions': [action['action_code'] for action in actions],
        'timestamp': _iso(),
    })
    output = _run_phase(
        execution_id, device_id, device, rollback_steps, 'rollback',
        service=service, connection=connection, variables=variables,
        dry_run=False, actor=actor, cancel_event=cancel_event,
    ) or {'success': False, 'output': ''}
    _emit(execution_id, {
        'type': 'rollback',
        'device_id': device_id,
        'hostname': device.get('hostname') or '',
        'status': 'success' if output.get('success') else 'failed',
        'success': bool(output.get('success')),
        'timestamp': _iso(),
    })
    if change_order_id:
        _append_change_order_execution_fact(change_order_id, {
            'kind': 'rollback',
            'execution_id': str(execution_id),
            'status': 'completed' if output.get('success') else 'failed',
            'device_id': str(device_id),
            'reason': str(reason or 'manual_rollback'),
            'success': bool(output.get('success')),
        })
    return output


def _run_device(
    execution_id, device, phases, variables, dry_run, actor, cancel_event,
    change_order_id='',
):
    from netops.engine.builtin_scenarios import PLATFORM_SAVE_COMMANDS, PLATFORM_SHOW_RUNNING
    from netops.engine.playbook_scenarios import resolve_platform_phases, resolve_platform_value
    from netops.engine.services.automation_service import AutomationService

    device_id = str(device.get('id') or '')
    hostname = device.get('hostname') or device_id
    result = {'status': 'success', 'hostname': hostname, 'device_id': device_id, 'phases': {}}
    try:
        device_phases, resolved_platform = resolve_platform_phases(
            phases, device.get('platform'), device.get('vendor'),
        )
    except KeyError as exc:
        result['status'] = 'error'
        result['error'] = str(exc)
        _emit(execution_id, {
            'type': 'device_error',
            'device_id': device_id,
            'hostname': hostname,
            'error': result['error'],
            'timestamp': _iso(),
        })
        return result
    result['platform'] = resolved_platform

    try:
        connection = _connection_payload(device)
    except Exception as exc:  # noqa: BLE001 - 凭据解析失败属于设备级错误
        result['status'] = 'error'
        result['error'] = f'凭据解析失败：{exc}'
        _emit(execution_id, {
            'type': 'device_error',
            'device_id': device_id,
            'hostname': hostname,
            'error': result['error'],
            'timestamp': _iso(),
        })
        return result
    if not connection.get('ip_address') or not connection.get('username'):
        result['status'] = 'error'
        result['error'] = '设备缺少管理 IP 或登录账号。'
        _emit(execution_id, {
            'type': 'device_error',
            'device_id': device_id,
            'hostname': hostname,
            'error': result['error'],
            'timestamp': _iso(),
        })
        return result

    service = AutomationService(driver_type='netmiko')
    _emit(execution_id, {
        'type': 'device_start',
        'device_id': device_id,
        'hostname': hostname,
        'platform': resolved_platform,
        'timestamp': _iso(),
    })

    with _device_lock(device_id):
        pre = _run_phase(
            execution_id, device_id, device, device_phases.get('pre_check'),
            'pre_check', service=service, connection=connection,
            variables=variables, dry_run=dry_run, actor=actor,
            cancel_event=cancel_event,
        )
        if pre is not None:
            result['phases']['pre_check'] = pre
            if pre.get('cancelled'):
                result['status'] = 'cancelled'
                return result
            if not pre.get('success', True):
                result['pre_check_failed'] = True

        if _cancelled(execution_id, cancel_event):
            result['status'] = 'cancelled'
            return result

        if not dry_run:
            snapshot_command = resolve_platform_value(
                PLATFORM_SHOW_RUNNING, device.get('platform'), device.get('vendor'),
            )
            if snapshot_command:
                snapshot = _execute_commands_streaming(
                    execution_id, device_id, 'snapshot', service, connection,
                    [snapshot_command], False, cancel_event,
                )
                if snapshot.get('success'):
                    path = _save_snapshot(hostname, snapshot.get('output'), execution_id)
                    result['snapshot'] = 'saved' if path else 'failed'
                else:
                    result['snapshot'] = 'failed'
                _emit(execution_id, {
                    'type': 'snapshot',
                    'device_id': device_id,
                    'hostname': hostname,
                    'status': result['snapshot'],
                    'timestamp': _iso(),
                })

        execute = _run_phase(
            execution_id, device_id, device, device_phases.get('execute'),
            'execute', service=service, connection=connection,
            variables=variables, dry_run=dry_run, actor=actor,
            cancel_event=cancel_event,
        )
        if execute is not None:
            result['phases']['execute'] = execute
            if execute.get('cancelled'):
                result['status'] = 'cancelled'
                return result
            if not dry_run and not execute.get('success', True):
                result['status'] = 'failed'
                rollback = _run_rollback(
                    execution_id, device_id, device, device_phases,
                    service=service, connection=connection, variables=variables,
                    actor=actor, cancel_event=cancel_event,
                    change_order_id=change_order_id, reason='execute_failed',
                )
                result['phases']['rollback'] = {
                    'triggered': True,
                    'reason': 'execute_failed',
                    'success': bool(rollback.get('success')),
                }
                return result

        if dry_run:
            result['status'] = 'success'
            result['phases'].setdefault('post_check', {'success': True, 'dry_run': True, 'output': ''})
            return result

        post = _run_phase(
            execution_id, device_id, device, device_phases.get('post_check'),
            'post_check', service=service, connection=connection,
            variables=variables, dry_run=dry_run, actor=actor,
            cancel_event=cancel_event,
        )
        if post is not None:
            result['phases']['post_check'] = post
            if post.get('cancelled'):
                result['status'] = 'cancelled'
                return result
            if not post.get('success', True):
                result['status'] = 'post_check_failed'
                rollback = _run_rollback(
                    execution_id, device_id, device, device_phases,
                    service=service, connection=connection, variables=variables,
                    actor=actor, cancel_event=cancel_event,
                    change_order_id=change_order_id, reason='post_check_failed',
                )
                result['phases']['rollback'] = {
                    'triggered': True,
                    'reason': 'post_check_failed',
                    'success': bool(rollback.get('success')),
                }
                return result

        if execute is not None and execute.get('commands'):
            save_command = resolve_platform_value(
                PLATFORM_SAVE_COMMANDS, device.get('platform'), device.get('vendor'),
            )
            if save_command:
                save = _run_phase(
                    execution_id, device_id, device, [save_command], 'save',
                    service=service, connection=connection, variables=variables,
                    dry_run=False, actor=actor, cancel_event=cancel_event,
                )
                if save is not None:
                    result['phases']['save'] = save
                    if not save.get('success', True):
                        result['status'] = 'failed'
                        return result

    if result['status'] == 'success' and result.get('pre_check_failed'):
        result['status'] = 'partial'
    return result


def _execution_actor(row):
    """按执行人用户名回读 nexora 账号，供平台动作做第二道授权。"""
    username = str(row.get('author') or '')
    actor = {
        'id': '',
        'username': username or 'system',
        'role': 'Viewer',
        'role_profile': '',
        'tenant_id': str(row.get('tenant_id') or ''),
        'scope_type': 'global',
    }
    if not username:
        return actor
    try:
        with engine_connection() as conn:
            account = conn.execute(
                'SELECT id, username, role, role_profile, tenant_id FROM users WHERE username = ?',
                (username,),
            ).fetchone()
    except Exception:  # noqa: BLE001 - 账号回读失败时按最小权限执行
        logger.warning('Playbook author account lookup failed', exc_info=True)
        return actor
    if account:
        actor.update({
            'id': str(account['id'] or ''),
            'username': account['username'] or username,
            'role': account['role'] or 'Viewer',
            'role_profile': account['role_profile'] or '',
            'tenant_id': str(account['tenant_id'] or ''),
        })
    return actor


def _device_status_counts(device_results):
    success = failed = partial = 0
    for item in device_results.values():
        status = str(item.get('status') or '')
        if status == 'success':
            success += 1
        elif status in {'partial', 'post_check_failed'}:
            partial += 1
        elif status in {'failed', 'error'}:
            failed += 1
    return success, failed, partial


def _run_execution(execution_id, cancel_event):
    row = load_execution_record(execution_id)
    if not row:
        logger.warning('Playbook execution disappeared before start: %s', execution_id)
        return
    if str(row.get('status') or '') != 'pending':
        return
    binding_error = _change_order_binding_error(row) or _approval_snapshot_error(row)
    if not binding_error:
        binding_error = _consume_change_order_authorization(row)
    if binding_error:
        _set_status(execution_id, 'failed')
        change_order_id = str(row.get('change_order_id') or '').strip()
        if change_order_id:
            _append_change_order_execution_fact(change_order_id, {
                'kind': 'authorization_failed',
                'execution_id': str(execution_id),
                'status': 'failed',
                'reason': str(binding_error)[:500],
            })
        _emit(execution_id, {
            'type': 'notice',
            'level': 'warning',
            'message': binding_error,
            'timestamp': _iso(),
        })
        _emit(execution_id, {
            'type': 'complete',
            'status': 'failed',
            'summary': {'total': 0, 'success': 0, 'failed': 0, 'partial': 0},
            'timestamp': _iso(),
        })
        return
    _set_status(execution_id, 'running')

    device_ids = _json_loads(row.get('device_ids'), [])
    variables = _json_loads(row.get('variables'), {})
    phases = _json_loads(row.get('phases_json'), {})
    dry_run = bool(row.get('dry_run'))
    concurrency = max(1, min(int(row.get('concurrency') or 1), MAX_EXECUTION_CONCURRENCY))
    total = len(device_ids)
    actor = _execution_actor(row)
    change_order_id = str(row.get('change_order_id') or '').strip()

    _emit(execution_id, {
        'type': 'start',
        'total_devices': total,
        'dry_run': dry_run,
        'concurrency': concurrency,
        'timestamp': _iso(),
    })

    devices = _load_devices(device_ids) if device_ids else {}
    device_results = {}
    with _RUNNING_LOCK:
        record = _RUNNING.get(execution_id)
    event = record['cancel'] if record else cancel_event

    def _process(device_id, index):
        device = devices.get(device_id)
        if not device:
            _emit(execution_id, {
                'type': 'device_error',
                'device_id': device_id,
                'error': '设备已不存在。',
                'timestamp': _iso(),
            })
            return device_id, {'status': 'error', 'error': '设备已不存在。'}
        result = _run_device(
            execution_id, device, phases, variables, dry_run, actor, event,
            change_order_id=change_order_id,
        )
        _emit(execution_id, {
            'type': 'device_done',
            'device_id': device_id,
            'hostname': result.get('hostname') or '',
            'index': index,
            'total': total,
            'status': result.get('status'),
            'timestamp': _iso(),
        })
        return device_id, result

    with ThreadPoolExecutor(max_workers=min(concurrency, max(1, total))) as executor:
        futures = [
            executor.submit(_process, device_id, index)
            for index, device_id in enumerate(device_ids)
        ]
        for future in as_completed(futures):
            device_id, result = future.result()
            device_results[device_id] = result
            success, failed, partial = _device_status_counts(device_results)
            try:
                with engine_connection() as conn:
                    conn.execute(
                        '''UPDATE playbook_executions
                           SET success_count = ?, failed_count = ?, partial_count = ?,
                               updated_at = ?
                         WHERE id = ?''',
                        (success, failed, partial, _iso(), execution_id),
                    )
                    conn.commit()
            except Exception:  # noqa: BLE001 - 进度写回失败不影响执行
                logger.warning('Playbook execution progress update failed', exc_info=True)

    cancelled = event.is_set()
    if not cancelled:
        try:
            cancelled = _db_status(execution_id) == 'cancelled'
        except Exception:  # noqa: BLE001
            cancelled = False
    success, failed, partial = _device_status_counts(device_results)
    if cancelled:
        final_status = 'cancelled'
    elif dry_run:
        final_status = 'dry_run_complete'
    elif failed and success == 0 and partial == 0:
        final_status = 'failed'
    elif failed or partial:
        final_status = 'partial_failure'
    else:
        final_status = 'success'

    from netops.engine.services.playbook_output_service import (
        cleanup_expired_playbook_outputs,
        protect_output,
    )

    ciphertext, placeholder, expires_at, encrypted = protect_output(device_results)
    with engine_connection() as conn:
        conn.execute(
            '''UPDATE playbook_executions
               SET status = ?, results_json = ?, results_encrypted = ?,
                   raw_output_expires_at = ?, updated_at = ?,
                   total_devices = ?, success_count = ?, failed_count = ?, partial_count = ?
             WHERE id = ?''',
            (
                final_status,
                placeholder,
                ciphertext,
                expires_at,
                _iso(),
                total,
                success,
                failed,
                partial,
                execution_id,
            ),
        )
        from netops.engine.services.audit_service import log_audit_event

        log_audit_event(
            event_type='playbook_execution_completed',
            category='automation',
            severity='info' if final_status in ('success', 'dry_run_complete') else 'warning',
            status='completed',
            summary=f'Playbook execution {final_status}',
            actor_id=str((row or {}).get('author') or ''),
            target_type='playbook_execution',
            target_id=execution_id,
            details={
                'status': final_status,
                'total_devices': total,
                'success_count': success,
                'failed_count': failed,
                'partial_count': partial,
            },
            conn=conn,
        )
        conn.commit()
    try:
        cleanup_expired_playbook_outputs()
    except Exception:  # noqa: BLE001 - 清理失败不影响本次执行
        logger.warning('Playbook output cleanup failed', exc_info=True)

    if change_order_id:
        check = _json_loads(row.get('command_check_json'), {})
        approved_commands = (
            check.get('order_commands')
            if isinstance(check, dict) and isinstance(check.get('order_commands'), list)
            else []
        )
        _append_change_order_execution_fact(change_order_id, {
            'kind': 'execution_result',
            'execution_id': str(execution_id),
            'status': final_status,
            'total_devices': total,
            'success_count': success,
            'failed_count': failed,
            'partial_count': partial,
            'device_statuses': {
                str(device_id): str((result or {}).get('status') or '')
                for device_id, result in device_results.items()
            },
            'approved_commands': list(approved_commands),
            'rollback_device_ids': [
                str(device_id) for device_id, result in device_results.items()
                if ((result or {}).get('phases') or {}).get('rollback', {}).get('triggered')
            ],
        })

    if not encrypted:
        _emit(execution_id, {
            'type': 'notice',
            'level': 'warning',
            'message': '设备输出加密不可用，本次完整输出未保存，仅保留状态统计。',
            'timestamp': _iso(),
        })

    _emit(execution_id, {
        'type': 'complete',
        'status': final_status,
        'summary': {
            'total': total,
            'success': success,
            'failed': failed,
            'partial': partial,
        },
        'timestamp': _iso(),
    })