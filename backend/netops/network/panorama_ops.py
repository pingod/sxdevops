"""设备全息视图：包装引擎 IPAM 全景查询并限制返回规模。

引擎 ``ipam_panorama_service.get_device_holographic_panorama`` 汇总设备身份、
L3 接口、端口诊断、ARP/MAC 观测与拓扑邻居五个维度。这里只负责参数校验、
列表裁剪与异常收敛，查询全程只读。
"""
from __future__ import annotations

from typing import Any

from netops.core.db import engine_connection

MAX_PAGE_SIZE = 100
MAX_L3_INTERFACES = 1000
MAX_NEIGHBORS = 100
MAX_TEXT = 128
MAX_PAGE = 100000


def _service():
    from netops.engine.services import ipam_panorama_service

    return ipam_panorama_service


def _int_param(value, label, default, minimum, maximum):
    if value is None or str(value).strip() == '':
        return default
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label}必须是整数。') from exc
    if number < minimum or number > maximum:
        raise ValueError(f'{label}必须在 {minimum} 到 {maximum} 之间。')
    return number


def _text(value, limit=MAX_TEXT):
    return str(value or '').strip()[:limit]


def _dict_list(value, limit):
    items = value if isinstance(value, list) else []
    return [item for item in items[:limit] if isinstance(item, dict)]


def _payload(result: dict[str, Any]) -> dict[str, Any]:
    identity = result.get('asset_identity')
    identity = identity if isinstance(identity, dict) else {}
    l3_interfaces = _dict_list(result.get('l3_interfaces'), MAX_L3_INTERFACES)
    l3_total = len(result.get('l3_interfaces') or [])
    preview = result.get('arp_mac_preview')
    preview = preview if isinstance(preview, dict) else {}
    diagnostics = result.get('target_port_diagnostics')
    return {
        'asset_identity': identity,
        'l3_interfaces': l3_interfaces,
        'l3_total': l3_total,
        'l3_truncated': l3_total > MAX_L3_INTERFACES,
        'target_port_diagnostics': diagnostics if isinstance(diagnostics, dict) else None,
        'arp_mac_preview': {
            'arp': _dict_list(preview.get('arp'), MAX_PAGE_SIZE),
            'arp_total': int(preview.get('arp_total') or 0),
            'arp_page': int(preview.get('arp_page') or 1),
            'arp_page_size': int(preview.get('arp_page_size') or 10),
            'arp_total_pages': int(preview.get('arp_total_pages') or 1),
            'mac': _dict_list(preview.get('mac'), MAX_PAGE_SIZE),
            'mac_total': int(preview.get('mac_total') or 0),
            'mac_page': int(preview.get('mac_page') or 1),
            'mac_page_size': int(preview.get('mac_page_size') or 10),
            'mac_total_pages': int(preview.get('mac_total_pages') or 1),
            'limit': int(preview.get('limit') or 10),
        },
        'topology_neighbors': _dict_list(
            result.get('topology_neighbors'), MAX_NEIGHBORS,
        ),
    }


def get_device_panorama(device_id, params=None):
    """返回单台设备的五维全景；参数非法时抛 ValueError，设备缺失抛 LookupError。"""
    params = params if hasattr(params, 'get') else {}
    key = _text(device_id, 128)
    if not key:
        raise ValueError('设备 ID 不能为空。')
    highlight_port = _text(params.get('highlight_port'), 64)
    keyword = _text(params.get('q'), 128)
    arp_page = _int_param(params.get('arp_page'), 'ARP 页码', 1, 1, MAX_PAGE)
    arp_page_size = _int_param(
        params.get('arp_page_size'), 'ARP 每页条数', 10, 1, MAX_PAGE_SIZE,
    )
    mac_page = _int_param(params.get('mac_page'), 'MAC 页码', 1, 1, MAX_PAGE)
    mac_page_size = _int_param(
        params.get('mac_page_size'), 'MAC 每页条数', 10, 1, MAX_PAGE_SIZE,
    )
    with engine_connection() as conn:
        result = _service().get_device_holographic_panorama(
            key,
            highlight_port=highlight_port,
            arp_mac_filter=keyword,
            arp_page=arp_page,
            arp_page_size=arp_page_size,
            mac_page=mac_page,
            mac_page_size=mac_page_size,
            conn=conn,
        )
    if not result:
        raise LookupError('设备不存在。')
    if not isinstance(result, dict):
        raise RuntimeError('设备全息视图返回格式异常。')
    return _payload(result)