"""巡检趋势：按天取当天最后一次巡检的汇总，形成健康设备趋势。

同一天可能有手动与计划多次巡检，趋势图取当天最后一次完成的批次，避免
同一天重复累计设备数。纯聚合函数与查询分离，便于单测。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from netops.core.db import engine_connection

DEFAULT_TREND_DAYS = 30
MAX_TREND_DAYS = 365
MAX_TREND_RUNS = 2000


def normalize_days(value, default=DEFAULT_TREND_DAYS):
    try:
        days = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(days, MAX_TREND_DAYS))


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _float(value):
    try:
        return round(float(value), 1)
    except (TypeError, ValueError):
        return 0.0


def build_trend(runs, *, days=DEFAULT_TREND_DAYS, now=None):
    """把巡检批次按天聚合；同一天保留 ``started_at`` 最晚的一条。"""
    days = normalize_days(days)
    now = now or datetime.now(timezone.utc)
    cutoff = (now.date() - timedelta(days=days - 1)).isoformat()

    by_date = {}
    for row in runs or []:
        item = dict(row or {})
        started_at = str(item.get('started_at') or '')
        date = started_at[:10]
        if not date or date < cutoff:
            continue
        current = by_date.get(date)
        if current is None or started_at >= str(current.get('started_at') or ''):
            by_date[date] = item

    items = []
    for date in sorted(by_date):
        row = by_date[date]
        items.append({
            'date': date,
            'run_id': str(row.get('id') or ''),
            'started_at': str(row.get('started_at') or ''),
            'completed_at': str(row.get('completed_at') or ''),
            'status': str(row.get('status') or ''),
            'trigger_type': str(row.get('trigger_type') or ''),
            'total_devices': _int(row.get('total_devices')),
            'healthy_count': _int(row.get('healthy_count')),
            'warning_count': _int(row.get('warning_count')),
            'critical_count': _int(row.get('critical_count')),
            'unreachable_count': _int(row.get('unreachable_count')),
            'avg_health_score': _float(row.get('avg_health_score')),
        })

    latest = items[-1] if items else None
    scored = [item['avg_health_score'] for item in items if item['avg_health_score']]
    return {
        'days': days,
        'items': items,
        'totals': {
            'runs': len(items),
            'devices': latest['total_devices'] if latest else 0,
            'avg_health_score': round(sum(scored) / len(scored), 1) if scored else 0.0,
        },
        'latest': latest,
    }


def inspection_trends(*, days=DEFAULT_TREND_DAYS, now=None):
    """读取时间窗口内的巡检批次并返回趋势数据。"""
    days = normalize_days(days)
    now = now or datetime.now(timezone.utc)
    cutoff = (now.date() - timedelta(days=days - 1)).isoformat()
    with engine_connection() as conn:
        rows = conn.execute(
            """SELECT id, trigger_type, status, started_at, completed_at,
                      total_devices, healthy_count, warning_count,
                      critical_count, unreachable_count, avg_health_score
               FROM inspection_runs
               WHERE started_at >= ?
               ORDER BY started_at ASC
               LIMIT ?""",
            (f'{cutoff}T00:00:00', MAX_TREND_RUNS),
        ).fetchall()
    return build_trend([dict(row) for row in rows], days=days, now=now)