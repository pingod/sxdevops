"""拓扑物理链路清单（适配层）。

对齐上游 ``GET /topology/links``：返回当前物理链路读模型，支持
``limit``、``site_id``、``rack_id`` 与 ``include_stale``，并按调用者资源范围
（``allowed_resource_scope(asset/view)``）收敛到授权设备。

- ``limit`` 缺省返回完整授权链路集，上限 20000；
- 指定站点时先校验站点范围，越权抛 ``PermissionError``（视图映射 403）；
- ``rack_id`` 支持机架主键或机架编码，找不到抛 ``LookupError``（404），
  机架设备集合与授权集合求交；
- 链路读模型不可用或为空时回退证据物理图，并标记 ``graph_read_model``；
- 响应只白名单投影链路、未管理邻居与节点元数据，不回传 ``metadata_json``、
  租户标识或原始 LLDP 载荷。
"""
from __future__ import annotations

from typing import Any

MAX_LIMIT = 20000
MAX_ID_LENGTH = 128

LINK_FIELDS = (
    'id', 'link_key', 'link_kind',
    'source_device_id', 'source_hostname', 'source_port', 'source_port_normalized',
    'target_device_id', 'target_hostname', 'target_port', 'target_port_normalized',
    'source_site_id', 'target_site_id', 'source_site_name', 'target_site_name',
    'discovery_source', 'confidence', 'status', 'operational_state', 'stale_reason',
    'is_inferred', 'is_unmanaged', 'evidence_count', 'evidence_status',
    'evidence_directions', 'source_aggregation_name', 'target_aggregation_name',
    'member_count', 'active_member_count', 'members',
    'source_collection_evidence', 'target_collection_evidence',
    'created_at', 'updated_at', 'last_seen',
)
LINK_INT_FIELDS = ('evidence_count', 'member_count', 'active_member_count')
LINK_LIST_FIELDS = ('evidence_directions', 'members')
LINK_DICT_FIELDS = ('source_collection_evidence', 'target_collection_evidence')

UNMANAGED_NODE_FIELDS = (
    'id', 'hostname', 'ip_address', 'platform', 'status', 'role', 'site', 'site_id',
    'is_unmanaged', 'observation_count', 'protocols', 'connected_device_ids',
    'match_status', 'match_method', 'match_reason_code',
)


def _text(value: Any, limit: int = 500) -> str:
    return str(value or '').strip()[:limit]


def normalize_limit(value) -> int | None:
    if value in (None, ''):
        return None
    if isinstance(value, bool):
        raise ValueError(f'limit 必须是 1–{MAX_LIMIT} 的整数。')
    try:
        limit = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'limit 必须是 1–{MAX_LIMIT} 的整数。') from None
    if limit < 1 or limit > MAX_LIMIT:
        raise ValueError(f'limit 必须在 1–{MAX_LIMIT} 之间。')
    return limit


def normalize_include_stale(value) -> bool:
    if isinstance(value, bool):
        return value
    if value in (None, ''):
        return False
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _normalize_id(value, field: str) -> str | None:
    text = _text(value, MAX_ID_LENGTH + 1)
    if len(text) > MAX_ID_LENGTH:
        raise ValueError(f'{field} 不能超过 {MAX_ID_LENGTH} 个字符。')
    return text or None


def normalize_site_id(value) -> str | None:
    return _normalize_id(value, 'site_id')


def normalize_rack_id(value) -> str | None:
    return _normalize_id(value, 'rack_id')


def resolve_scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(conn, user, 'asset', 'view')


def authorized_device_ids(conn, scope) -> list[str] | None:
    if scope is not None and scope.site_ids is not None and not scope.site_ids:
        return []
    clauses: list[str] = []
    params: list[str] = []
    if scope is not None and scope.site_ids is not None:
        placeholders = ','.join('?' for _ in scope.site_ids)
        clauses.append(f's.id IN ({placeholders})')
        params.extend(str(item) for item in scope.site_ids)
    if scope is not None and scope.tenant_id:
        clauses.append("COALESCE(s.tenant_id, d.tenant_id, 'tenant-default') = ?")
        params.append(str(scope.tenant_id))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    rows = conn.execute(
        f'''SELECT d.id, d.platform, d.device_category, d.role
              FROM devices d
              LEFT JOIN physical_assets pa ON pa.id = d.asset_id
              LEFT JOIN sites s ON s.id = COALESCE(NULLIF(pa.site_id, ''), NULLIF(d.site_id, ''))
              {where}
             ORDER BY d.id''',
        tuple(params),
    ).fetchall()
    from netops.engine.services.device_classification_service import is_server_device

    result: list[str] = []
    for row in rows:
        item = dict(row)
        device_id = str(item.get('id') or '').strip()
        if device_id and not is_server_device(item):
            result.append(device_id)
    return result


