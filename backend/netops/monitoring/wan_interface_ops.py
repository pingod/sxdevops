"""WAN 链路表单：按设备刷新 SNMP 接口清单（适配层）。

对齐上游 ``POST /monitoring/wan-options/devices/{device_id}/interfaces/refresh``：

- 先复用引擎 ``list_wan_link_options_scoped`` 确认设备在 WAN 链路可选范围内，
  不存在或不可见时抛 ``LookupError``（视图映射为 404）；
- 再调用 ``interface_collection_service.refresh_snmp_interface_inventory`` 执行
  一次只读 SNMP IF-MIB 接口清单采集并落库到 ``interfaces``；
- 最后重新读取该设备的可选接口返回给链路表单。

本层只做参数校验与白名单投影，不直接连接数据库；接口凭据、SNMP 团体字与
引擎内部字段不会出现在响应里。
"""
from __future__ import annotations

from typing import Any

MAX_ID = 128
MAX_TEXT = 200
MAX_ACTION = 16
ACTIONS = ('create', 'update')

# 引擎错误码 -> 409；其余采集/落库失败按 502 处理。
CONFLICT_CODES = {
    'snmp_collection_disabled',
    'snmp_credentials_unavailable',
    'snmp_not_configured',
    'device_ip_missing',
    'snmp_port_invalid',
}

DEVICE_FIELDS = (
    'id',
    'hostname',
    'ip_address',
    'platform',
    'role',
    'device_category',
    'site_id',
    'site_name',
)
INTERFACE_FIELDS = (
    'id',
    'device_id',
    'interface_name',
    'if_index',
    'description',
    'speed',
    'oper_status',
)


class InterfaceRefreshError(RuntimeError):
    """按设备刷新接口清单失败；``conflict`` 决定 409 还是 502。"""

    def __init__(self, message: str, *, conflict: bool = False):
        super().__init__(message)
        self.conflict = conflict


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _options_lister():
    from netops.engine.services import wan_circuit_service

    return wan_circuit_service.list_wan_link_options_scoped


def _refresh_runner():
    from netops.engine.services import interface_collection_service

    return interface_collection_service.refresh_snmp_interface_inventory


def _service_error():
    from netops.engine.services.interface_collection_service import (
        InterfaceInventorySyncError,
    )

    return InterfaceInventorySyncError


def normalize_device_id(value) -> str:
    raw = str(value or '').strip()
    if not raw:
        raise ValueError('device_id 不能为空。')
    if len(raw) > MAX_ID:
        raise ValueError(f'device_id 长度不能超过 {MAX_ID} 个字符。')
    return raw


def normalize_action(value) -> str:
    action = _text(value, MAX_ACTION).lower() or 'create'
    if action not in ACTIONS:
        raise ValueError('action 仅支持 create 或 update。')
    return action


def _device_projection(device) -> dict[str, Any]:
    device = device if isinstance(device, dict) else {}
    payload = {key: device.get(key) for key in DEVICE_FIELDS}
    for key, limit in (
        ('id', MAX_ID), ('hostname', MAX_TEXT), ('ip_address', MAX_ID),
        ('platform', 64), ('role', 64), ('device_category', 64),
        ('site_id', MAX_ID), ('site_name', MAX_TEXT),
    ):
        payload[key] = _text(payload.get(key), limit)
    return payload


def _interface_projection(item) -> dict[str, Any]:
    item = item if isinstance(item, dict) else {}
    return {
        'id': _text(item.get('id'), MAX_ID),
        'device_id': _text(item.get('device_id'), MAX_ID),
        'interface_name': _text(item.get('interface_name'), MAX_TEXT),
        'if_index': _int(item.get('if_index')),
        'description': _text(item.get('description'), MAX_TEXT),
        'speed': _text(item.get('speed'), 64),
        'oper_status': _text(item.get('oper_status'), 64),
    }


def refresh(device_id, *, action='create', lister=None,
            refresh_runner=None) -> dict[str, Any]:
    """对单台设备执行 SNMP 接口清单采集，并返回刷新后的可选接口。"""
    device_id = normalize_device_id(device_id)
    action = normalize_action(action)
    lister = lister or _options_lister()
    runner = refresh_runner or _refresh_runner()

    inventory = lister(tenant_id='', device_id=device_id) or {}
    device = next(
        (
            item for item in (inventory.get('devices') or [])
            if str(item.get('id') or '') == device_id
        ),
        None,
    )
    if device is None:
        raise LookupError('设备不存在或不在 WAN 链路可选范围内。')

    try:
        result = runner(device_id) or {}
    except _service_error() as exc:
        raise InterfaceRefreshError(
            str(exc), conflict=getattr(exc, 'code', '') in CONFLICT_CODES,
        ) from exc

    refreshed = lister(tenant_id='', device_id=device_id) or {}
    interfaces = [
        _interface_projection(item)
        for item in (refreshed.get('interfaces') or [])
    ]
    if not interfaces:
        raise InterfaceRefreshError('SNMP 没有返回可用于专线监控的端口。')

    return {
        'success': True,
        'device': _device_projection(device),
        'refresh': {
            'device_id': device_id,
            'action': action,
            'interface_count': _int(result.get('interface_count'), len(interfaces)),
            'updated_count': _int(result.get('updated_count')),
        },
        'interfaces': interfaces,
        'interface_count': len(interfaces),
    }
