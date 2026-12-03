"""MAC 地址接入位置定位（只读）。

引擎 ``ip_locator_service.locate_mac_path`` 在当前 FDB 快照、拓扑上联与
反向 ARP/ND 观测中反查一个 MAC，返回交换机端口、VLAN、上联邻居、关联 IP
与追踪步骤。本适配层只负责：

- 归一化 MAC（冒号、短横线、点分与裸 12 位十六进制）；
- 按调用者的资源范围解析可见设备集合，并把结果交给引擎做设备过滤；
- 字段白名单与长度截断。

不返回设备管理地址、团体名、凭据或引擎原始异常。
"""
from __future__ import annotations

MAX_MAC_INPUT = 64
MAX_DEVICE_ID = 128
MAX_TEXT = 200
MAX_REASON = 500
MAX_ITEMS = 200

_HEX_DIGITS = frozenset('0123456789abcdef')

_LOCATION_FIELDS = (
    'switch_id', 'switch_name', 'site_id', 'site_name', 'port', 'vlan',
    'mac_type', 'is_uplink', 'stop_reason', 'observed_at',
    'address_space_id', 'address_space_name',
)

_NEIGHBOR_FIELDS = ('neighbor_device_id', 'neighbor_device_name', 'neighbor_port')

_RELATED_IP_FIELDS = (
    'ip', 'source', 'device_id', 'device_name', 'interface_name', 'vlan',
    'site_id', 'site_name', 'address_space_id', 'address_space_name',
    'observed_at',
)

_ARP_SOURCE_FIELDS = ('device_id', 'device', 'interface', 'vlan', 'source', 'observed_at')

_TRACE_FIELDS = (
    'step', 'device_id', 'device_name', 'port', 'vlan', 'is_uplink',
    'stop_reason', 'observed_at',
)

_STOP_REASONS = {
    'access_port_candidate': '接入端口候选',
    'multiple_uplink_neighbors': '上联存在多个邻居',
    'missing_downstream_fdb_snapshot': '缺少下游交换机 FDB 快照',
    'traced_to_downstream_switch': '已追踪到下游交换机',
}


def _service():
    from netops.engine.services import ip_locator_service

    return ip_locator_service


def _row_get(row, key, index=0):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        pass
    try:
        return row[index]
    except (IndexError, TypeError):
        return None


def normalize_mac(value):
    """把常见 MAC 写法归一化为 ``aa:bb:cc:dd:ee:ff``。"""
    raw = str(value or '').strip()
    if not raw:
        raise ValueError('mac 不能为空。')
    if len(raw) > MAX_MAC_INPUT:
        raise ValueError(f'mac 长度不能超过 {MAX_MAC_INPUT} 个字符。')
    hex_digits = ''.join(ch for ch in raw.lower() if ch in _HEX_DIGITS)
    if len(hex_digits) != 12:
        raise ValueError('mac 必须是 12 位十六进制地址，支持 aa:bb:cc:dd:ee:ff、aa-bb-... 与 aabb.ccdd.eeff。')
    return ':'.join(hex_digits[index:index + 2] for index in range(0, 12, 2))


def _clean_site_id(value):
    text = str(value or '').strip()
    if not text:
        return ''
    if len(text) > MAX_DEVICE_ID:
        raise ValueError(f'site_id 长度不能超过 {MAX_DEVICE_ID} 个字符。')
    return text


def _text(value, limit=MAX_TEXT):
    return str(value or '')[:limit]


def _pick(item, fields):
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def resolve_authorized_device_ids(conn, user, site_id=''):
    """按调用者资源范围解析可见设备集合；受限账号无授权范围时返回空列表。"""
    from netops.engine.services.rack_scope_service import (
        allowed_resource_scope,
        device_scope_predicate,
    )

    scope = allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')
    clauses = []
    params = []
    predicate, predicate_params = device_scope_predicate(scope, device_alias='d')
    if predicate:
        clauses.append(predicate)
        params.extend(predicate_params)
    if scope.tenant_id:
        clauses.append('d.tenant_id = ?')
        params.append(scope.tenant_id)
    requested_site = _clean_site_id(site_id)
    if requested_site:
        clauses.append("(d.site_id = ? OR d.site = ?)")
        params.extend([requested_site, requested_site])
    sql = 'SELECT d.id FROM devices d'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    rows = conn.execute(sql, tuple(params)).fetchall()
    allowed = {str(_row_get(row, 'id') or '').strip() for row in rows or []}
    allowed.discard('')
    return sorted(allowed)