def _enforce_site(conn, user, site_id: str) -> None:
    from netops.engine.services import rack_scope_service

    rack_scope_service.enforce_site(conn, user, site_id, 'view', resource_type='asset')


def _rack_device_ids(conn, user, rack_id: str, authorized_ids: list[str] | None) -> list[str]:
    from netops.engine.services import rack_scope_service

    rack = conn.execute(
        '''SELECT r.*, s.tenant_id AS site_tenant_id
             FROM racks r LEFT JOIN sites s ON s.id = r.site_id
            WHERE r.id = ? OR r.rack_code = ?
            LIMIT 1''',
        (rack_id, rack_id),
    ).fetchone()
    if not rack:
        raise LookupError('机架不存在。')
    rack_scope_service.enforce_loaded_rack(user, dict(rack), 'view')
    rows = conn.execute(
        '''SELECT DISTINCT d.id
             FROM rack_devices rd
             JOIN devices d ON d.asset_id = rd.asset_id
            WHERE rd.rack_id = ?
            ORDER BY d.id''',
        (str(rack['id']),),
    ).fetchall()
    device_ids = [str(row['id']) for row in rows if row['id']]
    if authorized_ids is not None:
        allowed = set(authorized_ids)
        device_ids = [item for item in device_ids if item in allowed]
    return device_ids


def _load_current_links(limit, site_id, device_ids, include_stale, scope):
    from netops.engine.services import topology_service

    tenant_id = (
        str(getattr(scope, 'tenant_id', '') or '') if scope is not None else ''
    ) or 'tenant-default'
    served = True
    try:
        links = list(topology_service.get_current_links(
            limit=limit,
            site_id=site_id,
            device_ids=device_ids,
            include_stale=include_stale,
        ))
        read_model = 'legacy_topology_links_aggregation'
    except Exception:  # noqa: BLE001 - 读模型不可用时回退证据图
        links = []
        read_model = 'evidence_graph_fallback'
        served = False
    if links or (device_ids is not None and not device_ids):
        return links, read_model
    try:
        from netops.engine.services.topology_graph_service import get_physical_links

        fallback = list(get_physical_links(
            tenant_id=tenant_id,
            site_id=site_id,
            limit=limit,
            include_stale=include_stale,
            device_ids=device_ids,
        ))
    except Exception:  # noqa: BLE001 - 回退失败返回已读取结果
        return links, read_model
    if not fallback:
        return links, read_model
    if served:
        return fallback, 'evidence_graph_physical_fallback'
    return fallback, read_model


def _empty_unmanaged() -> dict[str, list]:
    return {'unmanaged_nodes': [], 'unmanaged_links': [], 'resolved_links': []}


def _unmanaged_neighbors(site_id, device_ids, include_stale, rack_id):
    if rack_id or (device_ids is not None and not device_ids):
        return _empty_unmanaged()
    from netops.engine.services import topology_service

    try:
        payload = topology_service.get_unmanaged_neighbors(
            site_id=site_id,
            source_device_ids=device_ids,
            include_stale=include_stale,
        )
    except Exception:  # noqa: BLE001 - 注解层失败不影响主链路
        return _empty_unmanaged()
    if not isinstance(payload, dict):
        return _empty_unmanaged()
    return {
        'unmanaged_nodes': list(payload.get('unmanaged_nodes') or []),
        'unmanaged_links': list(payload.get('unmanaged_links') or []),
        'resolved_links': list(payload.get('resolved_links') or []),
    }


def _filter_resolved_links(links, device_ids):
    if device_ids is None:
        return [dict(link) for link in links if isinstance(link, dict)]
    allowed = {str(item) for item in device_ids}
    result = []
    for link in links:
        if not isinstance(link, dict):
            continue
        if (
            str(link.get('source_device_id') or '') in allowed
            and str(link.get('target_device_id') or '') in allowed
        ):
            result.append(dict(link))
    return result


def _project_link(link):
    if not isinstance(link, dict):
        return None
    payload: dict[str, Any] = {}
    for field in LINK_FIELDS:
        if field not in link:
            continue
        value = link.get(field)
        if field in LINK_INT_FIELDS:
            try:
                payload[field] = int(value or 0)
            except (TypeError, ValueError):
                payload[field] = 0
        elif field in LINK_LIST_FIELDS:
            payload[field] = value if isinstance(value, list) else []
        elif field in LINK_DICT_FIELDS:
            payload[field] = value if isinstance(value, dict) else {}
        elif value is None:
            payload[field] = ''
        elif isinstance(value, (str, int, float, bool)):
            payload[field] = value
        else:
            payload[field] = str(value)
    if not payload.get('id'):
        payload['id'] = payload.get('link_key') or ''
    return payload


