"""PAM 命令审批请求（适配层）。

对齐上游 ``POST /pam/approvals`` 与 ``POST /pam/approvals/{id}/decision``：
对 ``CONFIRM`` 命令事件发起审批，由另一名已完成 MFA 校验的账号通过或拒绝。
审批记录只保留命令事件引用与安全元数据，不复制终端输入输出。

本仓库额外提供按租户收敛的只读列表与详情，数据直接读取
``pam_approval_requests``；响应做白名单投影，不返回租户标识。
"""
from __future__ import annotations

MAX_ID = 128
MAX_REASON = 500
MAX_NOTE = 500
DEFAULT_TTL = 900
MIN_TTL = 60
MAX_TTL = 86400
DEFAULT_TENANT = 'tenant-default'
STATES = ('pending', 'approved', 'denied', 'expired')

LIST_FIELDS = (
    'id', 'session_id', 'command_event_id', 'requester_id', 'approver_id',
    'state', 'reason', 'mfa_verified', 'expires_at', 'decided_at',
    'decision_note', 'created_at',
)


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def normalize_ttl(value) -> int:
    if value in (None, ''):
        return DEFAULT_TTL
    if isinstance(value, bool):
        raise ValueError('ttl_seconds 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError('ttl_seconds 必须是整数。') from None
    if not MIN_TTL <= number <= MAX_TTL:
        raise ValueError(f'ttl_seconds 必须在 {MIN_TTL}–{MAX_TTL} 之间。')
    return number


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


def normalize_state(value) -> str:
    text = str(value or '').strip().lower()
    if not text or text == 'all':
        return ''
    if text not in STATES:
        raise ValueError('state 仅支持 pending、approved、denied 或 expired。')
    return text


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
        'requester_id': str(item.get('requester_id') or ''),
        'approver_id': str(item.get('approver_id') or ''),
        'state': str(item.get('state') or 'pending'),
        'reason': str(item.get('reason') or ''),
        'mfa_verified': bool(item.get('mfa_verified')),
        'expires_at': str(item.get('expires_at') or ''),
        'decided_at': str(item.get('decided_at') or ''),
        'decision_note': str(item.get('decision_note') or ''),
        'created_at': str(item.get('created_at') or ''),
    }


def _select_columns() -> str:
    return ', '.join(LIST_FIELDS)


def list_approvals(conn, user, params) -> dict:
    """按租户分页读取审批请求，可选状态与“仅本人”过滤。"""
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
        clauses.append('requester_id = ?')
        values.append(_user_id(user))
    where = ' AND '.join(clauses)

    count_row = conn.execute(
        f'SELECT COUNT(*) AS total FROM pam_approval_requests WHERE {where}',
        tuple(values),
    ).fetchone()
    total = int(_row_dict(count_row).get('total') or 0)

    rows = conn.execute(
        f'SELECT {_select_columns()} FROM pam_approval_requests WHERE {where} '
        'ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
        tuple(values) + (page_size, (page - 1) * page_size),
    ).fetchall()
    items = [_project(row) for row in rows]
    return {
        'items': items,
        'total': total,
        'page': page,
        'page_size': page_size,
    }


def get_approval(conn, user, approval_id) -> dict:
    approval_id = _text(approval_id, 'approval_id', MAX_ID, required=True)
    row = conn.execute(
        f'SELECT {_select_columns()} FROM pam_approval_requests '
        'WHERE id = ? AND tenant_id = ?',
        (approval_id, _tenant_id(user)),
    ).fetchone()
    if not row:
        raise LookupError('审批请求不存在。')
    return _project(row)


def request_approval(user, data) -> dict:
    """为本人会话中的 CONFIRM 命令事件创建审批请求。"""
    payload = data if isinstance(data, dict) else {}
    session_id = _text(payload.get('session_id'), 'session_id', MAX_ID, required=True)
    command_event_id = _text(
        payload.get('command_event_id'), 'command_event_id', MAX_ID, required=True,
    )
    reason = _text(payload.get('reason'), 'reason', MAX_REASON)
    ttl_seconds = normalize_ttl(payload.get('ttl_seconds'))

    from netops.engine.services.pam_audit_service import create_approval_request

    result = create_approval_request(
        tenant_id=_tenant_id(user),
        session_id=session_id,
        command_event_id=command_event_id,
        requester_id=_user_id(user),
        reason=reason,
        ttl_seconds=ttl_seconds,
    )
    item = _row_dict(result)
    return {
        'id': str(item.get('id') or ''),
        'session_id': str(item.get('session_id') or ''),
        'command_event_id': str(item.get('command_event_id') or ''),
        'state': str(item.get('state') or 'pending'),
        'expires_at': str(item.get('expires_at') or ''),
    }


def decide_approval(approval_id, user, data) -> dict:
    """通过或拒绝审批；通过必须声明已完成 MFA 校验。"""
    approval_id = _text(approval_id, 'approval_id', MAX_ID, required=True)
    payload = data if isinstance(data, dict) else {}
    if payload.get('approved') in (None, ''):
        raise ValueError('approved 必须是布尔值。')
    approved = normalize_bool(payload.get('approved'), 'approved')
    mfa_verified = normalize_bool(payload.get('mfa_verified'), 'mfa_verified', False)
    decision_note = _text(payload.get('decision_note'), 'decision_note', MAX_NOTE)

    from netops.engine.services.pam_audit_service import decide_approval as engine_decide

    result = engine_decide(
        approval_id,
        approver_id=_user_id(user),
        approved=approved,
        mfa_verified=mfa_verified,
        decision_note=decision_note,
        tenant_id=_tenant_id(user),
    )
    item = _row_dict(result)
    return {
        'id': str(item.get('id') or approval_id),
        'state': str(item.get('state') or ''),
        'approver_id': str(item.get('approver_id') or ''),
        'mfa_verified': bool(item.get('mfa_verified')),
        'command_event_id': str(item.get('command_event_id') or ''),
    }
