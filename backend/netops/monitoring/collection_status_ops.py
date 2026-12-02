"""设备采集状态与熔断浏览（适配层）。

引擎 ``collection_status_service`` 按「设备 × 采集器」记录最近一次采集结果、
连续失败次数、错误码与熔断状态，并在读取时把超过新鲜度阈值的历史成功记录
折算为 ``stale``。本适配层只读：

- 按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛到授权设备；
- 采集器、状态、熔断、设备、站点与关键词筛选，服务端分页；
- 只返回白名单字段，丢弃引擎 ``metadata`` 与租户标识，错误消息截断。

本层不修改采集状态，也不发起在线探测。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

STATUSES = (
    'success', 'stale', 'failed', 'no_neighbors', 'not_configured',
    'unsupported', 'skipped', 'unknown',
)
CIRCUITS = ('closed', 'backoff', 'open')
FAILING_STATUSES = ('failed', 'stale')

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_COLLECTOR = 64
MAX_ID = 128
MAX_TEXT = 200
MAX_KEYWORD = 200
MAX_ERROR_MESSAGE = 200


def _service():
    from netops.engine.services import collection_status_service

    return collection_status_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _float(value: Any) -> float | None:
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def page_params(params) -> tuple[int, int]:
    params = _params(params)
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    try:
        page_size = int(
            params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE
        )
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def _choice(params, key, choices, label):
    value = _text(_params(params).get(key), 40).lower()
    if value and value not in choices:
        raise ValueError(f'{label} 仅支持：' + '、'.join(choices) + '。')
    return value


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _fetch(user, conn, *, device_id='', site_id='', collector=''):
    scope = _scope(conn, user)
    rows = _service().list_collection_status(
        device_id=device_id or None,
        site_id=site_id or None,
        collector=collector or None,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    return list(rows or []), _scope_limited(scope)


def _record(item) -> dict[str, Any]:
    return {
        'device_id': _text(item.get('device_id'), MAX_ID),
        'hostname': _text(item.get('hostname')),
        'ip_address': _text(item.get('ip_address'), MAX_ID),
        'site_id': _text(item.get('site_id'), MAX_ID),
        'site_name': _text(item.get('site_name')),
        'collector': _text(item.get('collector'), MAX_COLLECTOR),
        'status': _text(item.get('status'), 40).lower() or 'unknown',
        'effective_status': _text(item.get('effective_status'), 40).lower() or 'unknown',
        'transport': _text(item.get('transport'), 40),
        'source': _text(item.get('source'), 40),
        'circuit_state': _text(item.get('circuit_state'), 20).lower() or 'closed',
        'failure_class': _text(item.get('failure_class'), 40),
        'last_attempt_at': _text(item.get('last_attempt_at'), 64),
        'last_success_at': _text(item.get('last_success_at'), 64),
        'last_failure_at': _text(item.get('last_failure_at'), 64),
        'next_retry_at': _text(item.get('next_retry_at'), 64),
        'updated_at': _text(item.get('updated_at'), 64),
        'duration_ms': _float(item.get('duration_ms')),
        'consecutive_failures': _int(item.get('consecutive_failures')),
        'coverage_total': _int(item.get('coverage_total')),
        'coverage_supported': _int(item.get('coverage_supported')),
        'error_code': _text(item.get('error_code'), 64),
        'error_message': _text(item.get('error_message'), MAX_ERROR_MESSAGE),
        'age_seconds': (
            None if item.get('age_seconds') is None
            else _int(item.get('age_seconds'))
        ),
        'stale_after_seconds': (
            None if item.get('stale_after_seconds') is None
            else _int(item.get('stale_after_seconds'))
        ),
    }


def summarize(records) -> dict[str, Any]:
    by_status: dict[str, int] = {}
    by_collector: dict[str, dict[str, int]] = {}
    by_circuit: dict[str, int] = {}
    devices: set[str] = set()
    failing: set[str] = set()
    for item in records:
        status = item.get('effective_status') or 'unknown'
        collector = item.get('collector') or 'unknown'
        circuit = item.get('circuit_state') or 'closed'
        by_status[status] = by_status.get(status, 0) + 1
        collector_counts = by_collector.setdefault(collector, {})
        collector_counts[status] = collector_counts.get(status, 0) + 1
        by_circuit[circuit] = by_circuit.get(circuit, 0) + 1
        device_id = item.get('device_id') or ''
        if device_id:
            devices.add(device_id)
            if status in FAILING_STATUSES:
                failing.add(device_id)
    return {
        'total': len(records),
        'by_status': by_status,
        'by_collector': by_collector,
        'by_circuit': by_circuit,
        'device_count': len(devices),
        'failing_device_count': len(failing),
    }


def list_status(conn, user, params=None) -> dict[str, Any]:
    """分页返回授权设备的采集状态与熔断信息。"""
    params = _params(params)
    page, page_size = page_params(params)
    status = _choice(params, 'status', STATUSES, 'status')
    circuit = _choice(params, 'circuit', CIRCUITS, 'circuit')
    collector = _text(params.get('collector'), MAX_COLLECTOR)
    device_id = _text(params.get('device_id'), MAX_ID)
    site_id = _text(params.get('site_id'), MAX_ID)
    keyword = _text(
        params.get('q') or params.get('keyword'), MAX_KEYWORD,
    ).lower()

    rows, limited = _fetch(
        user, conn, device_id=device_id, site_id=site_id, collector=collector,
    )
    records = [_record(row) for row in rows]
    if status:
        records = [
            item for item in records if item['effective_status'] == status
        ]
    if circuit:
        records = [item for item in records if item['circuit_state'] == circuit]
    if keyword:
        records = [
            item for item in records
            if keyword in item['hostname'].lower()
            or keyword in item['ip_address'].lower()
            or keyword in item['device_id'].lower()
            or keyword in item['site_name'].lower()
        ]

    summary = summarize(records)
    collectors = sorted({
        item['collector'] for item in records if item['collector']
    })
    total = len(records)
    start = (page - 1) * page_size
    return {
        'items': records[start:start + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'summary': summary,
        'collectors': [{'id': name, 'name': name} for name in collectors],
        'scope_limited': limited,
        'generated_at': datetime.now(timezone.utc).replace(
            microsecond=0,
        ).isoformat(),
    }


def status_summary(conn, user) -> dict[str, Any]:
    """返回授权范围内的采集状态汇总与有界扫描/队列计数。"""
    scope = _scope(conn, user)
    data = _service().collection_status_summary(
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    ) or {}
    by_collector = {}
    for collector, counts in dict(data.get('by_collector') or {}).items():
        by_collector[_text(collector, MAX_COLLECTOR)] = {
            _text(status, 40): _int(count)
            for status, count in dict(counts or {}).items()
        }
    return {
        'total': _int(data.get('total')),
        'by_status': {
            _text(status, 40): _int(count)
            for status, count in dict(data.get('by_status') or {}).items()
        },
        'by_collector': by_collector,
        'sweeps': dict(data.get('sweeps') or {}),
        'queues': dict(data.get('queues') or {}),
        'scope_limited': _scope_limited(scope),
        'generated_at': datetime.now(timezone.utc).replace(
            microsecond=0,
        ).isoformat(),
    }
