"""FHRP/Anycast 冗余组：列表、详情、组维护、成员与虚拟 IP 关联。

引擎 `ipam_fhrp_group_service` 负责修订号并发控制、幂等写入与审计；
这里做参数校验、租户/地址空间校验、字段裁剪与中文错误收敛。
"""
from __future__ import annotations

from typing import Any

DEFAULT_TENANT = 'tenant-default'
GROUP_TYPES = {'fhrp', 'anycast'}
PROTOCOLS = {'hsrp', 'vrrp', 'anycast'}
STATUSES = {'active', 'disabled'}
MAX_QUERY = 200
MAX_PAGE_SIZE = 100

_GROUP_FIELDS = (
    'id', 'security_tenant_id', 'address_space_id', 'address_space_name',
    'group_type', 'protocol', 'group_id', 'address_family', 'display_name',
    'status', 'revision', 'created_at', 'updated_at',
)
_MEMBER_FIELDS = (
    'id', 'group_id', 'device_id', 'device_name', 'interface_id',
    'interface_name', 'normalized_interface_name', 'role', 'priority',
    'status', 'revision', 'created_at', 'updated_at',
)
_VIP_FIELDS = (
    'vip_id', 'address', 'vip_type', 'status', 'address_space_id',
    'tenant_id', 'prefix_id', 'revision', 'linked_at',
)


def _service():
    from netops.engine.services import ipam_fhrp_group_service

    return ipam_fhrp_group_service


def _clean(value: Any, limit: int = 200) -> str:
    return str(value or '').strip()[:limit]


def _required(value: Any, label: str, limit: int = 200) -> str:
    text = _clean(value, limit)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _revision(data: dict[str, Any]) -> int:
    raw = data.get('expected_revision')
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if value < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    return value


def _assert_protocol(group_type: str, protocol: str) -> None:
    if group_type not in GROUP_TYPES:
        raise ValueError('组类型只接受 fhrp 或 anycast。')
    if protocol not in PROTOCOLS:
        raise ValueError('协议只接受 hsrp、vrrp 或 anycast。')
    if group_type == 'fhrp' and protocol not in {'hsrp', 'vrrp'}:
        raise ValueError('FHRP 组必须使用 HSRP 或 VRRP 协议。')
    if group_type == 'anycast' and protocol != 'anycast':
        raise ValueError('Anycast 组必须使用 anycast 协议。')


def _group_fields(data: dict[str, Any], *, partial: bool = False) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if not partial or 'group_type' in data:
        group_type = _clean(data.get('group_type'), 32).lower()
        if not group_type:
            raise ValueError('组类型不能为空。')
        if group_type not in GROUP_TYPES:
            raise ValueError('组类型只接受 fhrp 或 anycast。')
        fields['group_type'] = group_type
    if not partial or 'protocol' in data:
        protocol = _clean(data.get('protocol'), 32).lower()
        if not protocol:
            raise ValueError('协议不能为空。')
        if protocol not in PROTOCOLS:
            raise ValueError('协议只接受 hsrp、vrrp 或 anycast。')
        fields['protocol'] = protocol
    if not partial or 'group_id' in data:
        fields['group_id'] = _required(data.get('group_id'), '组号', 100)
    if not partial or 'address_family' in data:
        try:
            family = int(data.get('address_family'))
        except (TypeError, ValueError) as exc:
            raise ValueError('地址族只接受 4 或 6。') from exc
        if family not in {4, 6}:
            raise ValueError('地址族只接受 4 或 6。')
        fields['address_family'] = family
    if 'display_name' in data:
        fields['display_name'] = _clean(data.get('display_name'))
    if 'status' in data:
        status = _clean(data.get('status'), 32).lower() or 'active'
        if status not in STATUSES:
            raise ValueError('状态只接受 active 或 disabled。')
        fields['status'] = status
    if partial and not fields:
        raise ValueError('请至少提供一个要更新的字段。')
    if 'group_type' in fields and 'protocol' in fields:
        _assert_protocol(fields['group_type'], fields['protocol'])
    return fields


