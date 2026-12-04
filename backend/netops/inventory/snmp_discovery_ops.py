"""设备 SNMP 硬件发现交接状态（只读）。

对齐上游 ``GET /devices/{device_id}/snmp-discovery``：硬件发现与轮询由绑定
的 LibreNMS 运行时负责，本平台只返回设备身份并明确交接状态，不返回指标、
接口或导出模块细节，也不访问外部服务或设备。
"""
from __future__ import annotations

from .models import Device

STATUS_DELEGATED = 'delegated_to_librenms'
DELEGATED_REASON = '硬件发现与轮询由绑定的 LibreNMS 运行时负责'
IDENTITY_FIELDS = ('vendor', 'platform', 'model')


def _text(value):
    return str(value or '').strip()


def discover(device_id):
    """按设备返回硬件发现交接状态；设备不存在时抛 LookupError。"""
    device = Device.objects.filter(pk=device_id).first()
    if not device:
        raise LookupError('设备不存在。')
    return {
        'device_id': _text(device.id),
        'status': STATUS_DELEGATED,
        'reason': DELEGATED_REASON,
        'identity': {
            key: _text(getattr(device, key, '')) for key in IDENTITY_FIELDS
        },
        'serial_number': _text(device.serial_number) or _text(device.sn),
        'metrics': {},
        'interface': {},
        'exporter_module': {},
    }
