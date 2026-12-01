"""故障事件（monitoring_incidents）处理流的状态机与关联查询。

引擎负责事件投影与告警状态同步；本模块补充 SxDevOps 侧的显式状态机、
工单关联、汇总统计与聚合规则联动，避免页面直接调用引擎时绕过非法流转。
"""
from __future__ import annotations

from datetime import datetime

from netops.core.db import engine_connection

from . import incident_aggregation

ACTIVE_STATUSES = ('open', 'acknowledged', 'investigating')

ACTION_TARGETS = {
    'acknowledge': 'acknowledged',
    'investigate': 'investigating',
    'resolve': 'resolved',
}

STATUS_TRANSITIONS = {
    'open': {'acknowledged', 'investigating', 'resolved'},
    'acknowledged': {'investigating', 'resolved'},
    'investigating': {'resolved'},
    'resolved': set(),
}

STATUS_LABELS = {
    'open': '待处理',
    'acknowledged': '已确认',
    'investigating': '处理中',
    'resolved': '已解决',
}


def ensure_transition(current, target):
    """校验状态流转；同状态重复提交视为幂等成功。"""
    current = str(current or '').strip().lower()
    target = str(target or '').strip().lower()
    if target not in STATUS_LABELS:
        raise ValueError('不支持的故障事件状态')
    if current == target:
        return target
    allowed = STATUS_TRANSITIONS.get(current)
    if allowed is None:
        raise ValueError('故障事件状态无法识别')
    if target not in allowed:
        raise ValueError(
            f'不允许从「{STATUS_LABELS.get(current, current)}」流转到'
            f'「{STATUS_LABELS[target]}」'
        )
    return target


def ensure_assignable(current):
    """已解决事件不允许再改派，必须先保持只读历史。"""
    current = str(current or '').strip().lower()
    if current == 'resolved':
        raise ValueError('已解决的故障事件不能改派处理人')
    return current


