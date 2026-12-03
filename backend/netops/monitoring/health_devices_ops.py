"""监控指标下钻设备集（适配层）。

对齐上游 ``GET /monitoring/health-devices``：

- 先按调用者资源范围（``allowed_resource_scope(asset/view)``）取设备，再复用
  引擎 ``load_devices_for_health`` 与 ``annotate_devices_with_health`` 的健康
  模型，不重新实现评分；
- 支持健康状态、可用性、采集状态、站点、角色、告警严重级别与问题类型筛选；
- 按健康等级（严重 / 警告 / 未知 / 健康）再按主机名排序，``limit`` 1–500
  （默认 100）与 ``offset`` 分页；
- 行按白名单投影，丢弃租户标识、采集失败原文、健康发现与引擎内部字段。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

MIN_LIMIT = 1
MAX_LIMIT = 500
DEFAULT_LIMIT = 100
MAX_ID = 128
MAX_TEXT = 200
MAX_SUMMARY = 500
MAX_REASON = 200
MAX_REASONS = 20

ALL = 'all'
SEVERITY_FILTERS = (ALL, 'critical', 'major', 'warning')
FILTER_KEYS = (
    'health_status',
    'availability_status',
    'collection_status',
    'site',
    'role',
    'severity',
    'problem_type',
)
ITEM_FIELDS = (
    'id',
    'hostname',
    'ip_address',
    'platform',
    'role',
    'site',
    'status',
    'availability_status',
    'collection_status',
    'collection_last_success_at',
    'data_confidence',
    'health_status',
    'health_score',
    'health_score_available',
    'health_summary',
    'health_reasons',
    'open_alert_count',
    'critical_open_alerts',
    'major_open_alerts',
    'warning_open_alerts',
)
HEALTH_RANK = {'critical': 0, 'warning': 1, 'unknown': 2, 'healthy': 3}
UNKNOWN_RANK = 9


def _service():
    from netops.engine.services import device_health_service

    return device_health_service


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _bool_or_none(value: Any):
    if value is None or value == '':
        return None
    return bool(value)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _filter_value(params, key: str) -> str:
    raw = params.get(key) if hasattr(params, 'get') else None
    value = _text(raw, MAX_TEXT).lower()
    return value or ALL


def _pagination(params) -> tuple[int, int]:
    limit = _bounded_int(
        params, 'limit', DEFAULT_LIMIT, MIN_LIMIT, MAX_LIMIT,
        'limit 必须是 1 到 500 之间的整数。',
    )
    offset = _bounded_int(
        params, 'offset', 0, 0, None,
        'offset 必须是大于等于 0 的整数。',
    )
    return limit, offset


def _bounded_int(params, key, default, minimum, maximum, message) -> int:
    raw = params.get(key) if hasattr(params, 'get') else None
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(message)
    return value


def filters(params) -> dict[str, str]:
    """读取并规范化筛选参数；``severity`` 非法值抛 ``ValueError``。"""
    params = params if hasattr(params, 'get') else {}
    resolved = {key: _filter_value(params, key) for key in FILTER_KEYS}
    if resolved['severity'] not in SEVERITY_FILTERS:
        raise ValueError('severity 仅支持 all、critical、major 或 warning。')
    return resolved


def _reasons(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [
        _text(item, MAX_REASON) for item in value[:MAX_REASONS]
        if _text(item, MAX_REASON)
    ]


def _matches_problem(device: dict, problem: str) -> bool:
    if problem == ALL:
        return True
    reasons = ' '.join(
        str(item) for item in (device.get('health_reasons') or [])
    ).lower()
    failures = ' '.join(
        f"{item.get('collector', '')} {item.get('status', '')} {item.get('message', '')}"
        for item in (device.get('collection_failures') or [])
        if isinstance(item, dict)
    ).lower()
    haystack = f"{reasons} {failures} {device.get('health_summary') or ''}".lower()
    return problem in haystack


def _matches(device: dict, resolved: dict[str, str]) -> bool:
    health = _text(device.get('health_status'), 40).lower() or 'unknown'
    availability = _text(device.get('availability_status'), 40).lower() or 'unknown'
    collection = _text(device.get('collection_status'), 40).lower() or 'unknown'
    site = _text(device.get('site')).lower()
    role = _text(device.get('role')).lower()
    severity = resolved['severity']
    if resolved['health_status'] != ALL and health != resolved['health_status']:
        return False
    if resolved['availability_status'] != ALL and availability != resolved['availability_status']:
        return False
    if resolved['collection_status'] != ALL and collection != resolved['collection_status']:
        return False
    if resolved['site'] != ALL and site != resolved['site']:
        return False
    if resolved['role'] != ALL and role != resolved['role']:
        return False
    if severity != ALL:
        if severity == 'critical' and _int(device.get('critical_open_alerts')) <= 0:
            return False
        if severity == 'major' and _int(device.get('major_open_alerts')) <= 0:
            return False
        if severity == 'warning' and _int(device.get('warning_open_alerts')) <= 0:
            return False
    return _matches_problem(device, resolved['problem_type'])


def _rank(device: dict) -> tuple[int, str]:
    health = _text(device.get('health_status'), 40).lower() or 'unknown'
    return (
        HEALTH_RANK.get(health, UNKNOWN_RANK),
        _text(device.get('hostname')),
    )


def _item(device: dict) -> dict[str, Any]:
    device = _row(device)
    payload = {key: device.get(key) for key in ITEM_FIELDS}
    payload['id'] = _text(payload.get('id'), MAX_ID)
    payload['hostname'] = _text(payload.get('hostname'))
    payload['ip_address'] = _text(payload.get('ip_address'), MAX_ID)
    payload['platform'] = _text(payload.get('platform'), 64)
    payload['role'] = _text(payload.get('role'), 64)
    payload['site'] = _text(payload.get('site'), 64)
    payload['status'] = _text(payload.get('status'), 64)
    payload['availability_status'] = _text(
        payload.get('availability_status'), 40,
    ) or 'unknown'
    payload['collection_status'] = _text(
        payload.get('collection_status'), 40,
    ) or 'unknown'
    payload['collection_last_success_at'] = (
        _text(payload.get('collection_last_success_at'), 64) or None
    )
    payload['health_status'] = _text(payload.get('health_status'), 40) or 'unknown'
    payload['health_summary'] = _text(payload.get('health_summary'), MAX_SUMMARY)
    payload['data_confidence'] = _int(payload.get('data_confidence'))
    payload['health_score_available'] = _bool_or_none(
        payload.get('health_score_available'),
    )
    payload['health_score'] = (
        _int(payload.get('health_score'))
        if payload.get('health_score') is not None else None
    )
    for key in (
        'open_alert_count', 'critical_open_alerts', 'major_open_alerts',
        'warning_open_alerts',
    ):
        payload[key] = _int(payload.get(key))
    payload['health_reasons'] = _reasons(device.get('health_reasons'))
    return payload


def health_devices(conn, user, params=None) -> dict[str, Any]:
    """按健康维度筛选的分页设备列表；参数非法抛 ``ValueError``。"""
    params = params if hasattr(params, 'get') else {}
    resolved = filters(params)
    limit, offset = _pagination(params)
    scope = _scope(conn, user)
    devices = _service().load_devices_for_health(
        conn,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    evaluated = _service().annotate_devices_with_health(
        conn, list(devices or []),
    )
    matched = [item for item in evaluated if _matches(item, resolved)]
    matched.sort(key=_rank)
    return {
        'items': [_item(item) for item in matched[offset:offset + limit]],
        'total': len(matched),
        'limit': limit,
        'offset': offset,
        'filters': resolved,
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }
