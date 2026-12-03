"""设备 LibreNMS 固定规则探测（只读）。

上游在淘汰自定义 OID 采集后，保留「按固定 LibreNMS 规则对单台受管设备做一次
只读探测」的能力，用于确认设备能被规则识别、能发现哪些硬件传感器以及规则来源。
本适配层只接受受管设备 ID，不接收自定义 OID 或目标凭据；结果按白名单裁剪，
不返回设备地址、团体名或原始 SNMP 响应。
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Mapping

MAX_DEVICE_ID = 128
MAX_SENSORS = 100
MAX_CATEGORIES = 30
MAX_TEXT = 300

SENSOR_FIELDS = (
    'sensor_key', 'sensor_name', 'component_class', 'measurement_type',
    'series_variant', 'unit', 'value', 'last_value', 'status',
    'discovery_status', 'lifecycle_status', 'source_type',
)
CATEGORY_FIELDS = (
    'source_type', 'component_class', 'status', 'sensor_count',
    'rule_version', 'reason_code', 'reason',
)


def _run_async(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _text(value, limit=MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _device_id(value) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('device_id 不能为空。')
    if len(text) > MAX_DEVICE_ID:
        raise ValueError(f'device_id 长度不能超过 {MAX_DEVICE_ID} 个字符。')
    return text


def _row_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _device(conn, device_id) -> dict[str, Any]:
    row = conn.execute(
        'SELECT id, hostname, ip_address, vendor, platform, model, role, '
        'snmp_port, device_category FROM devices WHERE id = ?',
        (device_id,),
    ).fetchone()
    device = _row_dict(row)
    if not device:
        raise LookupError('设备不存在。')
    return device


def _sensor_payload(item) -> dict | None:
    if not isinstance(item, Mapping):
        return None
    payload = {}
    for field in SENSOR_FIELDS:
        if field not in item:
            continue
        value = item.get(field)
        if isinstance(value, bool) or isinstance(value, (int, float)):
            payload[field] = value
        else:
            payload[field] = _text(value)
    return payload or None


def _category_payload(item) -> dict | None:
    if not isinstance(item, Mapping):
        return None
    payload = {}
    for field in CATEGORY_FIELDS:
        value = item.get(field)
        if field == 'sensor_count':
            try:
                payload[field] = int(value or 0)
            except (TypeError, ValueError):
                payload[field] = 0
        elif isinstance(value, bool) or isinstance(value, (int, float)):
            payload[field] = value
        else:
            payload[field] = _text(value)
    return payload


def probe_rules(conn, device_id):
    """对单台设备执行一次固定规则探测；规则或传感器未通过来源校验时不下发。"""
    device_id = _device_id(device_id)
    device = _device(conn, device_id)

    from netops.engine.services import snmp_hardware_poller_service
    from netops.engine.services.librenms_source_policy import (
        is_trusted_hardware_sensor,
        verify_bundled_rule,
    )

    probe = _run_async(snmp_hardware_poller_service.inspect_librenms_hardware_rules(device))
    probe = probe if isinstance(probe, Mapping) else {}
    raw_rule = probe.get('rule')
    rule = dict(raw_rule) if isinstance(raw_rule, Mapping) else None
    if not rule or not verify_bundled_rule(rule):
        rule = None

    sensors = []
    for item in probe.get('sensors') or []:
        if not isinstance(item, Mapping) or not is_trusted_hardware_sensor(item):
            continue
        payload = _sensor_payload(item)
        if payload:
            sensors.append(payload)
        if len(sensors) >= MAX_SENSORS:
            break

    categories = []
    for item in probe.get('category_results') or []:
        payload = _category_payload(item)
        if payload:
            categories.append(payload)
        if len(categories) >= MAX_CATEGORIES:
            break

    identity = probe.get('identity')
    identity = identity if isinstance(identity, Mapping) else {}
    return {
        'device_id': device_id,
        'hostname': _text(device.get('hostname') or ''),
        'status': _text(probe.get('status') or 'unknown', 64),
        'message': _text(probe.get('reason') or probe.get('message') or ''),
        'success': bool(rule),
        'rule': {
            'os_key': _text(rule.get('os_key'), 128),
            'vendor': _text(rule.get('vendor'), 64),
            'platform': _text(rule.get('platform'), 64),
            'source_path': _text(rule.get('source_path'), 300),
            'source_commit': _text(rule.get('source_commit'), 64),
        } if rule else None,
        'identity': {
            'sys_name': _text(identity.get('sys_name'), 200),
            'sys_descr': _text(identity.get('sys_descr'), 300),
            'os_key': _text(identity.get('os_key'), 128),
            'model': _text(identity.get('model'), 200),
        },
        'sensor_count': len(sensors),
        'sensors': sensors,
        'category_results': categories,
        'truncated': len(sensors) >= MAX_SENSORS,
    }
