"""配置漂移通知策略与发送。

漂移扫描发现新漂移（或恢复）后，按策略通过引擎通知渠道发送告警。
策略默认关闭；同一设备同一事件类型在冷却窗口内只发送一次。
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

logger = logging.getLogger('netops.config')

DEFAULT_POLICY = {
    'enabled': False,
    'cooldown_minutes': 360,
    'notify_on_recovery': False,
    'updated_by': '',
    'updated_at': '',
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def get_policy(conn):
    row = conn.execute(
        '''
        SELECT enabled, cooldown_minutes, notify_on_recovery, updated_by, updated_at
        FROM config_drift_notification_policy WHERE id = 'default'
        ''',
    ).fetchone()
    if not row:
        return dict(DEFAULT_POLICY)
    item = dict(row)
    return {
        'enabled': bool(item.get('enabled')),
        'cooldown_minutes': int(item.get('cooldown_minutes') or DEFAULT_POLICY['cooldown_minutes']),
        'notify_on_recovery': bool(item.get('notify_on_recovery')),
        'updated_by': item.get('updated_by') or '',
        'updated_at': item.get('updated_at') or '',
    }


def update_policy(conn, payload, actor=''):
    payload = payload or {}
    try:
        cooldown = int(payload.get('cooldown_minutes') or DEFAULT_POLICY['cooldown_minutes'])
    except (TypeError, ValueError):
        raise ValueError('cooldown_minutes 必须是整数') from None
    if cooldown < 5 or cooldown > 10080:
        raise ValueError('cooldown_minutes 需在 5 到 10080 之间')
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_drift_notification_policy (
            id, enabled, cooldown_minutes, notify_on_recovery, updated_by, updated_at
        ) VALUES ('default', ?, ?, ?, ?, ?)
        ON CONFLICT (id) DO UPDATE SET
          enabled = excluded.enabled,
          cooldown_minutes = excluded.cooldown_minutes,
          notify_on_recovery = excluded.notify_on_recovery,
          updated_by = excluded.updated_by,
          updated_at = excluded.updated_at
        ''',
        (
            1 if payload.get('enabled') else 0, cooldown,
            1 if payload.get('notify_on_recovery') else 0, actor, now,
        ),
    )
    conn.commit()
    return get_policy(conn)


def list_log(conn, limit=50):
    limit = max(1, min(int(limit or 50), 200))
    rows = conn.execute(
        '''
        SELECT id, device_id, hostname, event_type, notified_at, results_json
        FROM config_drift_notification_log
        ORDER BY notified_at DESC LIMIT ?
        ''',
        (limit,),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            results = json.loads(item.pop('results_json', '[]') or '[]')
        except ValueError:
            results = []
        item['results'] = results if isinstance(results, list) else []
        items.append(item)
    return items


def _within_cooldown(conn, device_id, event_type, cooldown_minutes):
    row = conn.execute(
        '''
        SELECT notified_at FROM config_drift_notification_log
        WHERE device_id = ? AND event_type = ?
        ORDER BY notified_at DESC LIMIT 1
        ''',
        (device_id, event_type),
    ).fetchone()
    if not row:
        return False
    last = _parse_time(row['notified_at'])
    if last is None:
        return False
    return datetime.now(timezone.utc) - last < timedelta(minutes=cooldown_minutes)


def build_alert(event):
    hostname = event.get('hostname') or event.get('device_id') or ''
    event_type = event.get('event_type') or 'drifted'
    if event_type == 'recovered':
        title = f'配置漂移已恢复 - {hostname}'
        severity = 'info'
        message = '设备配置已重新与基线一致。'
    else:
        title = f'配置漂移告警 - {hostname}'
        severity = 'major' if int(event.get('changed_lines') or 0) >= 20 else 'warning'
        message = (
            f"检测到配置漂移：+{event.get('added_lines', 0)} / "
            f"-{event.get('removed_lines', 0)} / ~{event.get('changed_lines', 0)} 行；"
            f"基线来源 {event.get('baseline_source') or 'previous'}。"
        )
    return {
        'title': title,
        'severity': severity,
        'device_id': event.get('device_id') or '',
        'hostname': hostname,
        'ip_address': event.get('ip_address') or '',
        'metric': 'config_drift.changed_lines',
        'message': message,
        'status': 'open',
        'source': 'config_drift',
        'link': '/netops/config/drift',
    }


def notify_event(conn, event):
    """按策略发送一条漂移通知并记录日志；未启用或冷却中直接跳过。"""
    policy = get_policy(conn)
    if not policy['enabled']:
        return {'sent': False, 'reason': 'disabled'}
    event_type = event.get('event_type') or 'drifted'
    if event_type == 'recovered' and not policy['notify_on_recovery']:
        return {'sent': False, 'reason': 'recovery_disabled'}
    if _within_cooldown(conn, event.get('device_id'), event_type, policy['cooldown_minutes']):
        return {'sent': False, 'reason': 'cooldown'}

    from netops.engine.services.notification_service import (
        automatic_notifications_enabled,
        dispatch_to_all_users,
    )

    if not automatic_notifications_enabled():
        return {'sent': False, 'reason': 'automatic_dispatch_disabled'}
    alert = build_alert(event)
    try:
        results = dispatch_to_all_users(alert, raise_on_error=False) or []
    except Exception:  # noqa: BLE001 - 通知失败不影响扫描结果
        logger.warning('配置漂移通知发送失败', exc_info=True)
        results = [{'platform': 'dispatch', 'success': False, 'error': 'dispatch_failed'}]
    now = _now()
    conn.execute(
        '''
        INSERT INTO config_drift_notification_log (
            id, device_id, hostname, event_type, notified_at, results_json
        ) VALUES (?, ?, ?, ?, ?, ?)
        ''',
        (
            str(uuid.uuid4()), event.get('device_id') or '',
            event.get('hostname') or '', event_type, now,
            json.dumps(results, ensure_ascii=False)[:20000],
        ),
    )
    conn.commit()
    return {'sent': True, 'results': results}
