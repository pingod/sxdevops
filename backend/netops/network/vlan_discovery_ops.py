"""VLAN 目录观测证据浏览与目录重算（适配层）。

引擎 ``vlan_discovery_service`` 负责把接口 VLAN、ARP/MAC 与 CLI VLAN
快照投影成 ``vlans`` 目录，并在重算后清理不再有实时来源的自动行。本适配层：

- 按调用者资源范围（站点 / 设备组）收敛证据，越权访问直接拒绝；
- 只读聚合单个 VLAN 的证据来源与计数，字段白名单；
- 重算限定为全局账号或授权站点内的单站点重算，避免跨站点写放大。

不返回设备管理地址、凭据、团体名或引擎原始异常。
"""
from __future__ import annotations

from typing import Any

MAX_TEXT = 200
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_PAGE = 100000
MAX_ID = 128

SOURCE_LABELS = {
    'interface_access': '接口 access/native VLAN',
    'interface_trunk': '接口 allowed VLAN',
    'interface_svi': 'SVI 接口名',
    'arp_table': 'ARP 表',
    'mac_table': 'MAC 地址表',
    'cli_vlan': 'CLI VLAN 快照',
}

_EVIDENCE_FIELDS = ('device_id', 'hostname', 'source', 'interface_name', 'observed_at')

_VLAN_FIELDS = (
    'id', 'vlan_id', 'name', 'site_id', 'site_name', 'status',
    'discovery_source', 'first_discovered_at', 'last_discovered_at',
)


def _service():
    from netops.engine.services import vlan_discovery_service

    return vlan_discovery_service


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


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _vlan_pk(value) -> str:
    text = _clean(value, MAX_ID)
    if not text:
        raise ValueError('VLAN ID 不能为空。')
    return text