def _translate_error(exc: ValueError) -> Exception:
    text = str(exc)
    lowered = text.lower()
    if 'revision' in lowered or 'stale' in lowered:
        return FileExistsError('冗余组已被其他操作修改，请刷新后重试。')
    if 'already exists' in lowered:
        return FileExistsError('同一地址空间内已存在相同协议与组号的冗余组。')
    if 'same address space' in lowered:
        return FileExistsError('虚拟 IP 与冗余组必须属于同一地址空间。')
    if 'cannot delete' in lowered:
        return FileExistsError('冗余组仍有成员、虚拟 IP 或其他引用，需先移除后再删除。')
    if 'interface' in lowered:
        return ValueError('设备接口不存在或不属于该设备。')
    if 'device' in lowered:
        return ValueError('设备不存在或不属于该安全租户。')
    if 'vip' in lowered and 'not found' in lowered:
        return ValueError('虚拟 IP 不存在。')
    if 'already linked' in lowered:
        return FileExistsError('该虚拟 IP 已关联其他冗余组。')
    if 'priority' in lowered:
        return ValueError('优先级必须在 0 到 255 之间。')
    if 'status' in lowered:
        return ValueError('状态只接受 active 或 disabled。')
    return ValueError('冗余组操作参数不合法，请检查后重试。')


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise _translate_error(exc) from exc


def _group_scope(group_id: str) -> tuple[str, dict[str, Any]]:
    normalized_id = _required(group_id, '冗余组 ID', 128)
    scope = _service().get_fhrp_group_scope(normalized_id)
    if not scope:
        raise LookupError('冗余组不存在。')
    return normalized_id, scope


def _group_tenant(scope: dict[str, Any]) -> str:
    return _clean(scope.get('security_tenant_id'), 64) or DEFAULT_TENANT


def _group_item(group: dict[str, Any]) -> dict[str, Any]:
    item = {}
    for field in _GROUP_FIELDS:
        value = group.get(field)
        if field in {'revision'}:
            value = int(value or 1)
        elif field == 'address_family':
            value = int(value or 4)
        elif field in {'created_at', 'updated_at'}:
            value = str(value or '')
        item[field] = value
    return item


def _group_detail(group: dict[str, Any]) -> dict[str, Any]:
    payload = _group_item(group)
    payload['members'] = [
        {
            field: (
                int(member.get(field) or 0)
                if field == 'revision'
                else str(member.get(field) or '')
                if field in {'created_at', 'updated_at'}
                else member.get(field)
            )
            for field in _MEMBER_FIELDS
            if field in member
        }
        for member in group.get('members') or []
        if isinstance(member, dict)
    ]
    payload['vips'] = [
        {
            field: (
                int(vip.get(field) or 0)
                if field == 'revision'
                else str(vip.get(field) or '')
                if field == 'linked_at'
                else vip.get(field)
            )
            for field in _VIP_FIELDS
            if field in vip
        }
        for vip in group.get('vips') or []
        if isinstance(vip, dict)
    ]
    return payload


def list_groups(
    *,
    security_tenant_id: str | None = None,
    address_space_id: str | None = None,
    q: str = '',
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    tenant = _clean(security_tenant_id, 64) or DEFAULT_TENANT
    space = _clean(address_space_id, 128) or None
    keyword = _clean(q, MAX_QUERY)
    safe_page = max(int(page or 1), 1)
    safe_size = min(max(int(page_size or 20), 1), MAX_PAGE_SIZE)
    result = _call(
        _service().list_fhrp_groups,
        security_tenant_id=tenant,
        address_space_id=space,
        q=keyword,
        page=safe_page,
        page_size=safe_size,
    ) or {}
    return {
        'items': [_group_item(item) for item in result.get('items') or []],
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or safe_page),
        'page_size': int(result.get('page_size') or safe_size),
        'total_pages': int(result.get('total_pages') or 1),
    }


def get_group(group_id: str) -> dict[str, Any]:
    normalized_id, _scope = _group_scope(group_id)
    group = _call(_service().get_fhrp_group, normalized_id)
    if not group:
        raise LookupError('冗余组不存在。')
    return _group_detail(group)