def _location(item):
    payload = _pick(item, _LOCATION_FIELDS)
    payload['is_uplink'] = bool(payload.get('is_uplink'))
    payload['stop_reason'] = _text(payload.get('stop_reason'), MAX_REASON)
    payload['stop_reason_label'] = _STOP_REASONS.get(payload['stop_reason'], '')
    neighbors = item.get('uplink_neighbors') if isinstance(item, dict) else None
    payload['uplink_neighbors'] = [
        {field: _text(value, MAX_TEXT) for field, value in _pick(entry, _NEIGHBOR_FIELDS).items()}
        for entry in (neighbors or [])[:MAX_ITEMS]
        if isinstance(entry, dict)
    ]
    return payload


def _related_ip(item):
    payload = _pick(item, _RELATED_IP_FIELDS)
    return {field: _text(value, MAX_TEXT) for field, value in payload.items()}


def _arp_source(item):
    if not isinstance(item, dict):
        return None
    payload = _pick(item, _ARP_SOURCE_FIELDS)
    return {field: _text(value, MAX_TEXT) for field, value in payload.items()}


def _trace_step(item):
    payload = _pick(item, _TRACE_FIELDS)
    payload['is_uplink'] = bool(payload.get('is_uplink'))
    payload['stop_reason'] = _text(payload.get('stop_reason'), MAX_REASON)
    payload['stop_reason_label'] = _STOP_REASONS.get(payload['stop_reason'], '')
    neighbors = item.get('neighbors') if isinstance(item, dict) else None
    payload['neighbors'] = [
        {field: _text(value, MAX_TEXT) for field, value in _pick(entry, _NEIGHBOR_FIELDS).items()}
        for entry in (neighbors or [])[:MAX_ITEMS]
        if isinstance(entry, dict)
    ]
    return payload


def _searched_devices(value):
    source = value if isinstance(value, dict) else {}
    result = {}
    for key in ('arp', 'mac', 'lldp'):
        items = source.get(key)
        result[key] = [
            _text(item, MAX_TEXT) for item in (items or [])[:MAX_ITEMS] if str(item or '').strip()
        ]
    return result


def locate(conn, user, mac, *, site_id=''):
    """按 MAC 反查接入位置；范围由调用者的可见设备集合收敛。"""
    normalized = normalize_mac(mac)
    from . import mac_vendor_ops

    vendor = mac_vendor_ops.vendor_for(normalized)
    requested_site = _clean_site_id(site_id)
    authorized = resolve_authorized_device_ids(conn, user, requested_site)
    if not authorized:
        return {
            'mac': normalized,
            'mac_display': normalized.upper(),
            'vendor': vendor,
            'found': False,
            'ip': '',
            'related_ips': [],
            'arp_source': None,
            'locations': [],
            'trace_steps': [],
            'searched_devices': {'arp': [], 'mac': [], 'lldp': []},
            'elapsed_ms': 0,
            'scope': {'site_id': requested_site, 'authorized_device_count': 0},
            'message': '当前账号在该站点范围内没有可检索的设备，已跳过查询。',
        }
    result = _service().locate_mac_path(
        normalized,
        site_id=requested_site,
        authorized_device_ids=authorized,
    )
    result = result if isinstance(result, dict) else {}
    related_ips = [_related_ip(item) for item in (result.get('related_ips') or [])[:MAX_ITEMS]]
    locations = [_location(item) for item in (result.get('locations') or [])[:MAX_ITEMS]]
    trace_steps = [_trace_step(item) for item in (result.get('trace_steps') or [])[:MAX_ITEMS]]
    return {
        'mac': normalized,
        'mac_display': normalized.upper(),
        'vendor': vendor,
        'found': bool(result.get('found')),
        'ip': _text(result.get('ip'), MAX_TEXT),
        'related_ips': related_ips,
        'arp_source': _arp_source(result.get('arp_source')),
        'locations': locations,
        'trace_steps': trace_steps,
        'searched_devices': _searched_devices(result.get('searched_devices')),
        'elapsed_ms': int(result.get('elapsed_ms') or 0),
        'scope': {'site_id': requested_site, 'authorized_device_count': len(authorized)},
        'message': _text(result.get('message'), MAX_REASON),
    }