def linked_tickets(conn, incident_id_value, limit=20):
    """返回由该故障事件创建的工单摘要，不含内部字段。"""
    rows = conn.execute(
        """
        SELECT id, ticket_number, title, status, priority, severity,
               assigned_group_id, assignee_username, created_at, closed_at
          FROM incident_tickets
         WHERE source_incident_id = ?
         ORDER BY created_at DESC
         LIMIT ?
        """,
        (incident_id_value, int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def summary(conn):
    """活动故障事件的级别/状态分布与影响设备数。"""
    rows = conn.execute(
        """
        SELECT status, severity, COUNT(*) AS c
          FROM monitoring_incidents
         WHERE status IN ('open', 'acknowledged', 'investigating')
         GROUP BY status, severity
        """
    ).fetchall()
    payload = {
        'active_total': 0,
        'open': 0,
        'acknowledged': 0,
        'investigating': 0,
        'critical': 0,
        'major': 0,
        'warning': 0,
        'info': 0,
        'impact_device_count': 0,
    }
    for row in rows:
        count = int(row['c'] or 0)
        status = str(row['status'] or '')
        severity = str(row['severity'] or '')
        payload['active_total'] += count
        if status in payload:
            payload[status] += count
        if severity in payload:
            payload[severity] += count
    device_row = conn.execute(
        """
        SELECT COUNT(DISTINCT a.device_id) AS c
          FROM monitoring_incidents i
          JOIN monitoring_incident_alerts ia ON ia.incident_id = i.id
          JOIN alert_events a ON a.id = ia.alert_id
         WHERE i.status IN ('open', 'acknowledged', 'investigating')
           AND COALESCE(a.device_id, '') <> ''
        """
    ).fetchone()
    payload['impact_device_count'] = int((device_row or {}).get('c') or 0)
    return payload


def _engine():
    from netops.engine.services import monitoring_incident_service

    return monitoring_incident_service


def _incident_rows(conn):
    rows = conn.execute(
        """
        SELECT i.id, i.incident_key, i.title, i.summary, i.severity, i.site,
               i.primary_device_id, i.first_seen_at, i.last_seen_at,
               d.hostname, d.ip_address
          FROM monitoring_incidents i
          LEFT JOIN devices d ON d.id = i.primary_device_id
         WHERE i.status IN ('open', 'acknowledged', 'investigating')
        """
    ).fetchall()
    return {str(row['id']): dict(row) for row in rows}


def _notification_channels(conn, platforms):
    """读取已启用的全局通知渠道；空列表表示不限制平台。"""
    wanted = {str(value).strip().lower() for value in platforms or []}
    rows = conn.execute(
        'SELECT platform, webhook_url, enabled, secret '
        'FROM global_notification_channels'
    ).fetchall()
    channels = {}
    for row in rows:
        item = dict(row)
        platform = str(item.get('platform') or '').strip().lower()
        if platform not in incident_aggregation.NOTIFY_CHANNELS:
            continue
        if wanted and platform not in wanted:
            continue
        if not _enabled(item.get('enabled')):
            continue
        webhook = str(item.get('webhook_url') or '').strip()
        if not webhook:
            continue
        channels[platform] = {
            'webhook_url': webhook,
            'enabled': True,
            'secret': str(item.get('secret') or ''),
        }
    return channels


def _enabled(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _notification_alert(item, status):
    hostname = str(item.get('hostname') or item.get('primary_device_id') or '').strip()
    title = str(item.get('title') or '')
    if status == 'resolved':
        message = f'故障事件已恢复：{item.get("summary") or title}'
    else:
        message = str(item.get('summary') or title)
    return {
        'title': title or '故障事件',
        'object_name': hostname or str(item.get('site') or '') or '故障事件',
        'ip_address': str(item.get('ip_address') or '-'),
        'status': status,
        'severity': str(item.get('severity') or 'warning'),
        'message': message,
        'first_occurrence': _display_time(item.get('first_seen_at')),
        'last_occurrence': _display_time(item.get('last_seen_at')),
        'lang': 'zh',
    }


def _display_time(value):
    text = str(value or '').strip()
    if not text:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return text
    return parsed.strftime('%Y-%m-%d %H:%M:%S')


def sync_with_policy(conn):
    """按页面聚合规则同步事件，并对新开/恢复事件发送全局通知。

    通知失败不会中断事件投影：引擎同步提交后，通知结果以计数返回。
    自动通知开关关闭时只同步事件，不投递。
    """
    from netops.engine.services import notification_service

    rules = incident_aggregation.get_rules(conn)
    policy = incident_aggregation.grouping_policy(conn)
    before_active = _incident_rows(conn)
    before_ids = set(before_active)
    _engine().sync_incidents(
        conn, return_incidents=False, grouping_policy=policy,
    )
    after_active = _incident_rows(conn)
    after_ids = set(after_active)

    opened = [after_active[key] for key in sorted(after_ids - before_ids)]
    resolved = [before_active[key] for key in sorted(before_ids - after_ids)]
    payload = {
        'synced': True,
        'grouping_enabled': bool(policy),
        'group_by': rules['group_by'],
        'opened': len(opened),
        'resolved': len(resolved),
        'notified': 0,
        'notification_failures': 0,
        'notification_skipped': '',
    }

    to_notify = []
    if rules['notify_on_open']:
        to_notify.extend(('active', item) for item in opened)
    if rules['notify_on_resolve']:
        to_notify.extend(('resolved', item) for item in resolved)
    if not to_notify:
        return payload
    if not notification_service.automatic_notifications_enabled():
        payload['notification_skipped'] = 'automatic_notifications_disabled'
        return payload
    channels = _notification_channels(conn, rules['notify_channels'])
    if not channels:
        payload['notification_skipped'] = 'no_enabled_channel'
        return payload

    for status, item in to_notify:
        try:
            results = notification_service.send_all_channels(
                channels, _notification_alert(item, status),
            )
        except Exception:  # noqa: BLE001 - 通知失败不影响事件投影
            payload['notification_failures'] += 1
            continue
        succeeded = sum(1 for result in results if result.get('success'))
        payload['notified'] += succeeded
        payload['notification_failures'] += len(results) - succeeded
    return payload


def scheduled_sync():
    """调度进程入口：按当前规则同步事件并联动通知。"""
    with engine_connection() as conn:
        return sync_with_policy(conn)
