"""告警规则辅助、通知静默与维护窗口的本地控制面逻辑。

规则和维护窗口复用引擎的 alert_rule_service / alert_maintenance_service；
静默表没有引擎 CRUD，这里补最小实现并复用引擎的匹配函数。
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

DEFAULT_TENANT_ID = 'tenant-default'
SILENCE_STATUSES = {'active', 'expired', 'all'}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_timestamp(value, field):
    raw = str(value or '').strip()
    if not raw:
        raise ValueError(f'{field} 不能为空。')
    try:
        parsed = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError(f'{field} 必须是 ISO 时间。') from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def validate_silence_payload(payload):
    reason = str(payload.get('reason') or '').strip()
    if not reason:
        raise ValueError('静默原因不能为空。')
    starts_at = str(payload.get('starts_at') or _now())
    ends_at = str(payload.get('ends_at') or '').strip()
    start_dt = _parse_timestamp(starts_at, 'starts_at')
    end_dt = _parse_timestamp(ends_at, 'ends_at')
    if start_dt >= end_dt:
        raise ValueError('结束时间必须晚于开始时间。')
    scope = payload.get('scope')
    if scope is None:
        scope = {}
    if not isinstance(scope, dict):
        raise ValueError('静默范围必须是对象。')
    unknown = set(scope) - {'device_ids', 'site_ids', 'alert_types', 'types'}
    if unknown:
        raise ValueError(f'静默范围包含不支持的字段：{", ".join(sorted(unknown))}')
    normalized_scope = {}
    for key in ('device_ids', 'site_ids', 'alert_types', 'types'):
        values = scope.get(key)
        if values is None:
            continue
        if not isinstance(values, (list, tuple, set)):
            raise ValueError(f'静默范围 {key} 必须是数组。')
        cleaned = [str(item).strip() for item in values if str(item).strip()]
        if cleaned:
            normalized_scope[key] = cleaned
    return {
        'reason': reason,
        'starts_at': start_dt.isoformat(),
        'ends_at': end_dt.isoformat(),
        'scope': normalized_scope,
    }


def ensure_rule_settings(conn):
    """保证规则变更历史外键引用的默认设置行存在。"""
    conn.execute(
        """INSERT INTO alert_rule_settings (id, updated_at)
           VALUES ('default', ?)
           ON CONFLICT (id) DO NOTHING""",
        (_now(),),
    )
    conn.commit()


def list_silences(conn, status='active', limit=100):
    normalized = str(status or 'active').lower()
    if normalized not in SILENCE_STATUSES:
        raise ValueError('静默状态只能是 active、expired 或 all。')
    now = _now()
    conn.execute(
        "UPDATE alert_silences SET status = 'expired' WHERE status = 'active' AND ends_at < ?",
        (now,),
    )
    clauses = ['tenant_id = ?']
    values = [DEFAULT_TENANT_ID]
    if normalized != 'all':
        clauses.append('status = ?')
        values.append(normalized)
    rows = conn.execute(
        f"""SELECT id, tenant_id, scope_json, reason, starts_at, ends_at,
                   created_by, status, created_at
              FROM alert_silences
             WHERE {' AND '.join(clauses)}
             ORDER BY starts_at DESC
             LIMIT ?""",
        tuple([*values, max(1, min(int(limit or 100), 500))]),
    ).fetchall()
    conn.commit()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['scope'] = json.loads(item.pop('scope_json') or '{}')
        except (TypeError, ValueError):
            item['scope'] = {}
        items.append(item)
    return {'items': items, 'total': len(items)}


def create_silence(conn, payload, actor):
    normalized = validate_silence_payload(payload)
    silence_id = f'silence_{uuid.uuid4().hex[:16]}'
    now = _now()
    created_by = str(actor or 'system')[:128]
    conn.execute(
        """INSERT INTO alert_silences
           (id, tenant_id, scope_json, reason, starts_at, ends_at, created_by, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)""",
        (silence_id, DEFAULT_TENANT_ID,
         json.dumps(normalized['scope'], ensure_ascii=False), normalized['reason'],
         normalized['starts_at'], normalized['ends_at'], created_by, now),
    )
    conn.commit()
    return {
        'id': silence_id,
        'tenant_id': DEFAULT_TENANT_ID,
        'scope': normalized['scope'],
        'reason': normalized['reason'],
        'starts_at': normalized['starts_at'],
        'ends_at': normalized['ends_at'],
        'created_by': created_by,
        'status': 'active',
        'created_at': now,
    }


def expire_silence(conn, silence_id):
    cursor = conn.execute(
        "UPDATE alert_silences SET status = 'expired' "
        "WHERE id = ? AND tenant_id = ? AND status = 'active'",
        (silence_id, DEFAULT_TENANT_ID),
    )
    if not getattr(cursor, 'rowcount', 0):
        conn.rollback()
        raise LookupError('生效中的静默不存在。')
    conn.commit()
    return {'id': silence_id, 'status': 'expired'}


def evaluate_silence(conn, alert):
    """Return the matching active silence for one alert, without changing state."""
    from netops.engine.services.alert_control_service import find_active_silence_for_alert

    if not isinstance(alert, dict):
        raise ValueError('alert 必须是对象。')
    if not alert.get('tenant_id'):
        alert = {**alert, 'tenant_id': DEFAULT_TENANT_ID}
    match = find_active_silence_for_alert(alert, connection=conn)
    return {'silenced': bool(match), 'silence': match}
