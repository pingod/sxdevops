"""设备 SNMP 硬件发现诊断（只读）。

引擎 ``librenms_diagnostic_service.diagnose_librenms_hardware`` 会把本设备已保存的
SNMP 硬件库存收敛成一份诊断视图：整体状态与中文说明、采集时间线、逐来源覆盖、
按「来源 + 部件类别」的分组摘要，以及每条传感器的新鲜度与可信标记。上游用它回答
「为什么这台设备没有硬件数据」。本适配层只做：

- 只读已保存库存，不触发即时采集，也不连接设备；
- 用台账白名单字段构造设备信息，绝不下传设备地址；
- 逐字段白名单输出，去掉原始 SNMP 值、OID 明细、绑定信息与异常栈。
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

MAX_DEVICE_ID = 128
MAX_SENSORS = 500
MAX_GROUPS = 200
MAX_CAPABILITIES = 200

STATE_LABELS = {
    'available': '可用',
    'metadata_only': '仅有元数据',
    'pending': '待采集',
    'no_native_hardware_data': '无硬件数据',
    'unavailable': '不可用',
}

IDENTITY_FIELDS = ('hostname', 'display', 'os', 'version', 'hardware')
COLLECTION_FIELDS = (
    'engine_status',
    'sample_status',
    'export_status',
    'sync_status',
    'last_discovered',
    'last_polled',
    'poll_interval_seconds',
    'stale_after_seconds',
)
CAPABILITY_FIELDS = (
    'source_type',
    'component_class',
    'status',
    'coverage_complete',
    'active_sensor_count',
    'last_discovered_count',
    'rule_version',
    'source_commit',
    'discovery_version',
    'source_path',
    'last_attempt_at',
    'last_success_at',
    'reason_code',
    'reason',
)
GROUP_FIELDS = (
    'key',
    'source',
    'source_type',
    'component_class',
    'measurement_type',
    'unit',
    'entity_count',
    'enabled_count',
    'active_count',
    'value_count',
    'fresh_count',
    'latest_sample_at',
    'poll_interval_seconds',
    'status',
)
SENSOR_FIELDS = (
    'sensor_id',
    'sensor_class',
    'poller_type',
    'source',
    'source_type',
    'rule_version',
    'data_origin',
    'sensor_type',
    'sensor_descr',
    'group',
    'sensor_current',
    'unit',
    'states',
    'thresholds',
    'quality',
    'value_status',
    'freshness',
    'sample_age_seconds',
    'observed_at',
    'poll_interval_seconds',
    'registered_poll_interval_seconds',
    'enabled',
    'lifecycle_status',
    'discovery_status',
    'missing_success_count',
    'presence_status',
    'first_seen',
    'last_seen',
    'active',
)


def _engine():
    from netops.engine.services import librenms_diagnostic_service

    return librenms_diagnostic_service


def _run_async(coroutine):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


def _clean_device_id(device_id):
    value = str(device_id or '').strip()
    if not value:
        raise ValueError('device_id 不能为空。')
    if len(value) > MAX_DEVICE_ID:
        raise ValueError(f'device_id 长度不能超过 {MAX_DEVICE_ID} 个字符。')
    return value


def _load_device(conn, device_id):
    """读取诊断所需的台账字段；不存在时抛 ``LookupError``。"""
    row = conn.execute(
        """SELECT id, hostname, platform, model, vendor, sn
             FROM devices WHERE id = ?""",
        (device_id,),
    ).fetchone()
    if not row:
        raise LookupError('设备不存在。')
    return dict(row)


def _device_payload(row):
    """只传引擎需要的台账字段，刻意不带设备地址与凭据。"""
    return {
        'id': str(row.get('id') or ''),
        'hostname': str(row.get('hostname') or '').strip(),
        'platform': str(row.get('platform') or ''),
        'model': str(row.get('model') or ''),
        'vendor': str(row.get('vendor') or ''),
        'sn': str(row.get('sn') or ''),
    }


def _pick(source, fields):
    source = source if isinstance(source, dict) else {}
    return {field: source.get(field) for field in fields}


def _rows(value, fields, limit):
    rows = [item for item in (value or []) if isinstance(item, dict)]
    return [_pick(item, fields) for item in rows[:limit]]


def _identity(value):
    identity = _pick(value, IDENTITY_FIELDS)
    for key in ('hostname', 'display', 'os', 'version', 'hardware'):
        identity[key] = str(identity.get(key) or '')
    return identity


def _sanitize(result):
    result = result if isinstance(result, dict) else {}
    state = str(result.get('state') or 'unavailable')
    # hardware_sensors 已含无线部件，processor/memory 单独成桶，合并后去重保序。
    sensors = _rows(result.get('hardware_sensors'), SENSOR_FIELDS, MAX_SENSORS)
    for key in ('processor_sensors', 'memory_pools'):
        sensors.extend(_rows(result.get(key), SENSOR_FIELDS, MAX_SENSORS))
    deduped = []
    seen = set()
    for sensor in sensors:
        key = (sensor.get('sensor_id'), sensor.get('sensor_class'))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(sensor)
    sensors = deduped[:MAX_SENSORS]
    total_sensors = result.get('sensor_count')
    try:
        total_sensors = int(total_sensors or 0)
    except (TypeError, ValueError):
        total_sensors = 0
    capability_rows = _rows(result.get('capabilities'), CAPABILITY_FIELDS, MAX_CAPABILITIES)
    group_rows = _rows(result.get('metric_summary'), GROUP_FIELDS, MAX_GROUPS)
    return {
        'device_id': str(result.get('matched_device_id') or ''),
        'state': state,
        'state_label': STATE_LABELS.get(state, state),
        'message': str(result.get('message') or ''),
        'generated_at': str(result.get('generated_at') or ''),
        'identity': _identity(result.get('identity')),
        'collection': _pick(result.get('collection'), COLLECTION_FIELDS),
        'capabilities': capability_rows,
        'groups': group_rows,
        'sensors': sensors,
        'sensor_count': total_sensors,
        'active_sensor_count': int(result.get('active_sensor_count') or 0),
        'omitted_sensor_count': int(result.get('omitted_sensor_count') or 0),
        'has_data': state == 'available',
        'read_only': True,
    }


def diagnose(conn, device_id):
    """按设备返回已保存硬件库存的诊断视图。"""
    device_id = _clean_device_id(device_id)
    row = _load_device(conn, device_id)
    result = _run_async(_engine().diagnose_librenms_hardware(_device_payload(row)))
    return _sanitize(result)
