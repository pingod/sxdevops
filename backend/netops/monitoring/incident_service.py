"""故障事件（monitoring_incidents）处理流的状态机与关联查询。

引擎负责事件投影与告警状态同步；本模块补充 SxDevOps 侧的显式状态机、
工单关联与汇总统计，避免页面直接调用引擎时绕过非法流转。
"""
from __future__ import annotations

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
