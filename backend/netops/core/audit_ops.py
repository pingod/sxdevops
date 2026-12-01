"""网络运维审计事件的参数校验、统计与导出。

引擎 ``audit_service`` 负责 ``audit_events`` 的查询与 JSON 字段解析；
本模块只做浏览器侧的参数收敛、统计聚合和 CSV 生成，不写入审计表。
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

TIME_RANGES = ('all', '24h', '7d', '30d')
MAX_FILTER_LENGTH = 64
MAX_SEARCH_LENGTH = 200
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200
EXPORT_PAGE_SIZE = 500
MAX_EXPORT_ROWS = 2000

FAILED_STATUSES = ('failed', 'denied', 'blocked', 'error')
HIGH_RISK_SEVERITIES = ('critical', 'high')

EXPORT_HEADERS = (
    '时间', '事件类型', '摘要', '分类', '级别', '状态',
    '操作人', '角色', '来源 IP', '目标类型', '目标', '请求 ID',
)


def _text(params, key, label, limit):
    value = str(params.get(key) or '').strip()
    if len(value) > limit:
        raise ValueError(f'{label}不能超过 {limit} 个字符')
    return value


def _int_param(params, key, label, default, minimum, maximum):
    raw = params.get(key)
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label}必须是整数') from exc
    if value < minimum or value > maximum:
        raise ValueError(f'{label}必须在 {minimum}–{maximum} 之间')
    return value


def normalize_filters(params):
    """把查询参数收敛成引擎 ``list_audit_events`` 的关键字参数。"""
    params = params or {}
    time_range = _text(params, 'time_range', '时间范围', MAX_FILTER_LENGTH) or 'all'
    if time_range not in TIME_RANGES:
        raise ValueError('时间范围仅支持 all、24h、7d、30d')
    return {
        'category': _text(params, 'category', '分类', MAX_FILTER_LENGTH) or 'all',
        'severity': _text(params, 'severity', '级别', MAX_FILTER_LENGTH) or 'all',
        'status': _text(params, 'status', '状态', MAX_FILTER_LENGTH) or 'all',
        'time_range': time_range,
        'search': _text(params, 'search', '搜索关键词', MAX_SEARCH_LENGTH),
        'page': _int_param(params, 'page', '页码', 1, 1, 10_000_000),
        'page_size': _int_param(
            params, 'page_size', '每页条数', DEFAULT_PAGE_SIZE, 1, MAX_PAGE_SIZE,
        ),
    }


def _utc_now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _count(row, key):
    return int((dict(row or {})).get(key) or 0)


def summarize(conn):
    """审计总量、近 24 小时、高风险与失败/拒绝计数。"""
    cutoff = (
        datetime.now(timezone.utc) - timedelta(hours=24)
    ).replace(microsecond=0).isoformat().replace('+00:00', 'Z')
    failed = ', '.join(f"'{value}'" for value in FAILED_STATUSES)
    high_risk = ', '.join(f"'{value}'" for value in HIGH_RISK_SEVERITIES)
    row = conn.execute(
        f'''
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS last_24h,
            SUM(CASE WHEN severity IN ({high_risk}) THEN 1 ELSE 0 END) AS high_risk,
            SUM(CASE WHEN status IN ({failed}) THEN 1 ELSE 0 END) AS failed
        FROM audit_events
        ''',
        (cutoff,),
    ).fetchone()
    return {
        'total': _count(row, 'total'),
        'last_24h': _count(row, 'last_24h'),
        'high_risk': _count(row, 'high_risk'),
        'failed': _count(row, 'failed'),
        'generated_at': _utc_now_iso(),
    }


def _group_counts(conn, column):
    rows = conn.execute(
        f'''
        SELECT {column} AS value, COUNT(*) AS count
        FROM audit_events
        WHERE {column} IS NOT NULL AND {column} <> ''
        GROUP BY {column}
        ORDER BY count DESC, value ASC
        '''
    ).fetchall()
    return [
        {
            'value': str((dict(row) or {}).get('value') or ''),
            'count': _count(row, 'count'),
        }
        for row in (rows or [])
        if str((dict(row) or {}).get('value') or '').strip()
    ]


def list_options(conn):
    """筛选下拉的分类/级别/状态及计数，按出现次数倒序。"""
    return {
        'categories': _group_counts(conn, 'category'),
        'severities': _group_counts(conn, 'severity'),
        'statuses': _group_counts(conn, 'status'),
    }


def export_csv(items):
    """把审计事件渲染为 CSV 文本（不含 BOM，由调用方按需添加）。"""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(EXPORT_HEADERS)
    for item in items or []:
        data = item or {}
        writer.writerow([
            data.get('created_at') or '',
            data.get('event_type') or '',
            data.get('summary') or '',
            data.get('category') or '',
            data.get('severity') or '',
            data.get('status') or '',
            data.get('actor_username') or 'system',
            data.get('actor_role') or '',
            data.get('source_ip') or '',
            data.get('target_type') or '',
            data.get('target_name') or '',
            data.get('request_id') or '',
        ])
    return output.getvalue()