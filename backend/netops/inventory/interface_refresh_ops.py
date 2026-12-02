"""设备接口清单与状态的按需 SNMP 刷新。

页面通过本模块触发引擎 ``interface_collection_service`` 的单设备刷新：

- ``refresh_snmp_interface_inventory``：只读 IF-MIB 的 ifName/ifIndex，补齐
  接口清单，不改接口状态；
- ``refresh_snmp_interface_status``：读取名称、运行状态、MAC 与 MTU，同时
  刷新 ``interfaces`` 行。

两者都直接对设备做只读 SNMP GET/WALK，不执行 CLI 命令，也不改动 VLAN、
ip_inventory 与 IPAM 记录。适配层只做错误码收敛、字段白名单与截断，不把
团体名、凭据、设备地址或引擎原始异常返回给前端。
"""
from __future__ import annotations

MAX_SKIPPED = 20
MAX_INTERFACE_NAME = 64

# 这些错误码来自设备配置，重试不会成功，按参数问题返回 400。
CONFIGURATION_ERRORS = frozenset({
    'snmp_collection_disabled',
    'snmp_credentials_unavailable',
    'snmp_not_configured',
    'device_ip_missing',
    'snmp_port_invalid',
})

_READ_FAILURE_MESSAGE = '读取设备端口失败，请检查 SNMP 连通性与只读视图后重试。'


def _service():
    from netops.engine.services import interface_collection_service

    return interface_collection_service


def _clean_device_id(device_id):
    value = str(device_id or '').strip()
    if not value:
        raise ValueError('device_id 不能为空。')
    return value


def _translate(exc):
    """把引擎的接口刷新异常收敛为中文 DRF 可翻译异常。"""
    code = str(getattr(exc, 'code', '') or '')
    message = str(exc or '').strip()
    if isinstance(exc, (LookupError, ValueError)) and not code:
        # 适配层自身的校验异常原样透出（已经是中文参数说明）。
        return exc
    if code in CONFIGURATION_ERRORS:
        return ValueError(message or '设备的 SNMP 采集配置不完整，无法刷新接口。')
    if '设备不存在' in message:
        return LookupError('设备不存在。')
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return RuntimeError(_READ_FAILURE_MESSAGE)
    # 读取/落库失败的引擎文案可能带设备地址或凭据细节，统一用固定中文提示。
    return RuntimeError(_READ_FAILURE_MESSAGE)


def _call(function, device_id):
    try:
        return function(device_id)
    except Exception as exc:  # noqa: BLE001 - 统一收敛为中文异常
        raise _translate(exc) from exc


def _count(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _skipped(items):
    result = []
    for item in items or []:
        name = str(item or '').strip()
        if not name:
            continue
        result.append(name[:MAX_INTERFACE_NAME])
        if len(result) >= MAX_SKIPPED:
            break
    return result


def refresh_inventory(device_id):
    """按设备刷新 IF-MIB 接口名称与索引。"""
    device_id = _clean_device_id(device_id)
    payload = _call(_service().refresh_snmp_interface_inventory, device_id)
    if not isinstance(payload, dict):
        raise RuntimeError('接口清单刷新返回结构不合法。')
    return {
        'device_id': str(payload.get('device_id') or device_id),
        'mode': 'inventory',
        'interface_count': _count(payload.get('interface_count')),
        'updated_count': _count(payload.get('updated_count')),
    }


def refresh_status(device_id):
    """按设备刷新 IF-MIB 接口状态、MAC 与 MTU。"""
    device_id = _clean_device_id(device_id)
    payload = _call(_service().refresh_snmp_interface_status, device_id)
    if not isinstance(payload, dict):
        raise RuntimeError('接口状态刷新返回结构不合法。')
    return {
        'device_id': str(payload.get('device_id') or device_id),
        'hostname': str(payload.get('hostname') or ''),
        'mode': 'status',
        'interface_count': _count(payload.get('interface_count')),
        'updated_count': _count(payload.get('updated_count')),
        'mac_count': _count(payload.get('mac_count')),
        'mac_complete': bool(payload.get('mac_complete')),
        'skipped_interfaces': _skipped(payload.get('skipped_interfaces')),
    }
