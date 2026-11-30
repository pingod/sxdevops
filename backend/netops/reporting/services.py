"""Wave 8 运行报表：SLA 可用率、MTTR/MTTA、事件趋势与资源热点。

上游把报表计算写在 FastAPI 路由里；这里按同样的 SQL 语义落在服务层，
由 DRF 视图调用。全部只读，不写审计表。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from netops.core.db import engine_connection

RANGE_DAYS = {'7d': 7, '30d': 30}
TREND_DAYS = 14
SPARK_DAYS = 7


def _parse_iso(value):
    try:
        return datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None


def _round(value, digits=1):
    return round(float(value or 0), digits)


def _avg_minutes(rows, start_key, end_key):
    minutes = []
    for row in rows:
        start = _parse_iso(row[start_key])
        end = _parse_iso(row[end_key])
        if not start or not end:
            continue
        minutes.append(max(0.0, (end - start).total_seconds() / 60.0))
    return _round(sum(minutes) / len(minutes)) if minutes else 0.0


def _sla_availability(conn, since_iso):
    stats = conn.execute(
        "SELECT COUNT(*) AS total_samples, "
        "SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) AS online_samples "
        'FROM device_health_samples WHERE ts >= ?',
        (since_iso,),
    ).fetchone()
    total = int(stats['total_samples'] or 0) if stats else 0
    if total:
        return (int(stats['online_samples'] or 0) / total) * 100.0
    devices = conn.execute(
        "SELECT COUNT(*) AS total_devices, "
        "SUM(CASE WHEN status = 'online' THEN 1 ELSE 0 END) AS online_devices "
        'FROM devices'
    ).fetchone()
    device_total = int(devices['total_devices'] or 0) if devices else 0
    if device_total:
        return (int(devices['online_devices'] or 0) / device_total) * 100.0
    return 100.0


def _incident_trend(conn, now_utc):
    since_14d = (now_utc - timedelta(days=TREND_DAYS)).replace(microsecond=0).isoformat()
    incident_rows = conn.execute(
        "SELECT SUBSTR(created_at, 1, 10) AS date_str, COUNT(*) AS cnt "
        'FROM alert_events WHERE created_at >= ? '
        "AND (LOWER(severity) = 'critical' OR LOWER(severity) = 'major') "
        'GROUP BY date_str',
        (since_14d,),
    ).fetchall()
    incident_map = {str(row['date_str']): int(row['cnt'] or 0) for row in incident_rows}
    mttr_rows = conn.execute(
        'SELECT SUBSTR(resolved_at, 1, 10) AS date_str, created_at, resolved_at '
        'FROM alert_events WHERE resolved_at >= ? AND resolved_at IS NOT NULL',
        (since_14d,),
    ).fetchall()
    mttr_map = {}
    for row in mttr_rows:
        start = _parse_iso(row['created_at'])
        end = _parse_iso(row['resolved_at'])
        if not start or not end:
            continue
        mttr_map.setdefault(str(row['date_str']), []).append(
            max(0.0, (end - start).total_seconds() / 60.0)
        )
    days = [
        (now_utc - timedelta(days=offset)).strftime('%Y-%m-%d')
        for offset in range(TREND_DAYS - 1, -1, -1)
    ]
    trend = []
    for day in days:
        values = mttr_map.get(day, [])
        trend.append({
            'date': day,
            'incidents': incident_map.get(day, 0),
            'mttr': _round(sum(values) / len(values)) if values else 0.0,
        })
    return trend


def _top_alerting(conn, now_utc):
    since_7d = (now_utc - timedelta(days=SPARK_DAYS)).replace(microsecond=0).isoformat()
    top_rows = conn.execute(
        'SELECT a.device_id, d.hostname, d.ip_address, d.sys_contact, COUNT(*) AS alert_count '
        'FROM alert_events a JOIN devices d ON a.device_id = d.id '
        'WHERE a.created_at >= ? '
        'GROUP BY a.device_id, d.hostname, d.ip_address, d.sys_contact '
        'ORDER BY alert_count DESC LIMIT 5',
        (since_7d,),
    ).fetchall()
    spark_rows = conn.execute(
        'SELECT device_id, SUBSTR(created_at, 1, 10) AS date_str, COUNT(*) AS cnt '
        'FROM alert_events WHERE created_at >= ? AND device_id IS NOT NULL '
        'GROUP BY device_id, date_str',
        (since_7d,),
    ).fetchall()
    spark_map = {}
    for row in spark_rows:
        spark_map.setdefault(str(row['device_id']), {})[str(row['date_str'])] = int(row['cnt'] or 0)
    assignee_rows = conn.execute(
        'SELECT DISTINCT ON (device_id) device_id, assignee FROM alert_events '
        "WHERE device_id IS NOT NULL AND assignee IS NOT NULL AND assignee != '' "
        'ORDER BY device_id, created_at DESC'
    ).fetchall()
    assignee_map = {
        str(row['device_id']): str(row['assignee'])
        for row in assignee_rows
        if row['assignee']
    }
    spark_days = [
        (now_utc - timedelta(days=offset)).strftime('%Y-%m-%d')
        for offset in range(SPARK_DAYS - 1, -1, -1)
    ]
    items = []
    for row in top_rows:
        device_id = str(row['device_id'] or '')
        device_spark = spark_map.get(device_id, {})
        items.append({
            'name': str(row['hostname'] or device_id),
            'ip': str(row['ip_address'] or ''),
            'alerts': int(row['alert_count'] or 0),
            'owner': str(row['sys_contact'] or assignee_map.get(device_id) or 'NetOps Admin'),
            'spark': [device_spark.get(day, 0) for day in spark_days],
        })
    return items


def _top_consumers(conn, since_24h):
    consumers = []
    device_rows = conn.execute(
        'SELECT hostname, ip_address, cpu_usage, memory_usage FROM devices '
        "WHERE status = 'online'"
    ).fetchall()
    for row in device_rows:
        if row['cpu_usage'] is not None:
            consumers.append({
                'name': str(row['hostname'] or ''),
                'ip': str(row['ip_address'] or ''),
                'metric': 'CPU',
                'value': float(row['cpu_usage']),
                'unit': '%',
            })
        if row['memory_usage'] is not None:
            consumers.append({
                'name': str(row['hostname'] or ''),
                'ip': str(row['ip_address'] or ''),
                'metric': 'MEM',
                'value': float(row['memory_usage']),
                'unit': '%',
            })
    bw_rows = conn.execute(
        'SELECT d.hostname, d.ip_address, '
        'MAX(CASE WHEN COALESCE(t.avg_bw_in_pct, 0) > COALESCE(t.avg_bw_out_pct, 0) '
        'THEN COALESCE(t.avg_bw_in_pct, 0) ELSE COALESCE(t.avg_bw_out_pct, 0) END) AS max_util '
        'FROM interface_telemetry_1m t JOIN devices d ON t.device_id = d.id '
        'WHERE t.ts_minute >= ? GROUP BY d.hostname, d.ip_address',
        (since_24h,),
    ).fetchall()
    for row in bw_rows:
        if row['max_util'] is not None:
            consumers.append({
                'name': str(row['hostname'] or ''),
                'ip': str(row['ip_address'] or ''),
                'metric': 'BW',
                'value': _round(row['max_util'], 2),
                'unit': '%',
            })
    consumers.sort(key=lambda item: item['value'], reverse=True)
    return consumers[:5]


def get_reports_dashboard(time_range='7d'):
    normalized = str(time_range or '7d').strip().lower()
    if normalized not in RANGE_DAYS:
        raise ValueError('时间范围仅支持 7d 或 30d')
    now_utc = datetime.now(timezone.utc)
    since = (now_utc - timedelta(days=RANGE_DAYS[normalized])).replace(microsecond=0).isoformat()
    since_24h = (now_utc - timedelta(hours=24)).replace(microsecond=0).isoformat()
    with engine_connection() as conn:
        sla = _sla_availability(conn, since)
        mttr_rows = conn.execute(
            'SELECT created_at, resolved_at FROM alert_events '
            'WHERE resolved_at >= ? AND resolved_at IS NOT NULL',
            (since,),
        ).fetchall()
        mtta_rows = conn.execute(
            'SELECT created_at, ack_at FROM alert_events '
            'WHERE ack_at >= ? AND ack_at IS NOT NULL',
            (since,),
        ).fetchall()
        trend = _incident_trend(conn, now_utc)
        top_alerting = _top_alerting(conn, now_utc)
        top_consumers = _top_consumers(conn, since_24h)
    return {
        'range': normalized,
        'sla_availability': _round(sla, 3),
        'avg_mttr_minutes': _avg_minutes(mttr_rows, 'created_at', 'resolved_at'),
        'avg_mtta_minutes': _avg_minutes(mtta_rows, 'created_at', 'ack_at'),
        'incident_trend': trend,
        'top_alerting': top_alerting,
        'top_consumers': top_consumers,
    }