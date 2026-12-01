"""容量快照：保存容量总览与风险评分，提供历史列表与趋势。"""
from __future__ import annotations

import json
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import capacity_service

SNAPSHOT_SOURCES = {'manual', 'scheduled'}
TREND_METRICS = (
    'total_devices', 'avg_cpu', 'avg_memory', 'high_cpu_count',
    'high_memory_count', 'hot_interface_count', 'risk_device_count',
    'critical_risk_count', 'warning_risk_count',
)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build_summary(overview_payload, forecast_payload=None):
    overview_payload = overview_payload or {}
    forecast_payload = forecast_payload or {}
    items = forecast_payload.get('items') or []
    risk_counts = Counter(str(item.get('risk_level') or 'unknown') for item in items)
    return {
        'total_devices': int(overview_payload.get('total_devices') or 0),
        'avg_cpu': overview_payload.get('avg_cpu') or 0,
        'avg_memory': overview_payload.get('avg_memory') or 0,
        'high_cpu_count': int(overview_payload.get('high_cpu_count') or 0),
        'high_memory_count': int(overview_payload.get('high_memory_count') or 0),
        'hot_interface_count': len(overview_payload.get('hot_interfaces') or []),
        'risk_device_count': len(items),
        'critical_risk_count': risk_counts.get('critical', 0),
        'warning_risk_count': risk_counts.get('warning', 0) + risk_counts.get('high', 0),
        'risk_counts': dict(risk_counts),
        'telemetry_available': forecast_payload.get('telemetry_available', True),
        'top_risk_devices': [
            {
                'device_id': item.get('device_id'),
                'hostname': item.get('hostname'),
                'risk_level': item.get('risk_level'),
                'capacity_score': item.get('capacity_score'),
                'reasons': item.get('reasons') or [],
            }
            for item in items[:5]
        ],
    }


def _insert(conn, *, actor, source, overview_payload, forecast_payload):
    now = _now()
    snapshot_id = f'capacity-snapshot-{uuid.uuid4().hex}'
    summary = build_summary(overview_payload, forecast_payload)
    payload = {
        'overview': overview_payload,
        'forecast': forecast_payload,
    }
    conn.execute(
        '''
        INSERT INTO capacity_plan_snapshots (
            id, snapshot_date, captured_at, source, created_by,
            summary_json, payload_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            snapshot_id, now[:10], now, source, str(actor or '')[:128],
            json.dumps(summary, ensure_ascii=False),
            json.dumps(payload, ensure_ascii=False),
        ),
    )
    conn.commit()
    return {
        'id': snapshot_id,
        'snapshot_date': now[:10],
        'captured_at': now,
        'source': source,
        'created_by': str(actor or ''),
        'summary': summary,
    }


def create_snapshot(conn, actor, source='manual', overview_payload=None, forecast_payload=None):
    normalized_source = str(source or 'manual').lower()
    if normalized_source not in SNAPSHOT_SOURCES:
        raise ValueError('快照来源只能是 manual 或 scheduled。')
    overview_payload = overview_payload or capacity_service.overview(conn)
    if forecast_payload is None:
        forecast_payload = capacity_service.forecast(conn)
    return _insert(
        conn,
        actor=actor,
        source=normalized_source,
        overview_payload=overview_payload,
        forecast_payload=forecast_payload,
    )


def ensure_daily_snapshot(conn, actor='system'):
    today = _now()[:10]
    existing = conn.execute(
        "SELECT id FROM capacity_plan_snapshots WHERE snapshot_date = ? AND source = 'scheduled' LIMIT 1",
        (today,),
    ).fetchone()
    if existing:
        return None
    return create_snapshot(conn, actor, source='scheduled')


def snapshot_daily():
    """调度器入口：每天生成一次容量快照。"""
    from netops.core.db import engine_connection

    with engine_connection() as conn:
        return ensure_daily_snapshot(conn, 'scheduler')


def list_snapshots(conn, limit=30, offset=0):
    safe_limit = max(1, min(int(limit or 30), 200))
    safe_offset = max(0, int(offset or 0))
    total_row = conn.execute('SELECT COUNT(*) AS total FROM capacity_plan_snapshots').fetchone()
    rows = conn.execute(
        '''
        SELECT id, snapshot_date, captured_at, source, created_by, summary_json
        FROM capacity_plan_snapshots
        ORDER BY captured_at DESC
        LIMIT ? OFFSET ?
        ''',
        (safe_limit, safe_offset),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        try:
            item['summary'] = json.loads(item.pop('summary_json') or '{}')
        except (TypeError, ValueError):
            item['summary'] = {}
        items.append(item)
    return {
        'items': items,
        'total': int((total_row['total'] if total_row else 0) or 0),
        'limit': safe_limit,
        'offset': safe_offset,
    }


def get_snapshot(conn, snapshot_id):
    row = conn.execute(
        'SELECT * FROM capacity_plan_snapshots WHERE id = ?',
        (snapshot_id,),
    ).fetchone()
    if not row:
        return None
    item = dict(row)
    for key in ('summary', 'payload'):
        source_key = f'{key}_json'
        try:
            item[key] = json.loads(item.pop(source_key) or '{}')
        except (TypeError, ValueError):
            item[key] = {}
    return item


def trend(conn, days=30):
    safe_days = max(1, min(int(days or 30), 365))
    rows = conn.execute(
        '''
        SELECT snapshot_date, captured_at, source, summary_json
        FROM capacity_plan_snapshots
        WHERE snapshot_date >= ?
        ORDER BY snapshot_date ASC, captured_at DESC
        ''',
        (_date_cutoff(safe_days),),
    ).fetchall()
    latest_by_date = {}
    for row in rows:
        day = str(row['snapshot_date'])
        if day in latest_by_date:
            continue
        item = dict(row)
        try:
            summary = json.loads(item.pop('summary_json') or '{}')
        except (TypeError, ValueError):
            summary = {}
        latest_by_date[day] = {
            'snapshot_date': day,
            'captured_at': item.get('captured_at'),
            'source': item.get('source'),
            **{metric: summary.get(metric) for metric in TREND_METRICS},
        }
    items = list(latest_by_date.values())
    return {
        'days': safe_days,
        'items': items,
        'series': {
            metric: [item.get(metric) for item in items]
            for metric in TREND_METRICS
        },
        'dates': [item['snapshot_date'] for item in items],
    }


def _date_cutoff(days):
    return (datetime.now(timezone.utc).date() - timedelta(days=days - 1)).isoformat()
