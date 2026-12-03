"""设备硬件部件状态摘要（只读）。

引擎 ``snmp_hardware_status_service`` 会把风扇与电源的 SNMP 部件样本收敛成
``fan_status``/``psu_status``，判定条件是「可信来源 + 采样未过期 + 质量 good +
测量类型 component_state + 发现版本匹配」。上游监控详情直接复用该聚合结果，
本适配层只做：

- 原样调用引擎聚合函数，不重新实现可信判定，也不把缺失样本当作健康或故障；
- 附带各类在用传感器数量，便于判断「没有状态」是未采集还是部件缺失；
- 按白名单返回，不返回凭据、设备地址、原始采样值或异常栈。
"""
from __future__ import annotations

MAX_DEVICE_ID = 128

COMPONENTS = (
    ('fan', ('fan_state', 'fan'), 'fan_status', '风扇'),
    ('psu', ('power_supply_state', 'power_supply', 'psu'), 'psu_status', '电源'),
)

STATUS_LABELS = {
    'ok': '正常',
    'warning': '告警',
    'failed': '故障',
    'unknown': '未知',
}


def _service():
    from netops.engine.services import snmp_hardware_status_service

    return snmp_hardware_status_service


def _inventory_service():
    from netops.engine.services import snmp_hardware_inventory_service

    return snmp_hardware_inventory_service


def _clean_device_id(device_id):
    value = str(device_id or '').strip()
    if not value:
        raise ValueError('device_id 不能为空。')
    if len(value) > MAX_DEVICE_ID:
        raise ValueError(f'device_id 长度不能超过 {MAX_DEVICE_ID} 个字符。')
    return value


def _status_entry(status, component_class, active_sensors):
    label = STATUS_LABELS.get(status or '')
    if status:
        detail = f'按最近可信采样判定为{label}。'
    elif active_sensors:
        detail = '有在用传感器，但缺少新鲜可信的状态样本，暂不判定。'
    else:
        detail = '未发现该部件的在用传感器，也没有可信状态样本。'
    return {
        'component_class': component_class,
        'status': status,
        'label': label or '未采集',
        'has_data': bool(status),
        'active_sensors': active_sensors,
        'detail': detail,
    }


def _active_sensor_count(conn, device_id, component_classes):
    total = 0
    for component_class in component_classes:
        try:
            rows = _inventory_service().list_hardware_sensors(
                conn,
                device_id,
                component_class=component_class,
                include_retired=False,
            )
        except Exception:  # noqa: BLE001 - 计数失败不影响状态摘要
            continue
        total += len(rows or [])
    return total


def get_status(conn, device_id):
    """按设备返回风扇/电源状态摘要；引擎异常原样抛给调用方翻译。"""
    device_id = _clean_device_id(device_id)
    statuses = _service().current_hardware_component_statuses(conn, device_id)
    statuses = statuses if isinstance(statuses, dict) else {}
    components = []
    for key, component_classes, status_key, label in COMPONENTS:
        status = statuses.get(status_key)
        active = _active_sensor_count(conn, device_id, component_classes)
        entry = _status_entry(status, component_classes[0], active)
        entry['key'] = key
        entry['name'] = label
        components.append(entry)
    has_data = any(item['has_data'] for item in components)
    return {
        'device_id': device_id,
        'fan_status': statuses.get('fan_status'),
        'psu_status': statuses.get('psu_status'),
        'has_data': has_data,
        'components': components,
        'summary': (
            '已按新鲜可信样本给出风扇与电源状态。'
            if has_data
            else '暂无新鲜可信的风扇/电源状态样本，不对部件健康做推断。'
        ),
    }