def create_group(
    data: dict[str, Any], actor: str, user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    fields = _group_fields(data, partial=False)
    address_space_id = _required(data.get('address_space_id'), '地址空间', 128)
    tenant = _clean(data.get('tenant_id'), 64) or DEFAULT_TENANT
    _assert_protocol(fields['group_type'], fields['protocol'])
    result = _call(
        _service().create_fhrp_group,
        address_space_id=address_space_id,
        security_tenant_id=tenant,
        group_type=fields['group_type'],
        protocol=fields['protocol'],
        group_id=fields['group_id'],
        address_family=fields['address_family'],
        display_name=fields.get('display_name', ''),
        status=fields.get('status', 'active'),
        idempotency_key=_clean(data.get('idempotency_key'), 200) or None,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组创建失败。')
    return _group_detail(result)


def update_group(
    group_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id, scope = _group_scope(group_id)
    expected_revision = _revision(data)
    fields = _group_fields(data, partial=True)
    tenant = _group_tenant(scope)
    result = _call(
        _service().update_fhrp_group,
        normalized_id,
        security_tenant_id=tenant,
        expected_revision=expected_revision,
        idempotency_key=_clean(data.get('idempotency_key'), 200) or None,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
        **fields,
    )
    if not result:
        raise LookupError('冗余组不存在。')
    return _group_detail(result)


def vip_candidates(group_id: str, q: str = '') -> dict[str, Any]:
    """返回同地址空间内可挂接的虚拟 IP，供页面选择。"""
    _normalized_id, scope = _group_scope(group_id)
    space_id = _clean(scope.get('address_space_id'), 128)
    from netops.engine.services import ipam_service

    rows = _call(ipam_service.list_vips, q=_clean(q, MAX_QUERY), page=None) or []
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if _clean(row.get('address_space_id'), 128) != space_id:
            continue
        if _clean(row.get('status'), 32).lower() in {'released', 'deleted'}:
            continue
        items.append({
            'id': row.get('id'),
            'address': row.get('address'),
            'vip_type': row.get('vip_type'),
            'status': row.get('status'),
            'prefix_id': row.get('prefix_id'),
            'description': row.get('description') or '',
        })
    return {
        'address_space_id': space_id,
        'items': items[:200],
        'total': len(items),
        'truncated': len(items) > 200,
    }


def delete_group(
    group_id: str, expected_revision: int, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        revision = int(expected_revision)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if revision < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    normalized_id, scope = _group_scope(group_id)
    result = _call(
        _service().delete_fhrp_group,
        normalized_id,
        security_tenant_id=_group_tenant(scope),
        expected_revision=revision,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组不存在。')
    return result


def add_member(
    group_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id, scope = _group_scope(group_id)
    tenant = _group_tenant(scope)
    expected_revision = _revision(data)
    device_id = _required(data.get('device_id'), '设备 ID', 128)
    interface_name = _required(data.get('interface_name'), '接口名称', 200)
    device_scope = _service().get_fhrp_device_scope(device_id)
    if not device_scope or _clean(device_scope.get('tenant_id'), 64) != tenant:
        raise LookupError('设备不存在或不属于该安全租户。')
    role = _clean(data.get('role'), 80) or None
    priority = data.get('priority')
    if priority is not None and str(priority).strip() != '':
        try:
            priority = int(priority)
        except (TypeError, ValueError) as exc:
            raise ValueError('优先级必须是整数。') from exc
        if priority < 0 or priority > 255:
            raise ValueError('优先级必须在 0 到 255 之间。')
    else:
        priority = None
    status_value = _clean(data.get('status'), 32).lower() or 'active'
    if status_value not in STATUSES:
        raise ValueError('状态只接受 active 或 disabled。')
    result = _call(
        _service().add_fhrp_group_member,
        normalized_id,
        security_tenant_id=tenant,
        expected_revision=expected_revision,
        device_id=device_id,
        interface_name=interface_name,
        interface_id=_clean(data.get('interface_id'), 128) or None,
        role=role,
        priority=priority,
        status=status_value,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组不存在。')
    return result


def remove_member(
    group_id: str, member_id: str, expected_revision: int, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        revision = int(expected_revision)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if revision < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    normalized_id, scope = _group_scope(group_id)
    normalized_member = _required(member_id, '成员 ID', 128)
    result = _call(
        _service().remove_fhrp_group_member,
        normalized_id,
        normalized_member,
        security_tenant_id=_group_tenant(scope),
        expected_revision=revision,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组成员不存在。')
    return result


def attach_vip(
    group_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id, scope = _group_scope(group_id)
    tenant = _group_tenant(scope)
    expected_revision = _revision(data)
    vip_id = _required(data.get('vip_id'), '虚拟 IP', 128)
    vip_scope = _service().get_fhrp_vip_scope(vip_id)
    if not vip_scope or _clean(vip_scope.get('tenant_id'), 64) != tenant:
        raise LookupError('虚拟 IP 不存在或不属于该安全租户。')
    if _clean(vip_scope.get('address_space_id'), 128) != _clean(
        scope.get('address_space_id'), 128,
    ):
        raise FileExistsError('虚拟 IP 与冗余组必须属于同一地址空间。')
    result = _call(
        _service().attach_fhrp_group_vip,
        normalized_id,
        security_tenant_id=tenant,
        expected_revision=expected_revision,
        vip_id=vip_id,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组不存在。')
    return result


def detach_vip(
    group_id: str, vip_id: str, expected_revision: int, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        revision = int(expected_revision)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if revision < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    normalized_id, scope = _group_scope(group_id)
    normalized_vip = _required(vip_id, '虚拟 IP', 128)
    result = _call(
        _service().detach_fhrp_group_vip,
        normalized_id,
        normalized_vip,
        security_tenant_id=_group_tenant(scope),
        expected_revision=revision,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('冗余组与虚拟 IP 的关联不存在。')
    return result