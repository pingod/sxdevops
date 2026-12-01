"""采集分配健康视图。

设备健康回答「设备是否可用」，采集健康回答「已配置的采集分配最近是否成功
采样、报了什么错误」。分类逻辑复用引擎 ``monitoring_health_service``，
这里只做查询、筛选与分页，不修改分配，也不发起在线探测。
"""
from __future__ import annotations

from datetime import datetime, timezone

STATUSES = ('OK', 'STALE', 'FAILED', 'DISABLED', 'UNKNOWN')
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200
MAX_COLLECTOR_ID = 128

ASSIGNMENT_SQL = """
SELECT a.id, a.asset_id, a.collector_id, a.module_variant_id,
       a.interval_seconds, a.enabled, a.last_compiled_at,
       d.hostname, d.ip_address, d.status AS device_health,
       c.name AS collector_name, c.code AS collector_code,
       COALESCE(cs.status, 'unknown') AS collection_status,
       cs.last_success_at, cs.last_attempt_at, cs.duration_ms,
       COALESCE(cs.consecutive_failures, 0) AS consecutive_failures,
       COALESCE(cs.error_code, '') AS error_code
  FROM monitoring_collection_assignments a
  JOIN devices d ON d.id = a.asset_id
  LEFT JOIN monitoring_collectors c ON c.id = a.collector_id
  LEFT JOIN LATERAL (
      SELECT status, last_attempt_at, last_success_at, duration_ms,
             consecutive_failures, error_code
        FROM device_collection_status
       WHERE device_id = a.asset_id AND collector LIKE 'snmp_%'
       ORDER BY updated_at DESC
       LIMIT 1
  ) cs ON TRUE
"""


def _service():
    from netops.engine.services import monitoring_health_service

    return monitoring_health_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _page(params):
    params = _params(params)
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    try:
        page_size = int(params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def _status(params):
    value = str(_params(params).get('status') or '').strip().upper()
    if value and value not in STATUSES:
        raise ValueError('status 仅支持：' + '、'.join(STATUSES) + '。')
    return value


def _collector_id(params):
    value = str(_params(params).get('collector_id') or '').strip()
    if len(value) > MAX_COLLECTOR_ID:
        raise ValueError(f'collector_id 不能超过 {MAX_COLLECTOR_ID} 个字符。')
    return value


def _classify(row):
    item = dict(row)
    collector_name = str(item.pop('collector_name', '') or '')
    collector_code = str(item.pop('collector_code', '') or '')
    if not item.get('error_code') and str(item.get('collection_status') or '').lower() == 'failed':
        item['error_code'] = 'COLLECTION_FAILED'
    record = _service().classify_collection_health(item)
    record['collector_name'] = collector_name
    record['collector_code'] = collector_code
    record['hostname'] = str(item.get('hostname') or '')
    record['ip_address'] = str(item.get('ip_address') or '')
    record['last_compiled_at'] = item.get('last_compiled_at')
    return record


def build_payload(rows, *, status='', page=1, page_size=DEFAULT_PAGE_SIZE):
    records = [_classify(row) for row in rows]
    collectors = sorted(
        {
            (str(item.get('collector_id') or ''), str(item.get('collector_name') or ''))
            for item in records
            if item.get('collector_id')
        },
        key=lambda item: (item[1], item[0]),
    )
    if status:
        records = [item for item in records if item.get('status') == status]
    total = len(records)
    start = (page - 1) * page_size
    return {
        'items': records[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'summary': _service().summarize_collection_health(records),
        'collectors': [
            {'id': collector_id, 'name': name}
            for collector_id, name in collectors
        ],
        'generated_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }


def collection_health(conn, params=None):
    collector_id = _collector_id(params)
    status = _status(params)
    page, page_size = _page(params)
    sql = ASSIGNMENT_SQL
    sql_params = ()
    if collector_id:
        sql += ' WHERE a.collector_id = ?'
        sql_params = (collector_id,)
    sql += ' ORDER BY c.name, a.asset_id, a.module_variant_id'
    rows = conn.execute(sql, sql_params).fetchall()
    return build_payload(
        rows, status=status, page=page, page_size=page_size,
    )