def _project_unmanaged_node(node):
    if not isinstance(node, dict):
        return None
    payload = {}
    for field in UNMANAGED_NODE_FIELDS:
        if field not in node:
            continue
        value = node.get(field)
        if field in ('observation_count',):
            try:
                payload[field] = int(value or 0)
            except (TypeError, ValueError):
                payload[field] = 0
        elif field in ('protocols', 'connected_device_ids'):
            payload[field] = value if isinstance(value, list) else []
        elif value is None:
            payload[field] = ''
        elif isinstance(value, (str, int, float, bool)):
            payload[field] = value
        else:
            payload[field] = str(value)
    return payload


def _project_node_metadata(value):
    if not isinstance(value, dict):
        return {}
    result = {}
    for device_id, item in value.items():
        if not isinstance(item, dict):
            continue
        layout = item.get('layout_override')
        result[str(device_id)] = {
            'role_identity': _text(item.get('role_identity'), 100) or 'UNKNOWN',
            'topology_node_type': _text(item.get('topology_node_type'), 100) or 'DEVICE',
            'layout_override': layout if isinstance(layout, dict) else {},
        }
    return result


def _safe_dict_map(value):
    if not isinstance(value, dict):
        return {}
    return {str(key): dict(item) for key, item in value.items() if isinstance(item, dict)}


def list_links(conn, user, params) -> dict:
    """返回当前物理链路清单及其节点、采集状态与未管理邻居注解。"""
    query = params if hasattr(params, 'get') else {}
    limit = normalize_limit(query.get('limit'))
    site_id = normalize_site_id(query.get('site_id'))
    rack_id = normalize_rack_id(query.get('rack_id'))
    include_stale = normalize_include_stale(query.get('include_stale'))

    actor = user if isinstance(user, dict) else {}
    scope = resolve_scope(conn, actor)
    authorized_ids = authorized_device_ids(conn, scope)
    if site_id:
        _enforce_site(conn, actor, site_id)
    if rack_id:
        device_ids = _rack_device_ids(conn, actor, rack_id, authorized_ids)
    else:
        device_ids = authorized_ids

    links, read_model = _load_current_links(
        limit, site_id, device_ids, include_stale, scope,
    )
    unmanaged = _unmanaged_neighbors(site_id, device_ids, include_stale, rack_id)
    resolved_links = _filter_resolved_links(unmanaged['resolved_links'], device_ids)
    existing_keys = {
        str(link.get('link_key') or link.get('id') or '')
        for link in links if isinstance(link, dict)
    }
    for link in resolved_links:
        key = str(link.get('link_key') or link.get('id') or '')
        if key and key not in existing_keys:
            links.append(link)
            existing_keys.add(key)

    truncated = limit is not None and len(links) > limit
    if limit is not None:
        links = links[:limit]
        truncated = truncated or len(links) >= limit

    from netops.engine.services import topology_service

    managed_count = len(links)
    combined = list(links) + list(unmanaged['unmanaged_links'])
    try:
        decorated = list(topology_service.decorate_topology_link_evidence(combined))
    except Exception:  # noqa: BLE001 - 证据注解失败返回原始链路
        decorated = combined
    if len(decorated) != len(combined):
        decorated = combined
    managed_links = decorated[:managed_count]
    unmanaged_links = decorated[managed_count:]

    try:
        node_metadata = topology_service.get_topology_node_metadata(
            site_id=site_id, device_ids=device_ids,
        )
    except Exception:  # noqa: BLE001 - 注解层失败不影响主链路
        node_metadata = {}
    if device_ids is not None and isinstance(node_metadata, dict):
        allowed = {str(item) for item in device_ids}
        node_metadata = {
            key: value for key, value in node_metadata.items() if str(key) in allowed
        }
    try:
        collection_status = topology_service.get_topology_collection_status(
            device_ids=device_ids, site_id=site_id,
        )
    except Exception:  # noqa: BLE001 - 注解层失败不影响主链路
        collection_status = {}

    project = _project_link
    return {
        'links': [item for item in (project(link) for link in managed_links) if item],
        'node_metadata': _project_node_metadata(node_metadata),
        'device_collection_status': _safe_dict_map(collection_status),
        'unmanaged_nodes': [
            item for item in (
                _project_unmanaged_node(node)
                for node in unmanaged['unmanaged_nodes']
            ) if item
        ],
        'unmanaged_links': [
            item for item in (project(link) for link in unmanaged_links) if item
        ],
        'truncated': bool(truncated),
        'limit': limit,
        'graph_read_model': read_model,
    }
