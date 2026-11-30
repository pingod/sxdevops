"""Wave 7 PAM JIT 临时授权与 break-glass 复核。

授权创建、校验与吊销委托给 vendored 引擎的 ``pam_audit_service``；本模块
补充列表查询、租户回落与字段归一。break-glass 创建强制要求 MFA：视图先
用 ``netops.core.mfa`` 在服务端校验动态码，再把 ``mfa_verified=True`` 传给
引擎；客户端自报的验证结果一律忽略。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from netops.core.db import engine_connection

DEFAULT_TENANT = 'tenant-default'
GRANT_STATES = ('active', 'revoked', 'expired')
GRANT_STATE_LABELS = {'active': '生效中', 'revoked': '已吊销', 'expired': '已过期'}


def _service():
    from netops.engine.services import pam_audit_service

    return pam_audit_service


def tenant_of(user):
    return str((user or {}).get('tenant_id') or DEFAULT_TENANT)


def actor_of(user):
    user = user or {}
    return str(user.get('username') or user.get('id') or 'unknown')


def _parse_moment(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def _decorate(row, *, now=None):
    item = dict(row)
    now = now or datetime.now(timezone.utc)
    try:
        item['scope'] = json.loads(item.pop('scope_json', '') or '{}')
    except (TypeError, ValueError):
        item['scope'] = {}
    for field in ('allowed_actions', 'denied_actions'):
        raw = item.pop(f'{field}_json', '[]')
        try:
            value = json.loads(raw or '[]')
        except (TypeError, ValueError):
            value = []
        item[field] = value if isinstance(value, list) else []
    item['state_label'] = GRANT_STATE_LABELS.get(str(item.get('state')), item.get('state') or '')
    ends = _parse_moment(item.get('ends_at'))
    item['expired'] = bool(
        item.get('state') == 'active' and ends is not None and ends < now
    )
    return item


def list_grants(*, page=1, page_size=20, state='', subject=''):
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 200))
    clauses = []
    params = []
    state = str(state or '').strip().lower()
    if state:
        if state not in GRANT_STATES:
            raise ValueError(f'未知授权状态: {state}')
        clauses.append('state = ?')
        params.append(state)
    subject = str(subject or '').strip()
    if subject:
        clauses.append('LOWER(subject_user_id) LIKE ?')
        params.append(f'%{subject.lower()}%')
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        total_row = conn.execute(
            f'SELECT COUNT(*) AS total FROM pam_jit_grants{where}', tuple(params)
        ).fetchone()
        total = int(dict(total_row).get('total') or 0) if total_row else 0
        rows = conn.execute(
            f'SELECT * FROM pam_jit_grants{where} '
            'ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
            tuple(params + [page_size, (page - 1) * page_size]),
        ).fetchall()
    now = datetime.now(timezone.utc)
    return {
        'items': [_decorate(row, now=now) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + page_size - 1) // page_size),
    }


def get_grant(grant_id):
    grant_id = str(grant_id or '').strip()
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM pam_jit_grants WHERE id = ?', (grant_id,)
        ).fetchone()
    if not row:
        raise LookupError('JIT 授权不存在')
    return _decorate(row)


def _action_list(value, field):
    if value in (None, ''):
        return []
    if not isinstance(value, list):
        raise ValueError(f'{field} 必须是数组')
    items = []
    for item in value:
        text = str(item or '').strip()
        if text and text not in items:
            items.append(text)
    if len(items) > 50:
        raise ValueError(f'{field} 最多 50 项')
    return items


def create_grant(payload, *, user, is_admin=False, mfa_verified=False):
    data = payload if isinstance(payload, dict) else {}
    actor = actor_of(user)
    subject = str(data.get('subject_user_id') or '').strip()
    if not subject or not is_admin:
        subject = actor
    scope = data.get('scope')
    if scope in (None, ''):
        scope = {}
    if not isinstance(scope, dict):
        raise ValueError('scope 必须是对象')
    reason = str(data.get('reason') or '').strip()
    break_glass = bool(data.get('break_glass'))
    if break_glass and not mfa_verified:
        raise PermissionError('break-glass 授权需要先通过 MFA 动态码验证')
    result = _service().create_jit_grant(
        tenant_id=tenant_of(user),
        subject_user_id=subject,
        scope=scope,
        allowed_actions=_action_list(data.get('allowed_actions'), 'allowed_actions'),
        denied_actions=_action_list(data.get('denied_actions'), 'denied_actions'),
        created_by=actor,
        reason=reason,
        starts_at=data.get('starts_at') or None,
        ends_at=data.get('ends_at') or None,
        break_glass=break_glass,
        mfa_verified=bool(mfa_verified),
    )
    return result


def revoke_grant(grant_id, *, user):
    return _service().revoke_jit_grant(
        str(grant_id or '').strip(),
        tenant_id=tenant_of(user),
        actor_id=actor_of(user),
    )


def check_grant(grant_id, payload, *, user, is_admin=False):
    data = payload if isinstance(payload, dict) else {}
    action = str(data.get('action') or '').strip()
    if not action:
        raise ValueError('请提供要校验的动作')
    subject = actor_of(user)
    if is_admin and str(data.get('subject_user_id') or '').strip():
        subject = str(data['subject_user_id']).strip()
    return _service().check_jit_grant(
        grant_id=str(grant_id or '').strip(),
        tenant_id=tenant_of(user),
        subject_user_id=subject,
        action=action,
        at=data.get('at') or None,
    )


def review_break_glass(grant_id, payload, *, user):
    data = payload if isinstance(payload, dict) else {}
    if 'accepted' not in data:
        raise ValueError('请给出复核结论（accepted）')
    return _service().review_break_glass(
        grant_id=str(grant_id or '').strip(),
        tenant_id=tenant_of(user),
        reviewed_by=actor_of(user),
        accepted=bool(data.get('accepted')),
        note=str(data.get('note') or '').strip()[:500],
    )