"""PAM 会话实时干预：暂停、恢复、消息、接管与终止。

每次干预都写 ``pam_session_interventions`` 并镜像事件墙；实时动作通过
Channels 组播到终端消费者，接管方以一次性 WebSocket 票据接入同一会话组。
"""
from __future__ import annotations

from uuid import uuid4

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from netops.core.db import engine_connection

from . import services, terminal

INTERVENTION_ACTIONS = ('pause', 'resume', 'terminate', 'notify', 'takeover', 'takeover_end')
ENGINE_ACTIONS = {'pause', 'resume', 'terminate', 'notify'}
MAX_MESSAGE_LENGTH = 500


def _safe_group(session_id):
    safe = ''.join(
        char for char in str(session_id or '') if char.isalnum() or char in {'-', '_'}
    )[:80]
    return f'pam-session-{safe}'


def group_name(session_id):
    return _safe_group(session_id)


def _session_row(session_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, tenant_id, status, requester_username, target_hostname '
            'FROM pam_sessions WHERE id = ?',
            (session_id,),
        ).fetchone()
    return dict(row) if row else None


def _record_direct(*, tenant_id, session_id, action, actor_id, reason=''):
    record = {
        'id': f'int_{uuid4().hex[:16]}',
        'tenant_id': str(tenant_id or terminal.DEFAULT_TENANT),
        'session_id': str(session_id),
        'action': action,
        'actor_id': str(actor_id or ''),
        'reason': str(reason or '')[:MAX_MESSAGE_LENGTH],
        'created_at': services._now_iso(),
    }
    with engine_connection() as conn:
        conn.execute(
            'INSERT INTO pam_session_interventions '
            '(id, tenant_id, session_id, action, actor_id, reason, created_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (
                record['id'],
                record['tenant_id'],
                record['session_id'],
                record['action'],
                record['actor_id'],
                record['reason'],
                record['created_at'],
            ),
        )
        conn.commit()
    return record


def record_intervention(*, session_id, action, actor_id, reason=''):
    normalized = str(action or '').strip().lower()
    if normalized not in INTERVENTION_ACTIONS:
        raise ValueError('不支持的会话干预动作')
    row = _session_row(session_id)
    if not row:
        raise LookupError('PAM 会话不存在')
    reason = str(reason or '').strip()[:MAX_MESSAGE_LENGTH]
    if normalized in {'pause', 'resume', 'takeover'} and str(row.get('status') or '') not in terminal.OPEN_STATUSES:
        raise ValueError('会话已结束，无法执行该动作')
    if normalized == 'notify' and not reason:
        raise ValueError('请填写要发送给会话用户的消息')
    if normalized in ENGINE_ACTIONS:
        from netops.engine.services.pam_audit_service import record_session_intervention

        record = record_session_intervention(
            tenant_id=str(row.get('tenant_id') or terminal.DEFAULT_TENANT),
            session_id=str(session_id),
            action=normalized,
            actor_id=str(actor_id or ''),
            reason=reason,
        )
    else:
        record = _record_direct(
            tenant_id=str(row.get('tenant_id') or terminal.DEFAULT_TENANT),
            session_id=session_id,
            action=normalized,
            actor_id=actor_id,
            reason=reason,
        )
    if normalized == 'terminate':
        terminal.close_session(
            session_id, reason=f'admin_terminate:{actor_id or "unknown"}'
        )
    return record


def publish(session_id, payload):
    """向终端与接管方组播事件；无消息层时安静跳过。"""
    layer = get_channel_layer()
    if layer is None:
        return False
    try:
        async_to_sync(layer.group_send)(
            _safe_group(session_id),
            {'type': 'pam.control', 'payload': payload},
        )
        return True
    except Exception:  # noqa: BLE001 - 实时通道失败不影响审计
        return False


def intervene(*, session_id, action, actor_id, reason=''):
    record = record_intervention(
        session_id=session_id, action=action, actor_id=actor_id, reason=reason
    )
    publish(session_id, {
        'type': 'intervention',
        'action': record.get('action'),
        'actor': str(actor_id or ''),
        'reason': str(reason or ''),
        'created_at': record.get('created_at'),
    })
    return record


def issue_takeover(*, session_id, user):
    """登记接管并签发一次性 WebSocket 票据。"""
    row = _session_row(session_id)
    if not row:
        raise LookupError('PAM 会话不存在')
    if str(row.get('status') or '') not in terminal.OPEN_STATUSES:
        raise ValueError('会话已结束，无法接管')
    record = record_intervention(
        session_id=session_id,
        action='takeover',
        actor_id=user.get_username(),
        reason='进入实时接管',
    )
    from rbac.ws_tickets import issue_websocket_ticket

    ticket = issue_websocket_ticket(user, ttl_seconds=60)
    publish(session_id, {
        'type': 'intervention',
        'action': 'takeover',
        'actor': user.get_username(),
        'reason': '进入实时接管',
        'created_at': record.get('created_at'),
    })
    return {
        'session_id': str(session_id),
        'intervention_id': record.get('id'),
        'ticket': ticket.key,
        'expires_in': 60,
        'ws_url': f'/ws/netops/pam/takeover/{session_id}/?ticket={ticket.key}',
        'requester_username': str(row.get('requester_username') or ''),
        'target_hostname': str(row.get('target_hostname') or ''),
    }


def list_interventions(session_id, *, limit=200):
    row = _session_row(session_id)
    if not row:
        raise LookupError('PAM 会话不存在')
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT id, action, actor_id, reason, created_at '
            'FROM pam_session_interventions WHERE session_id = ? '
            'ORDER BY created_at DESC LIMIT ?',
            (session_id, max(1, min(int(limit or 200), 500))),
        ).fetchall()
    return {'items': [dict(item) for item in rows], 'total': len(rows)}
