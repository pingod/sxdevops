"""MAC 厂商识别（只读）。

引擎 ``oui_lookup`` 内置常见网络设备、终端与虚拟化厂商的 OUI 前缀表。
本模块把 MAC 归一化后按前 6 位十六进制查厂商，供 MAC 定位结果与独立查询
接口复用；未收录的前缀返回空厂商，不猜测、不访问外部服务。
"""
from __future__ import annotations

from .mac_locate_ops import normalize_mac

MAX_VENDOR_TEXT = 80


def _vendor_for_digits(digits: str) -> str:
    from netops.engine.services import oui_lookup

    return str(oui_lookup.lookup_vendor(digits) or '').strip()[:MAX_VENDOR_TEXT]


def vendor_for(normalized_mac: str) -> str:
    """按已归一化的 MAC 返回厂商名；未收录返回空字符串。"""
    digits = str(normalized_mac or '').replace(':', '').lower()
    if len(digits) != 12:
        return ''
    return _vendor_for_digits(digits)


def lookup(mac):
    """归一化 MAC 并返回 OUI 与厂商，不访问数据库或外部服务。"""
    normalized = normalize_mac(mac)
    digits = normalized.replace(':', '').lower()
    vendor = _vendor_for_digits(digits)
    return {
        'mac': normalized,
        'mac_display': normalized.upper(),
        'oui': digits[:6].upper(),
        'vendor': vendor,
        'known': bool(vendor),
    }