def page_params(page, page_size) -> tuple[int, int]:
    """把页码与每页条数收敛到合法区间。"""
    try:
        page_no = int(page or 1)
    except (TypeError, ValueError):
        page_no = 1
    try:
        size = int(page_size or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    page_no = min(max(page_no, 1), MAX_PAGE)
    size = min(max(size, 1), MAX_PAGE_SIZE)
    return page_no, size


def _resource_scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')


def _restricted(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _device_predicate(scope) -> tuple[str, tuple]:
    if not _restricted(scope):
        return '', ()
    from netops.engine.services.rack_scope_service import device_scope_predicate

    predicate, params = device_scope_predicate(scope, device_alias='d')
    return predicate or '1 = 0', tuple(params)


def _site_expression() -> str:
    return (
        "COALESCE(NULLIF(pa.site_id, ''), NULLIF(d.site_id, ''), "
        "NULLIF(d.site, ''), '')"
    )


def load_vlan(conn, vlan_pk) -> dict:
    """读取 VLAN 目录行；不存在抛 ``LookupError``。"""
    target = _vlan_pk(vlan_pk)
    row = conn.execute(
        f"""SELECT v.id, v.vlan_id, v.name, v.site_id, v.status,
                   v.discovery_source, v.first_discovered_at, v.last_discovered_at,
                   COALESCE(s.site_name, '') AS site_name
              FROM vlans v
              LEFT JOIN sites s ON s.id = v.site_id
             WHERE v.id = ?""",
        (target,),
    ).fetchone()
    if row is None:
        raise LookupError('VLAN 不存在。')
    payload = {field: _row_get(row, field) for field in _VLAN_FIELDS}
    payload['vlan_id'] = _int(payload.get('vlan_id'))
    payload['site_id'] = _clean(payload.get('site_id'))
    payload['site_name'] = _clean(payload.get('site_name'))
    payload['name'] = _clean(payload.get('name'))
    payload['status'] = _clean(payload.get('status'))
    payload['discovery_source'] = _clean(payload.get('discovery_source'))
    payload['first_discovered_at'] = _clean(payload.get('first_discovered_at'))
    payload['last_discovered_at'] = _clean(payload.get('last_discovered_at'))
    return payload


def _assert_site_visible(scope, site_id: str) -> None:
    """站点授权要求 VLAN 站点在授权集合内；纯设备组授权由设备谓词收敛。"""
    if not _restricted(scope):
        return
    if scope.site_ids:
        if site_id in set(scope.site_ids):
            return
        raise PermissionError('当前账号没有该站点 VLAN 的证据权限。')
    if scope.device_group_ids:
        return
    raise PermissionError('当前账号没有该站点 VLAN 的证据权限。')


def _fetch(conn, sql, params=()) -> list[dict]:
    rows = conn.execute(sql, tuple(params)).fetchall() or []
    return [dict(row) if not isinstance(row, dict) else row for row in rows]


def _interface_evidence(conn, scope, *, vlan_id: int, site_id: str) -> list[dict]:
    service = _service()
    predicate, params = _device_predicate(scope)
    site_expr = _site_expression()
    clauses = [f"{site_expr} = ?"]
    query_params: list[Any] = [site_id]
    if predicate:
        clauses.append(predicate)
        query_params.extend(params)
    rows = _fetch(
        conn,
        f"""SELECT i.device_id, i.interface_name, i.access_vlan, i.native_vlan,
                   i.allowed_vlans, i.last_seen,
                   COALESCE(d.hostname, '') AS hostname,
                   {site_expr} AS site_id
              FROM interfaces i
              JOIN devices d ON d.id = i.device_id
              LEFT JOIN physical_assets pa ON pa.id = d.asset_id
             WHERE {' AND '.join(clauses)}""",
        query_params,
    )
    evidence: list[dict] = []
    for row in rows:
        device_id = _clean(row.get('device_id'), MAX_ID)
        if not device_id:
            continue
        hostname = _clean(row.get('hostname'))
        interface_name = _clean(row.get('interface_name'))
        observed_at = _clean(row.get('last_seen'))
        access = service.parse_vlan_values(row.get('access_vlan'))
        native = service.parse_vlan_values(row.get('native_vlan'))
        allowed = service.parse_vlan_values(row.get('allowed_vlans'))
        if vlan_id in access or vlan_id in native:
            evidence.append({
                'device_id': device_id, 'hostname': hostname,
                'source': 'interface_access', 'interface_name': interface_name,
                'observed_at': observed_at,
            })
        if vlan_id in allowed:
            evidence.append({
                'device_id': device_id, 'hostname': hostname,
                'source': 'interface_trunk', 'interface_name': interface_name,
                'observed_at': observed_at,
            })
        if service.parse_vlan_id_from_interface(interface_name) == vlan_id:
            evidence.append({
                'device_id': device_id, 'hostname': hostname,
                'source': 'interface_svi', 'interface_name': interface_name,
                'observed_at': observed_at,
            })
    return evidence


def _table_evidence(conn, scope, *, table: str, source: str, vlan_id: int, site_id: str) -> list[dict]:
    predicate, params = _device_predicate(scope)
    site_expr = _site_expression()
    clauses = ['t.vlan_id = ?', f"{site_expr} = ?"]
    query_params: list[Any] = [vlan_id, site_id]
    if predicate:
        clauses.append(predicate)
        query_params.extend(params)
    rows = _fetch(
        conn,
        f"""SELECT t.device_id, t.interface_name, t.last_updated,
                   COALESCE(d.hostname, '') AS hostname
              FROM {table} t
              JOIN devices d ON d.id = t.device_id
              LEFT JOIN physical_assets pa ON pa.id = d.asset_id
             WHERE {' AND '.join(clauses)}""",
        query_params,
    )
    evidence: list[dict] = []
    for row in rows:
        device_id = _clean(row.get('device_id'), MAX_ID)
        if not device_id:
            continue
        evidence.append({
            'device_id': device_id,
            'hostname': _clean(row.get('hostname')),
            'source': source,
            'interface_name': _clean(row.get('interface_name')),
            'observed_at': _clean(row.get('last_updated')),
        })
    return evidence


def _cli_evidence(conn, scope, *, vlan_id: int, site_id: str) -> list[dict]:
    predicate, params = _device_predicate(scope)
    site_expr = _site_expression()
    clauses = ['o.vlan_id = ?', f"{site_expr} = ?"]
    query_params: list[Any] = [vlan_id, site_id]
    if predicate:
        clauses.append(predicate)
        query_params.extend(params)
    rows = _fetch(
        conn,
        f"""SELECT o.device_id, o.vlan_name, o.observed_at,
                   COALESCE(d.hostname, '') AS hostname
              FROM cmdb_device_vlan_observations o
              JOIN cmdb_collection_snapshots s
                ON s.device_id = o.device_id
               AND s.domain = 'vlan_inventory'
               AND s.successful_generation > 0
               AND s.successful_generation = o.generation
              JOIN devices d ON d.id = o.device_id
              LEFT JOIN physical_assets pa ON pa.id = d.asset_id
             WHERE {' AND '.join(clauses)}""",
        query_params,
    )
    evidence: list[dict] = []
    for row in rows:
        device_id = _clean(row.get('device_id'), MAX_ID)
        if not device_id:
            continue
        evidence.append({
            'device_id': device_id,
            'hostname': _clean(row.get('hostname')),
            'source': 'cli_vlan',
            'interface_name': _clean(row.get('vlan_name')),
            'observed_at': _clean(row.get('observed_at')),
        })
    return evidence


def vlan_evidence(conn, user, vlan_pk, *, page=1, page_size=DEFAULT_PAGE_SIZE) -> dict:
    """返回单个 VLAN 的证据来源、计数与分页明细。"""
    vlan = load_vlan(conn, vlan_pk)
    scope = _resource_scope(conn, user)
    _assert_site_visible(scope, vlan['site_id'])
    vlan_id = vlan['vlan_id']
    site_id = vlan['site_id']

    evidence: list[dict] = []
    if 1 <= vlan_id <= 4094:
        evidence.extend(_interface_evidence(conn, scope, vlan_id=vlan_id, site_id=site_id))
        evidence.extend(_table_evidence(
            conn, scope, table='arp_table', source='arp_table',
            vlan_id=vlan_id, site_id=site_id,
        ))
        evidence.extend(_table_evidence(
            conn, scope, table='mac_table', source='mac_table',
            vlan_id=vlan_id, site_id=site_id,
        ))
        evidence.extend(_cli_evidence(conn, scope, vlan_id=vlan_id, site_id=site_id))

    counts: dict[str, int] = {}
    devices: set[str] = set()
    for item in evidence:
        counts[item['source']] = counts.get(item['source'], 0) + 1
        devices.add(item['device_id'])
    evidence.sort(
        key=lambda item: (
            item['observed_at'], item['device_id'], item['source'], item['interface_name'],
        ),
        reverse=True,
    )
    page_no, size = page_params(page, page_size)
    start = (page_no - 1) * size
    items = [
        {field: item.get(field) or '' for field in _EVIDENCE_FIELDS}
        for item in evidence[start:start + size]
    ]
    live = bool(
        _service().has_live_vlan_observations(conn, site_id=site_id or None, vlan_id=vlan_id),
    )
    return {
        'vlan': vlan,
        'live': live,
        'total': len(evidence),
        'device_count': len(devices),
        'source_counts': [
            {'source': source, 'label': SOURCE_LABELS.get(source, source), 'count': count}
            for source, count in sorted(counts.items())
        ],
        'items': items,
        'page': page_no,
        'page_size': size,
    }


def reconcile(conn, user, *, site_id='') -> dict:
    """按授权范围重算 VLAN 目录；返回引擎计数白名单。"""
    scope = _resource_scope(conn, user)
    requested = _clean(site_id, MAX_ID)
    if not _restricted(scope):
        target_site = requested or None
    elif scope.site_ids:
        if not requested:
            raise ValueError('受限账号重算 VLAN 目录必须指定授权站点。')
        if requested not in set(scope.site_ids):
            raise PermissionError('当前账号没有该站点的 VLAN 目录重算权限。')
        target_site = requested
    else:
        raise PermissionError('设备组授权无法按站点重算 VLAN 目录。')
    # 引擎在传入连接时不自行提交，由视图在同一事务内 commit；
    # 目录变化时引擎已自行递增 vlans/bindings/interfaces 读版本。
    result = _service().sync_observed_vlans(conn=conn, site_scope=target_site)
    payload = result if isinstance(result, dict) else {}
    return {
        'site_id': target_site or '',
        'observed': _int(payload.get('observed')),
        'created': _int(payload.get('created')),
        'updated': _int(payload.get('updated')),
        'deleted': _int(payload.get('deleted')),
        'linked_prefixes': _int(payload.get('linked_prefixes')),
    }
