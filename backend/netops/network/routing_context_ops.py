"""IPAM 路由上下文映射与候选确认（适配层）。

对齐引擎 ``ipam_routing_context_service``：候选汇总来自最新 ARP/ND 与接口
地址快照，映射记录保存在 ``ipam_device_routing_contexts``。本层只做：

- 参数收敛与中文校验；
- 按设备租户/站点执行 ``enforce_resource_scope(prefix, ...)``，
  列表逐行按 ``authorize_resource`` 过滤；
- 创建/更新的重复映射与版本冲突统一翻译为 409；
- 白名单投影，不返回租户标识、内部审计字段与原始表行。
"""
from __future__ import annotations

from typing import Any

from netops.core.views import NetopsConflict

TENANT_ID = 'tenant-default'
CONTEXT_SOURCES = ('cli', 'snmp')
CONTEXT_TYPES = ('vrf', 'global')
STATUSES = ('active', 'disabled')
MAX_ID = 128
MAX_TEXT = 200

MAPPING_FIELDS = (
    'id',
    'device_id',
    'device_name',
    'context_source',
    'context_type',
    'local_context_key',
    'local_context_name',
    'address_space_id',
    'address_space_name',
    'address_space_kind',
    'vrf_id',
    'status',
    'revision',
    'last_verified_at',
    'created_at',
    'updated_at',
)
CANDIDATE_FIELDS = (
    'device_id',
    'device_name',
    'context_source',
    'context_type',
    'local_context_key',
    'local_context_name',
    'observation_count',
    'last_observed_at',
    'coverage_status',
    'can_confirm',
    'mapping_status',
    'mapping_id',
    'mapping_revision',
    'address_space_id',
    'address_space_name',
    'address_space_kind',
)
CONFLICT_MESSAGES = (
    ('a mapping already exists', '该设备本地上下文已有映射，请刷新后编辑。'),
    ('revision is stale', '映射版本已变化，请刷新后重试。'),
    ('not found in this security tenant', '设备或映射不存在。'),
    ('status must be active or disabled', '状态只接受 active 或 disabled。'),
)


def _service():
    from netops.engine.services import ipam_routing_context_service

    return ipam_routing_context_service


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _require(value: Any, label: str, limit: int = MAX_ID) -> str:
    text = _text(value, limit)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _choice(value: Any, label: str, choices, default: str) -> str:
    text = _text(value, 40).lower() or default
    if text not in choices:
        raise ValueError(f'{label}只接受 ' + '、'.join(choices) + '。')
    return text


def _scope_of(item) -> dict[str, Any]:
    item = _row(item)
    return {
        'tenant_id': str(item.get('_security_tenant_id') or TENANT_ID),
        'site_id': item.get('_site_id'),
    }


def _enforce(user, action: str, scope) -> None:
    from netops.engine.core.rbac import enforce_resource_scope

    enforce_resource_scope(
        user if isinstance(user, dict) else {},
        'prefix',
        action,
        tenant_id=scope.get('tenant_id') or TENANT_ID,
        site_id=scope.get('site_id'),
    )


def _visible(user, item) -> bool:
    from netops.engine.core.rbac import authorize_resource

    scope = _scope_of(item)
    return authorize_resource(
        user if isinstance(user, dict) else {},
        'prefix',
        'view',
        tenant_id=scope['tenant_id'],
        site_id=scope['site_id'],
    )


def _conflict(exc) -> NetopsConflict:
    message = str(exc or '').strip().lower()
    for marker, chinese in CONFLICT_MESSAGES:
        if marker in message:
            return NetopsConflict(chinese)
    return NetopsConflict('路由上下文保存失败，请检查设备与地址空间。')


def _mapping(item) -> dict[str, Any]:
    item = _row(item)
    payload = {key: item.get(key) for key in MAPPING_FIELDS}
    payload['id'] = _text(payload.get('id'), MAX_ID)
    payload['device_id'] = _text(payload.get('device_id'), MAX_ID)
    payload['address_space_id'] = _text(payload.get('address_space_id'), MAX_ID)
    payload['revision'] = _int(payload.get('revision'), 1)
    payload['status'] = _text(payload.get('status'), 20) or 'active'
    return payload


def _candidate(item) -> dict[str, Any]:
    item = _row(item)
    payload = {key: item.get(key) for key in CANDIDATE_FIELDS}
    payload['device_id'] = _text(payload.get('device_id'), MAX_ID)
    payload['observation_count'] = _int(payload.get('observation_count'))
    payload['can_confirm'] = bool(payload.get('can_confirm'))
    sources = item.get('sources')
    payload['sources'] = [
        _text(source, 40) for source in sources or [] if _text(source, 40)
    ] if isinstance(sources, (list, tuple)) else []
    if payload.get('mapping_revision') is not None:
        payload['mapping_revision'] = _int(payload.get('mapping_revision'), 1)
    return payload


