"""PAM 外发审计事件：目标类型校验、载荷收敛与排队投递。"""
from __future__ import annotations

import json
import re

DESTINATIONS = ('syslog', 'cef', 'json', 'webhook', 'kafka', 'api')
MAX_EVENT_TYPE = 100
MAX_SESSION_ID = 128
MAX_PAYLOAD_BYTES = 32768
DEFAULT_EVENT_TYPE = 'pam.audit'


def normalize_destination(value) -> str:
    destination = str(value or 'json').strip().lower()
    if destination not in DESTINATIONS:
        raise ValueError(
            '不支持的外发目标类型，可选 syslog/cef/json/webhook/kafka/api。',
        )
    return destination


def normalize_event_type(value) -> str:
    raw = str(value or DEFAULT_EVENT_TYPE).strip() or DEFAULT_EVENT_TYPE
    if len(raw) > MAX_EVENT_TYPE:
        raise ValueError(f'事件类型不能超过 {MAX_EVENT_TYPE} 个字符。')
    return re.sub(r'[^A-Za-z0-9_.:/-]', '_', raw)[:MAX_EVENT_TYPE]


def normalize_session_id(value) -> str | None:
    if value in (None, ''):
        return None
    normalized = str(value).strip()
    if not normalized:
        return None
    if len(normalized) > MAX_SESSION_ID:
        raise ValueError(f'会话 ID 不能超过 {MAX_SESSION_ID} 个字符。')
    return normalized


def normalize_payload(value) -> dict:
    if value in (None, ''):
        return {}
    if not isinstance(value, dict):
        raise ValueError('payload 必须是 JSON 对象。')
    encoded = json.dumps(value, ensure_ascii=False, default=str).encode('utf-8')
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise ValueError(f'payload 不能超过 {MAX_PAYLOAD_BYTES} 字节。')
    return value


def _project(payload, event_type, session_id) -> dict:
    raw = payload if isinstance(payload, dict) else {}
    return {
        'id': str(raw.get('id') or ''),
        'session_id': session_id,
        'event_type': event_type,
        'destination_type': str(raw.get('destination_type') or ''),
        'state': str(raw.get('state') or 'queued'),
        'metadata_keys': [str(item) for item in (raw.get('metadata_keys') or [])],
        'created_at': str(raw.get('created_at') or ''),
    }


def queue_event(conn, data, tenant_id='') -> dict:
    """校验并排队一条外发审计事件；会话不存在返回 LookupError。"""
    payload = data if isinstance(data, dict) else {}
    destination = normalize_destination(payload.get('destination_type'))
    event_type = normalize_event_type(payload.get('event_type'))
    session_id = normalize_session_id(payload.get('session_id'))
    event_payload = normalize_payload(payload.get('payload'))
    if session_id:
        row = conn.execute(
            'SELECT id FROM pam_sessions WHERE id = ?', (session_id,),
        ).fetchone()
        if not row:
            raise LookupError('PAM 会话不存在')
    from netops.engine.services import pam_audit_service

    try:
        result = pam_audit_service.queue_external_event(
            tenant_id=str(tenant_id or '').strip() or 'tenant-default',
            session_id=session_id,
            event_type=event_type,
            destination_type=destination,
            payload=event_payload,
        )
    except ValueError as exc:
        if 'unsupported external event destination' in str(exc).lower():
            raise ValueError(
                '不支持的外发目标类型，可选 syslog/cef/json/webhook/kafka/api。',
            ) from exc
        raise ValueError('外发审计事件提交失败，请检查事件载荷。') from exc
    return _project(result, event_type, session_id)
