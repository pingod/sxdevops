"""PAM 延迟动作登记（适配层）。

对齐上游 ``POST /pam/deferred-actions``：把非凭据输入、非破坏性的高风险命令
登记为稍后执行，并记录风险等级与原因。引擎
``pam_audit_service.create_deferred_action`` 负责校验执行时间、拒绝不允许
延迟的动作类型，并按租户写入 ``pam_deferred_actions``。

本仓库额外提供按租户收敛的只读列表，数据直接读取 ``pam_deferred_actions``；
响应做白名单投影，不返回租户标识，也不复制终端输入输出。
"""
from __future__ import annotations

from datetime import datetime, timezone

MAX_ID = 128
MAX_ACTION_CODE = 120
MAX_TIME = 64
MAX_REASON = 500
DEFAULT_TENANT = 'tenant-default'
RISK_LEVELS = ('L1', 'L2', 'L3', 'L4', 'L5')
DEFAULT_RISK_LEVEL = 'L3'
STATES = ('scheduled', 'executed', 'cancelled', 'expired')

LIST_FIELDS = (
    'id', 'session_id', 'command_event_id', 'action_code', 'execute_at',
    'state', 'risk_level', 'reason', 'created_by', 'created_at',
)


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def normalize_risk_level(value) -> str:
    text = str(value or '').strip().upper()
    if not text:
        return DEFAULT_RISK_LEVEL
    if text not in RISK_LEVELS:
        raise ValueError('risk_level 仅支持 L1、L2、L3、L4 或 L5。')
    return text


def normalize_execute_at(value, *, now=None) -> str:
    """校验执行时间：必须是带时区的 ISO-8601，且晚于当前时间。"""
    text = _text(value, 'execute_at', MAX_TIME, required=True)
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('execute_at 必须是 ISO-8601 时间。') from None
    if parsed.tzinfo is None:
        raise ValueError('execute_at 必须包含时区。')
    current = now or datetime.now(timezone.utc)
    if parsed <= current:
        raise ValueError('execute_at 必须晚于当前时间。')
    return parsed.replace(microsecond=0).isoformat()


def normalize_state(value) -> str:
    text = str(value or '').strip().lower()
    if not text or text == 'all':
        return ''
    if text not in STATES:
        raise ValueError('state 仅支持 scheduled、executed、cancelled 或 expired。')
    return text


def normalize_bool(value, field: str, default: bool = False) -> bool:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off'):
        return False
    raise ValueError(f'{field} 必须是布尔值。')


def _positive_int(value, field: str, default: int, maximum: int) -> int:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if number < 1:
        raise ValueError(f'{field} 必须大于 0。')
    return min(number, maximum)


def _paging(params) -> tuple[int, int]:
    query = params if hasattr(params, 'get') else {}
    page = _positive_int(query.get('page'), 'page', 1, 100000)
    page_size = _positive_int(query.get('page_size'), 'page_size', 20, 200)
    return page, page_size


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'unknown')


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def _row_dict(row) -> dict:
    if row is None:
        return {}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _project(row) -> dict:
    item = _row_dict(row)
    return {
        'id': str(item.get('id') or ''),
        'session_id': str(item.get('session_id') or ''),
        'command_event_id': str(item.get('command_event_id') or ''),
        'action_code': str(item.get('action_code') or ''),
        'execute_at': str(item.get('execute_at') or ''),
        'state': str(item.get('state') or 'scheduled'),
        'risk_level': str(item.get('risk_level') or DEFAULT_RISK_LEVEL),
        'reason': str(item.get('reason') or ''),
        'created_by': str(item.get('created_by') or ''),
        'created_at': str(item.get('created_at') or ''),
    }


def _select_columns() -> str:
    return ', '.join(LIST_FIELDS)


def list_deferred_actions(conn, user, params) -> dict:
    """按租户分页读取延迟动作，可选状态与“仅本人”过滤。"""
    query = params if hasattr(params, 'get') else {}
    state = normalize_state(query.get('state'))
    mine = normalize_bool(query.get('mine'), 'mine', False)
    page, page_size = _paging(query)
    tenant_id = _tenant_id(user)

    clauses = ['tenant_id = ?']
    values = [tenant_id]
    if state:
        clauses.append('state = ?')
        values.append(state)
    if mine:
        clauses.append('created_by = ?')
        values.append(_user_id(user))
    where = ' AND '.join(clauses)

    count_row = conn.execute(
        f'SELECT COUNT(*) AS total FROM pam_deferred_actions WHERE {where}',
        tuple(values),
    ).fetchone()
    total = int(_row_dict(count_row).get('total') or 0)

    rows = conn.execute(
        f'SELECT {_select_columns()} FROM pam_deferred_actions WHERE {where} '
        'ORDER BY execute_at ASC, id ASC LIMIT ? OFFSET ?',
        tuple(values) + (page_size, (page - 1) * page_size),
    ).fetchall()
    items = [_project(row) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': page,
        'page_size': page_size,
    }


def create_deferred_action(user, data) -> dict:
    """登记一条延迟动作；引擎负责拒绝凭据输入与破坏性变更。"""
    payload = data if isinstance(data, dict) else {}
    session_id = _text(payload.get('session_id'), 'session_id', MAX_ID)
    command_event_id = _text(
        payload.get('command_event_id'), 'command_event_id', MAX_ID,
    )
    action_code = _text(
        payload.get('action_code'), 'action_code', MAX_ACTION_CODE, required=True,
    )
    execute_at = normalize_execute_at(payload.get('execute_at'))
    risk_level = normalize_risk_level(payload.get('risk_level'))
    reason = _text(payload.get('reason'), 'reason', MAX_REASON)

    from netops.engine.services.pam_audit_service import create_deferred_action as engine_create

    result = engine_create(
        tenant_id=_tenant_id(user),
        session_id=session_id or None,
        command_event_id=command_event_id or None,
        action_code=action_code,
        execute_at=execute_at,
        created_by=_user_id(user),
        risk_level=risk_level,
        reason=reason,
    )
    return _project(result)