def _device_scope(device_id: str) -> dict[str, Any]:
    scope = _service().get_routing_context_device_scope(device_id)
    if not scope:
        raise LookupError('设备不存在。')
    return scope


def _context_scope(context_id: str) -> dict[str, Any]:
    scope = _service().get_routing_context_scope(context_id)
    if not scope:
        raise LookupError('路由上下文映射不存在。')
    return scope


def list_contexts(user, params=None) -> dict[str, Any]:
    """列出映射；带 device_id 时先校验设备与站点范围。"""
    params = params if hasattr(params, 'get') else {}
    device_id = _text(params.get('device_id'), MAX_ID)
    if device_id:
        _enforce(user, 'view', _device_scope(device_id))
    rows = _service().list_device_routing_contexts(
        device_id=device_id or None,
        security_tenant_id=TENANT_ID,
    )
    items = [
        _mapping(row) for row in rows or [] if _visible(user, row)
    ]
    return {'items': items, 'total': len(items)}


def candidates(user, params=None) -> dict[str, Any]:
    """按设备聚合候选路由上下文；device_id 必填。"""
    params = params if hasattr(params, 'get') else {}
    device_id = _require(params.get('device_id'), '设备 ID')
    _enforce(user, 'view', _device_scope(device_id))
    rows = _service().list_device_routing_context_candidates(
        device_id=device_id,
        security_tenant_id=TENANT_ID,
    )
    items = [_candidate(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def create(user, payload=None) -> dict[str, Any]:
    """把设备本地上下文确认到地址空间；重复映射返回 409。"""
    data = payload if isinstance(payload, dict) else {}
    device_id = _require(data.get('device_id'), '设备 ID')
    context_source = _choice(
        data.get('context_source'), '上下文来源', CONTEXT_SOURCES, 'cli',
    )
    context_type = _choice(
        data.get('context_type'), '上下文类型', CONTEXT_TYPES, 'vrf',
    )
    local_context_key = _require(data.get('local_context_key'), '本地上下文')
    local_context_name = _text(data.get('local_context_name'), MAX_TEXT)
    address_space_id = _require(data.get('address_space_id'), '地址空间')
    _enforce(user, 'create', _device_scope(device_id))
    try:
        result = _service().create_device_routing_context(
            device_id=device_id,
            context_source=context_source,
            context_type=context_type,
            local_context_key=local_context_key,
            local_context_name=local_context_name,
            address_space_id=address_space_id,
            security_tenant_id=TENANT_ID,
        )
    except ValueError as exc:
        raise _conflict(exc) from exc
    return _mapping(result)


def update(user, context_id, payload=None) -> dict[str, Any]:
    """按 expected_revision 更新地址空间/显示名称/状态。"""
    context_id = _require(context_id, '映射 ID')
    data = payload if isinstance(payload, dict) else {}
    raw_revision = data.get('expected_revision')
    if isinstance(raw_revision, bool):
        raise ValueError('expected_revision 必须是正整数。')
    try:
        expected_revision = int(raw_revision)
    except (TypeError, ValueError):
        raise ValueError('expected_revision 必须是正整数。') from None
    if expected_revision < 1:
        raise ValueError('expected_revision 必须是正整数。')

    updates: dict[str, Any] = {}
    if 'address_space_id' in data:
        updates['address_space_id'] = _require(
            data.get('address_space_id'), '地址空间',
        )
    if 'local_context_name' in data:
        updates['local_context_name'] = _text(
            data.get('local_context_name'), MAX_TEXT,
        )
    if 'status' in data:
        updates['status'] = _choice(
            data.get('status'), '状态', STATUSES, 'active',
        )
    if not updates:
        raise ValueError('至少需要提交一个可更新字段。')

    _enforce(user, 'update', _context_scope(context_id))
    try:
        result = _service().update_device_routing_context(
            context_id,
            expected_revision=expected_revision,
            security_tenant_id=TENANT_ID,
            address_space_id=updates.get('address_space_id'),
            local_context_name=updates.get('local_context_name'),
            status=updates.get('status'),
            update_local_context_name='local_context_name' in updates,
            update_status='status' in updates,
        )
    except ValueError as exc:
        raise _conflict(exc) from exc
    if not result:
        raise LookupError('路由上下文映射不存在。')
    return _mapping(result)
