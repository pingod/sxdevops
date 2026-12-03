"""设备健康总览、历史与单设备趋势（适配层）。

引擎 ``device_health_service`` 负责健康评分与快照聚合，本层只读：

- 按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛设备；
- 复用引擎 ``load_devices_for_health``、``annotate_devices_with_health``、
  ``build_health_overview``、``fetch_device_health_history`` 与
  ``fetch_device_health_trend``，不重新实现评分规则；
- 字段按白名单投影，丢弃租户标识、引擎内部 JSON 原文与调试字段；
- GET 不触发采样，样本为空时返回空序列，由页面显式调用
  ``monitoring/health-samples/`` 记录快照。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

MIN_RANGE_HOURS = 1
MAX_RANGE_HOURS = 24 * 30
DEFAULT_RANGE_HOURS = 24
MAX_ID = 128
MAX_TEXT = 200
MAX_SUMMARY = 500
MAX_REASON = 200
MAX_ALERTS = 10

DEVICE_FIELDS = (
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
    'health_score_available',
    'health_status',
    'health_score',
    'health_summary',
    'open_alert_count',
    'critical_open_alerts',
    'major_open_alerts',
    'warning_open_alerts',
    'fan_status',
    'psu_status',
    'interface_down_count',
    'interface_flap_count',
    'high_util_interface_count',
    'interface_error_count',
    'impact_priority',
    'impact_role_weight',
)
TREND_FIELDS = (
    'ts',
    'status',
    'availability_status',
    'collection_status',
    'data_confidence',
    'health_score_available',
    'health_status',
    'health_score',
    'open_alert_count',
    'critical_open_alerts',
    'major_open_alerts',
    'warning_open_alerts',
    'interface_down_count',
    'interface_flap_count',
    'high_util_interface_count',
    'interface_error_count',
    'health_summary',
)
HISTORY_FIELDS = (
    'ts',
    'average_score',
    'total_devices',
    'healthy',
    'warning',
    'critical',
    'unknown',
    'online_devices',
    'collection_healthy_devices',
    'collection_anomaly_devices',
    'open_alerts',
    'critical_open_alerts',
    'online_rate',
    'collection_success_rate',
)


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


def _bool_or_none(value: Any):
    if value is None or value == '':
        return None
    return bool(value)


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [_text(item, MAX_REASON) for item in value if _text(item, MAX_REASON)]


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def range_hours(params) -> int:
    """读取 range_hours 并收敛到 1–720；非法值抛 ``ValueError``。"""
    raw = params.get('range_hours') if hasattr(params, 'get') else None
    if raw in (None, ''):
        return DEFAULT_RANGE_HOURS
    try:
        hours = int(raw)
    except (TypeError, ValueError):
        raise ValueError('range_hours 必须是 1 到 720 之间的整数。') from None
    if not MIN_RANGE_HOURS <= hours <= MAX_RANGE_HOURS:
        raise ValueError(
            f'range_hours 必须在 {MIN_RANGE_HOURS} 到 {MAX_RANGE_HOURS} 之间。'
        )
    return hours


def _enforce_rack(conn, user, rack_id: str) -> None:
    rack = _row(conn.execute(
        '''SELECT r.*, s.tenant_id AS site_tenant_id
             FROM racks r LEFT JOIN sites s ON s.id = r.site_id
            WHERE r.id = ? OR r.rack_code = ?
            LIMIT 1''',
        (rack_id, rack_id),
    ).fetchone())
    if not rack:
        raise LookupError('机架不存在。')
    from netops.engine.services.rack_scope_service import enforce_loaded_rack

    enforce_loaded_rack(user if isinstance(user, dict) else {}, rack, 'view')


def _device(item) -> dict[str, Any]:
    item = _row(item)
    payload = {key: item.get(key) for key in DEVICE_FIELDS}
    payload['id'] = _text(payload.get('id'), MAX_ID)
    payload['hostname'] = _text(payload.get('hostname'))
    payload['ip_address'] = _text(payload.get('ip_address'), MAX_ID)
    payload['health_summary'] = _text(payload.get('health_summary'), MAX_SUMMARY)
    payload['health_score'] = _int(payload.get('health_score')) if payload.get('health_score') is not None else None
    payload['health_score_available'] = _bool_or_none(payload.get('health_score_available'))
    payload['data_confidence'] = _int(payload.get('data_confidence'))
    for key in (
        'open_alert_count', 'critical_open_alerts', 'major_open_alerts',
        'warning_open_alerts', 'interface_down_count', 'interface_flap_count',
        'high_util_interface_count', 'interface_error_count',
        'impact_priority', 'impact_role_weight',
    ):
        payload[key] = _int(payload.get(key))
    payload['health_reasons'] = _string_list(item.get('health_reasons'))
    payload['collection_failures'] = _string_list(item.get('collection_failures'))
    return payload


def _alert(item) -> dict[str, Any]:
    item = _row(item)
    return {
        'id': _text(item.get('id'), MAX_ID),
        'severity': _text(item.get('severity'), 40),
        'title': _text(item.get('title')),
        'message': _text(item.get('message'), MAX_SUMMARY),
        'interface_name': _text(item.get('interface_name'), MAX_TEXT),
        'created_at': _text(item.get('created_at'), 64),
    }


def overview(conn, user, params=None) -> dict[str, Any]:
    """健康总览：状态分布、平均分、可用性、采集异常与 Top 风险设备。"""
    params = params if hasattr(params, 'get') else {}
    rack_id = _text(params.get('rack_id'), MAX_ID)
    if rack_id:
        _enforce_rack(conn, user, rack_id)
    scope = _scope(conn, user)
    devices = _service().load_devices_for_health(
        conn,
        rack_id=rack_id or None,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    devices = _service().annotate_devices_with_health(conn, list(devices or []))
    data = _service().build_health_overview(devices) or {}
    payload = {
        'schema_version': 'device-health-v1',
        'generated_at': _now(),
        'rack_id': rack_id,
        'scope_limited': _scope_limited(scope),
        'summary': {
            'total_devices': _int(data.get('total_devices')),
            'average_score': _float(data.get('average_score')),
            'healthy': _int(data.get('healthy')),
            'warning': _int(data.get('warning')),
            'critical': _int(data.get('critical')),
            'unknown': _int(data.get('unknown')),
            'health_evaluable_count': _int(data.get('health_evaluable_count')),
            'health_score_available': bool(data.get('health_score_available')),
            'online_devices': _int(data.get('online_devices')),
            'offline_devices': _int(data.get('offline_devices')),
            'unknown_availability_devices': _int(
                data.get('unknown_availability_devices'),
            ),
            'collection_anomaly_devices': _int(
                data.get('collection_anomaly_devices'),
            ),
            'last_collection_at': data.get('last_collection_at') or None,
            'data_confidence_avg': _float(data.get('data_confidence_avg')),
        },
        'availability': {
            key: _int(value)
            for key, value in dict(data.get('availability') or {}).items()
        },
        'collection': {
            key: _int(value)
            for key, value in dict(data.get('collection') or {}).items()
        },
        'top_risky_devices': [
            _device(item) for item in data.get('top_risky_devices') or []
        ],
    }
    if rack_id:
        payload['items'] = [_device(item) for item in devices]
    return payload


def history(conn, user, params=None) -> dict[str, Any]:
    """健康历史：按采样时间聚合的平均分、在线率、采集成功率与告警。"""
    hours = range_hours(params if hasattr(params, 'get') else {})
    scope = _scope(conn, user)
    data = _service().fetch_device_health_history(
        conn,
        hours,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    ) or {}
    series = []
    for item in data.get('series') or []:
        row = _row(item)
        point = {key: row.get(key) for key in HISTORY_FIELDS}
        point['ts'] = _text(point.get('ts'), 64)
        for key in HISTORY_FIELDS:
            if key in ('ts',):
                continue
            if key in ('average_score', 'online_rate', 'collection_success_rate'):
                point[key] = _float(point.get(key))
            else:
                point[key] = _int(point.get(key))
        series.append(point)
    return {
        'range_hours': hours,
        'sample_count': _int(data.get('sample_count')),
        'new_alerts': _int(data.get('new_alerts')),
        'recovered_alerts': _int(data.get('recovered_alerts')),
        'avg_mttr_minutes': _float(data.get('avg_mttr_minutes')),
        'series': series,
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }


def detail(conn, user, device_id) -> dict[str, Any]:
    """单设备健康详情与最近未恢复告警；不存在或越权抛 ``LookupError``。"""
    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise LookupError('设备不存在。')
    scope = _scope(conn, user)
    devices = _service().load_devices_for_health(
        conn,
        device_id=device_id,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    if not devices:
        raise LookupError('设备不存在。')
    enriched = _service().annotate_devices_with_health(conn, list(devices))
    alerts = conn.execute(
        '''
        SELECT id, severity, title, message, interface_name, created_at
          FROM alert_events
         WHERE device_id = ?
           AND resolved_at IS NULL
           AND COALESCE(workflow_status, 'open') != 'suppressed'
         ORDER BY created_at DESC
         LIMIT ?
        ''',
        (device_id, MAX_ALERTS),
    ).fetchall()
    return {
        'device': _device(enriched[0]),
        'recent_open_alerts': [_alert(item) for item in alerts or []],
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }


def trend(conn, user, device_id, params=None) -> dict[str, Any]:
    """单设备健康趋势；设备不存在或越权抛 ``LookupError``。"""
    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise LookupError('设备不存在。')
    hours = range_hours(params if hasattr(params, 'get') else {})
    scope = _scope(conn, user)
    data = _service().fetch_device_health_trend(
        conn,
        device_id,
        hours,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    ) or {}
    device = _row(data.get('device'))
    if not device:
        raise LookupError('设备不存在。')
    series = []
    for item in data.get('series') or []:
        row = _row(item)
        point = {key: row.get(key) for key in TREND_FIELDS}
        point['ts'] = _text(point.get('ts'), 64)
        point['health_summary'] = _text(point.get('health_summary'), MAX_SUMMARY)
        point['health_score'] = (
            _int(point.get('health_score'))
            if point.get('health_score') is not None else None
        )
        point['health_score_available'] = _bool_or_none(
            point.get('health_score_available'),
        )
        for key in (
            'data_confidence', 'open_alert_count', 'critical_open_alerts',
            'major_open_alerts', 'warning_open_alerts', 'interface_down_count',
            'interface_flap_count', 'high_util_interface_count',
            'interface_error_count',
        ):
            point[key] = _int(point.get(key))
        point['health_reasons'] = _string_list(row.get('health_reasons'))
        series.append(point)
    return {
        'device': {
            'id': _text(device.get('id'), MAX_ID),
            'hostname': _text(device.get('hostname')),
            'ip_address': _text(device.get('ip_address'), MAX_ID),
            'platform': _text(device.get('platform'), 80),
            'role': _text(device.get('role'), 80),
            'site': _text(device.get('site'), MAX_TEXT),
        },
        'range_hours': hours,
        'sample_count': _int(data.get('sample_count')),
        'series': series,
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }
