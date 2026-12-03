"""IPAM 当前发现终端清单（适配层）。

引擎 ``ipam_discovery_service`` 把最近一次成功的 ARP / NDP / FDB 采集投影为
「当前终端观测」，并标注终端分类、取证新鲜度、登记状态、覆盖度与冲突。
本适配层只读：

- 按调用者 IPAM 资源范围构造可见 ``(tenant_id, site_id)`` 集合；
- 校验筛选枚举与分页参数，透传给引擎；
- 只返回白名单字段，丢弃租户标识、原始身份哈希与内部运行标识。

本层不登记地址、不校准 MAC，也不发起新的采集。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

KINDS = ('all', 'ip', 'mac')
EVIDENCE_STATUSES = ('', 'recent', 'stale', 'scope_pending', 'conflict', 'unknown')
REGISTRATION_STATUSES = ('', 'registered', 'unregistered', 'scope_pending')
NETWORK_SCOPES = ('all', 'business_vlan')
ENDPOINT_CLASSES = (
    'all', 'terminal', 'infrastructure', 'access_host', 'candidate',
)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_ID = 128
MAX_TEXT = 200
MAX_KEYWORD = 200
MAX_REASON = 160

# 列表项白名单：只暴露产品展示需要的字段。
ITEM_TEXT_FIELDS = (
    'id', 'observation_id', 'ip', 'mac', 'site_id', 'site_name',
    'vrf_id', 'vrf_name', 'vrf_context_status', 'scope_status',
    'scope_resolution', 'registration_status', 'ipam_scope_status',
    'subnet_id', 'subnet_prefix', 'suggested_subnet_id',
    'suggested_subnet_prefix', 'source_type', 'observation_source',
    'source_device_id', 'source_device_name', 'source_interface_name',
    'vlan', 'observed_at', 'evidence_status', 'timestamp_status',
    'hostname', 'hostname_source', 'coverage_status', 'coverage_reason',
    'endpoint_class', 'endpoint_class_reason', 'switch_id', 'switch_name',
    'switch_port', 'path_classification', 'path_evidence', 'ipam_address_id',
    'ipam_mac', 'observed_mac', 'last_success_at', 'last_attempt_at',
)
ITEM_BOOL_FIELDS = (
    'ip_mac_conflict', 'coverage_complete', 'mac_mismatch',
    'calibration_safe', 'virtual_gateway_mac', 'path_ambiguity',
)

# 详情里的取证行：不返回 source_run_id / source_identity_key。
OBSERVATION_TEXT_FIELDS = (
    'observation_id', 'source_type', 'observation_source',
    'source_device_id', 'source_device_name', 'interface_name', 'interface_id',
    'vlan', 'ip', 'mac', 'observed_at', 'projected_at', 'timestamp_status',
    'scope_status', 'vrf_context_status', 'coverage_status',
    'coverage_reason', 'source_version',
)
OBSERVATION_BOOL_FIELDS = ('coverage_complete',)

SUMMARY_INT_FIELDS = (
    'discovered_ip_count', 'distinct_ip_count', 'infrastructure_ip_count',
    'access_host_ip_count', 'candidate_ip_count', 'recent_ip_count',
    'mac_only_count', 'registered_count', 'unregistered_count',
    'scope_pending_count', 'conflict_count', 'path_ambiguity_count',
)
SUMMARY_TEXT_FIELDS = (
    'coverage_status', 'coverage_reason', 'source_last_success_at',
)


def _service():
    from netops.engine.services import ipam_discovery_service

    return ipam_discovery_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _bool(value: Any) -> bool:
    return bool(value)


def _row_value(row: Any, key: str, default: Any = '') -> Any:
    if row is None:
        return default
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        pass
    if isinstance(row, dict):
        return row.get(key, default)
    return default


def page_params(params) -> tuple[int, int]:
    params = _params(params)
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    try:
        page_size = int(params.get('page_size') or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def _choice(params, key, choices, label):
    value = _params(params).get(key)
    value = '' if value is None else str(value).strip().lower()
    if not value:
        # 各枚举的首项即默认值（如 kind=all、evidence_status=空）。
        return choices[0]
    if value not in choices:
        allowed = [item for item in choices if item]
        raise ValueError(f'{label} 仅支持：' + '、'.join(allowed) + '。')
    return value


def _query_text(params, *keys, limit=MAX_KEYWORD) -> str:
    params = _params(params)
    for key in keys:
        value = params.get(key)
        if value not in (None, ''):
            return _text(value, limit)
    return ''


def _visible_scopes(conn, user) -> set[tuple[str, str]] | None:
    """按 IPAM 资源范围构造可见 (tenant, site) 集合；None 表示全局可见。"""
    from netops.engine.core.rbac import authorize_resource
    from netops.engine.core.tenant_policy import DEFAULT_TENANT_ID

    user = user if isinstance(user, dict) else {}
    if user.get('role') == 'Administrator' and (
        not user.get('tenant_id')
        or user.get('role_profile') == 'System Administrator'
    ):
        return None

    candidates: set[tuple[str, str]] = set()
    candidate_sql = (
        (
            'SELECT id, tenant_id FROM sites',
            (),
            'tenant_id',
            'id',
        ),
        (
            """SELECT DISTINCT COALESCE(NULLIF(tenant_id, ''), ?) AS tenant_id,
                              COALESCE(site_id, '') AS site_id
                 FROM prefixes""",
            (DEFAULT_TENANT_ID,),
            'tenant_id',
            'site_id',
        ),
        (
            """SELECT DISTINCT COALESCE(NULLIF(s.tenant_id, ''), ?) AS tenant_id,
                              COALESCE(e.site, '') AS site_id
                 FROM network_endpoints e
                 LEFT JOIN sites s ON s.id = e.site
                WHERE e.is_active = 1""",
            (DEFAULT_TENANT_ID,),
            'tenant_id',
            'site_id',
        ),
    )
    for sql, query_params, tenant_key, site_key in candidate_sql:
        try:
            rows = conn.execute(sql, query_params).fetchall()
        except Exception:  # noqa: BLE001 - 可选候选源缺失时继续
            rows = []
        for row in rows or []:
            candidates.add((
                str(_row_value(row, tenant_key) or DEFAULT_TENANT_ID),
                str(_row_value(row, site_key) or ''),
            ))
    if not candidates:
        candidates.add((DEFAULT_TENANT_ID, ''))
    return {
        scope for scope in candidates
        if authorize_resource(
            user, 'ip_address', 'view',
            tenant_id=scope[0] or None, site_id=scope[1] or None,
        )
    }


def _project_item(item) -> dict[str, Any]:
    source = item if isinstance(item, dict) else {}
    record = {
        field: _text(source.get(field)) for field in ITEM_TEXT_FIELDS
    }
    for field in ITEM_BOOL_FIELDS:
        record[field] = _bool(source.get(field))
    return record


def _project_observation(item) -> dict[str, Any]:
    source = item if isinstance(item, dict) else {}
    record = {
        field: _text(source.get(field)) for field in OBSERVATION_TEXT_FIELDS
    }
    for field in OBSERVATION_BOOL_FIELDS:
        record[field] = _bool(source.get(field))
    return record


def _project_options(items) -> list[dict[str, str]]:
    options = []
    for item in items if isinstance(items, (list, tuple)) else []:
        source = item if isinstance(item, dict) else {}
        option_id = _text(source.get('id'), MAX_ID)
        if not option_id:
            continue
        options.append({
            'id': option_id,
            'name': _text(source.get('name') or option_id),
        })
    return options


def _project_summary(summary) -> dict[str, Any]:
    source = summary if isinstance(summary, dict) else {}
    record = {field: _int(source.get(field)) for field in SUMMARY_INT_FIELDS}
    for field in SUMMARY_TEXT_FIELDS:
        record[field] = _text(source.get(field), MAX_REASON)
    return record


def _generated_at() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_endpoints(conn, user, params=None) -> dict[str, Any]:
    """分页返回当前发现终端清单与取证汇总。"""
    params = _params(params)
    page, page_size = page_params(params)
    kind = _choice(params, 'kind', KINDS, 'kind')
    evidence_status = _choice(
        params, 'evidence_status', EVIDENCE_STATUSES, 'evidence_status',
    )
    registration_status = _choice(
        params, 'registration_status', REGISTRATION_STATUSES,
        'registration_status',
    )
    network_scope = _choice(
        params, 'network_scope', NETWORK_SCOPES, 'network_scope',
    )
    endpoint_class = _choice(
        params, 'endpoint_class', ENDPOINT_CLASSES, 'endpoint_class',
    )
    site_id = _query_text(params, 'site_id', limit=MAX_ID)
    vrf_id = _query_text(params, 'vrf_id', limit=MAX_ID)
    device_id = _query_text(params, 'device_id', limit=MAX_ID)
    keyword = _query_text(params, 'q', 'keyword')

    visible = _visible_scopes(conn, user)
    if site_id and visible is not None and not any(
        site == site_id for _tenant, site in visible
    ):
        raise LookupError('发现证据不存在。')

    payload = _service().list_current_discovered_endpoints(
        site_id=site_id,
        vrf_id=vrf_id,
        device_id=device_id,
        q=keyword,
        kind=kind,
        evidence_status=evidence_status,
        registration_status=registration_status,
        network_scope=network_scope,
        endpoint_class=endpoint_class,
        page=page,
        page_size=page_size,
        visible_scopes=visible,
    ) or {}

    return {
        'items': [
            _project_item(item) for item in (payload.get('items') or [])
        ],
        'total': _int(payload.get('total')),
        'page': _int(payload.get('page'), page),
        'page_size': _int(payload.get('page_size'), page_size),
        'has_more': bool(payload.get('has_more')),
        'summary': _project_summary(payload.get('summary')),
        'sites': _project_options(payload.get('sites')),
        'vrfs': _project_options(payload.get('vrfs')),
        'devices': _project_options(payload.get('devices')),
        'network_scope': _text(payload.get('network_scope'), 40)
        or network_scope,
        'scope_limited': visible is not None,
        'generated_at': _generated_at(),
    }


def get_endpoint(conn, user, observation_id) -> dict[str, Any]:
    """返回单条当前发现终端及其取证行；不可见或不存在时抛 ``LookupError``。"""
    oid = _text(observation_id, MAX_ID)
    if not oid:
        raise ValueError('observation_id 不能为空。')
    visible = _visible_scopes(conn, user)
    item = _service().get_current_discovered_endpoint(
        oid, visible_scopes=visible,
    )
    if not item:
        raise LookupError('发现证据不存在。')
    item_scope = (
        str(item.get('tenant_id') or ''), str(item.get('site_id') or ''),
    )
    if visible is not None and item_scope not in visible:
        raise LookupError('发现证据不存在。')

    record = _project_item(item)
    record['source_evidence_count'] = _int(
        item.get('source_evidence_count'), 1,
    )
    record['observations'] = [
        _project_observation(row)
        for row in (item.get('observations') or [])
    ]
    return record
