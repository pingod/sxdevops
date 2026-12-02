"""设备 SNMP 硬件传感器与采集覆盖浏览（只读）。

引擎 ``snmp_hardware_inventory_service`` 把 ENTITY-MIB / LibreNMS 规则发现的
CPU、内存池、温度、风扇、电源、光模块等部件写成 ``snmp_hardware_sensors``，
并按来源/部件类别记录覆盖状态与发现尝试。本适配层只做参数校验、字段白名单
与截断，不解析 SNMP 原始响应，也不返回凭据、团体名或设备地址。
"""
from __future__ import annotations

import re

MAX_DEVICE_ID = 128
MAX_COMPONENT_CLASS = 64
MAX_TEXT = 500
MAX_REASON = 1000
DEFAULT_RUN_LIMIT = 50
MAX_RUN_LIMIT = 500

_COMPONENT_PATTERN = re.compile(r'^[a-z0-9_]{1,64}$')

_SENSOR_FIELDS = (
    'sensor_key', 'source_type', 'data_origin', 'component_class',
    'measurement_type', 'series_variant', 'sensor_name', 'entity_name',
    'group_name', 'unit', 'discovery_status', 'lifecycle_status', 'enabled',
    'last_value', 'last_quality', 'last_success', 'last_sample_at',
    'first_seen', 'last_seen',
)

_SENSOR_JSON_FIELDS = ('index', 'index_labels', 'states', 'thresholds', 'metadata')

_CAPABILITY_FIELDS = (
    'source_type', 'component_class', 'last_status', 'coverage_complete',
    'active_sensor_count', 'last_discovered_count', 'rule_version',
    'last_attempt_at', 'last_success_at', 'reason_code', 'reason',
)

_RUN_FIELDS = (
    'attempt_id', 'source_type', 'component_class', 'status',
    'coverage_complete', 'discovered_count', 'rule_version', 'reason_code',
    'reason', 'started_at', 'finished_at',
)


def _service():
    from netops.engine.services import snmp_hardware_inventory_service

    return snmp_hardware_inventory_service


def _clean_device_id(device_id):
    value = str(device_id or '').strip()
    if not value:
        raise ValueError('device_id 不能为空。')
    if len(value) > MAX_DEVICE_ID:
        raise ValueError(f'device_id 长度不能超过 {MAX_DEVICE_ID} 个字符。')
    return value


def _clean_component(value):
    text = str(value or '').strip()
    if not text:
        return None
    if not _COMPONENT_PATTERN.match(text):
        raise ValueError('component_class 只能包含小写字母、数字与下划线，最长 64 个字符。')
    return text


def _flag(value, default=True):
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _run_limit(value):
    if value is None or value == '':
        return DEFAULT_RUN_LIMIT
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'limit 必须在 1 到 {MAX_RUN_LIMIT} 之间。') from None
    if not 1 <= limit <= MAX_RUN_LIMIT:
        raise ValueError(f'limit 必须在 1 到 {MAX_RUN_LIMIT} 之间。')
    return limit


def _text(value, limit=MAX_TEXT):
    return str(value or '')[:limit]


def _pick(item, fields):
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def _sensor_item(item):
    payload = _pick(item, _SENSOR_FIELDS)
    payload['enabled'] = bool(payload.get('enabled'))
    for field in _SENSOR_JSON_FIELDS:
        value = item.get(field) if isinstance(item, dict) else None
        if field == 'index':
            payload[field] = list(value) if isinstance(value, (list, tuple)) else []
        else:
            payload[field] = dict(value) if isinstance(value, dict) else {}
    return payload


def list_sensors(conn, device_id, params=None):
    """按设备列出硬件传感器，可按部件类别过滤。"""
    device_id = _clean_device_id(device_id)
    params = params or {}
    component_class = _clean_component(params.get('component_class'))
    include_retired = _flag(params.get('include_retired'), default=False)
    rows = _service().list_hardware_sensors(
        conn,
        device_id,
        component_class=component_class,
        include_retired=include_retired,
    )
    items = [_sensor_item(row) for row in rows or []]
    counts = {}
    for item in items:
        key = str(item.get('component_class') or 'unknown')
        counts[key] = counts.get(key, 0) + 1
    return {
        'device_id': device_id,
        'items': items,
        'total': len(items),
        'component_counts': counts,
        'include_retired': include_retired,
    }


def list_capabilities(conn, device_id):
    """按设备返回各来源/部件类别的最新采集覆盖状态。"""
    device_id = _clean_device_id(device_id)
    rows = _service().list_hardware_capabilities(conn, device_id)
    items = []
    for row in rows or []:
        payload = _pick(row, _CAPABILITY_FIELDS)
        payload['coverage_complete'] = bool(payload.get('coverage_complete'))
        payload['reason'] = _text(payload.get('reason'), MAX_REASON)
        items.append(payload)
    return {'device_id': device_id, 'items': items, 'total': len(items)}


def list_discovery_runs(conn, device_id, params=None):
    """按设备返回最近发现尝试，最新在前。"""
    device_id = _clean_device_id(device_id)
    params = params or {}
    component_class = _clean_component(params.get('component_class'))
    limit = _run_limit(params.get('limit'))
    rows = _service().list_hardware_discovery_runs(
        conn,
        device_id,
        component_class=component_class,
        limit=limit,
    )
    items = []
    for row in rows or []:
        payload = _pick(row, _RUN_FIELDS)
        payload['coverage_complete'] = bool(payload.get('coverage_complete'))
        payload['reason'] = _text(payload.get('reason'), MAX_REASON)
        items.append(payload)
    return {'device_id': device_id, 'items': items, 'total': len(items), 'limit': limit}
