"""IPAM 地址池与 DHCP 租约读写（适配层）。

引擎 ``ipam_service`` 负责范围归属、租户、地址空间一致性、修订号与
审计落库；本适配层只做：

- 把调用者的资源范围收敛为可见前缀集合，再据此限定地址池与租约；
- 字段校验与中文错误收敛（修订号过期、范围重叠等映射为 409）；
- 输出字段白名单与长度截断。

不返回引擎原始异常、租户内部标识、凭据或设备地址。
"""
from __future__ import annotations

import ipaddress
from typing import Any

MAX_PAGE_SIZE = 100
MAX_TEXT = 200
MAX_DESCRIPTION = 500
MAX_ITEMS = 200

MANAGEMENT_MODES = ('local_static', 'reserved', 'external_dhcp', 'external_other')
POOL_STATUSES = ('active', 'inactive', 'reserved', 'deprecated')
LEASE_STATES = ('active', 'expired', 'released', 'revoked', 'inactive')

_POOL_FIELDS = (
    'id', 'name', 'prefix_id', 'prefix', 'address_space_id', 'address_space_name',
    'start_ip', 'end_ip', 'description', 'status', 'management_mode',
    'allocation_allowed', 'mark_populated', 'mark_utilized', 'policy_pending',
    'total_ips', 'used_ips', 'utilization', 'revision', 'created_at', 'updated_at',
)

_LEASE_FIELDS = (
    'id', 'address', 'address_space_id', 'address_space_name', 'pool_id',
    'pool_name', 'pool_prefix', 'mac_address', 'hostname', 'dhcp_server',
    'lease_state', 'source_lease_state', 'effective_state', 'is_expired',
    'scope_status', 'scope_pending', 'blocks_local_allocation',
    'lease_start', 'lease_end', 'revision', 'created_at', 'updated_at',
)


def _service():
    from netops.engine.services import ipam_service

    return ipam_service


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


def _required(value: Any, label: str, limit: int = MAX_TEXT) -> str:
    text = _clean(value, limit)
    if not text:
        raise ValueError(f'{label}不能为空。')
    return text


def _as_bool(value: Any, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    text = str(value or '').strip().lower()
    if text in {'1', 'true', 'yes', 'on'}:
        return True
    if text in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError(f'{label}必须是布尔值。')


def _revision(data: dict[str, Any], *, required: bool = True) -> int | None:
    raw = data.get('expected_revision')
    if raw in (None, ''):
        if required:
            raise ValueError('expected_revision 不能为空。')
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if value < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    return value


def _host_address(value: Any, label: str) -> str:
    text = _clean(value, 128)
    if not text:
        raise ValueError(f'{label}不能为空。')
    if '/' in text:
        raise ValueError(f'{label}不能带掩码前缀。')
    try:
        return str(ipaddress.ip_address(text))
    except ValueError as exc:
        raise ValueError(f'{label}不合法。') from exc


def _mac(value: Any) -> str:
    raw = _clean(value, 64)
    if not raw:
        raise ValueError('MAC 地址不能为空。')
    digits = ''.join(ch for ch in raw.lower() if ch in '0123456789abcdef')
    if len(digits) != 12:
        raise ValueError('MAC 地址必须是 12 位十六进制，支持 aa:bb:cc:dd:ee:ff 与 aabb.ccdd.eeff。')
    return ':'.join(digits[index:index + 2] for index in range(0, 12, 2))


def _enum(value: Any, allowed, label: str, default: str = '') -> str:
    text = _clean(value, 32).lower() or default
    if text not in allowed:
        raise ValueError(f'{label}只接受 { "、".join(allowed) }。')
    return text


def _translate_pool_error(exc: ValueError) -> Exception:
    text = str(exc)
    lowered = text.lower()
    if 'stale' in lowered or 'changed during' in lowered:
        return FileExistsError('地址池已被其他操作修改，请刷新后重试。')
    if 'assigned ip addresses' in lowered:
        return FileExistsError('地址池仍有显式绑定的 IP 地址，请先解除绑定再删除。')
    if 'overlap' in lowered:
        return FileExistsError('地址池范围与该地址空间内的现有地址池重叠。')
    if 'does not exist' in lowered:
        return LookupError('所选前缀或地址池不存在。')
    if 'address space' in lowered:
        return ValueError('地址池必须归属已解析地址空间的前缀。')
    if 'tenant' in lowered:
        return FileExistsError('地址池租户与其父前缀不一致。')
    if 'outside' in lowered or 'inside' in lowered:
        return ValueError('地址池起止地址必须位于所选前缀内，且起始地址不能大于结束地址。')
    if 'management_mode' in lowered or 'allocation' in lowered:
        return ValueError('地址池管理方式与本地分配策略不匹配。')
    return ValueError('地址池操作参数不合法，请检查后重试。')


def _translate_lease_error(exc: ValueError) -> Exception:
    text = str(exc)
    lowered = text.lower()
    if 'stale' in lowered or 'changed during' in lowered:
        return FileExistsError('DHCP 租约已被其他操作修改，请刷新后重试。')
    if 'already used' in lowered or 'already bound' in lowered:
        return FileExistsError('该 DHCP 来源标识已被其他租约占用。')
    if 'outside the selected' in lowered:
        return ValueError('租约地址不在所选地址池范围内。')
    if 'external_dhcp' in lowered:
        return ValueError('DHCP 租约只能关联 external_dhcp 类型的地址池。')
    if 'not active' in lowered:
        return ValueError('所选地址池未启用。')
    if 'policy is pending' in lowered:
        return ValueError('所选地址池的归属策略待确认，暂时不能登记租约。')
    if 'tenant' in lowered:
        return FileExistsError('租约租户与所选地址池不一致。')
    if 'not found' in lowered or 'does not exist' in lowered:
        return LookupError('所选地址池或租约不存在。')
    return ValueError('DHCP 租约操作参数不合法，请检查后重试。')


def _call(function, translator, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise translator(exc) from exc


def resolve_visible_prefix_ids(conn, user) -> list[str] | None:
    """按调用者资源范围解析可见前缀集合。

    返回 ``None`` 表示不受站点范围限制（管理员或未配置范围行的旧账号），
    返回列表表示受限，空列表代表该账号在当前范围内看不到任何前缀。
    """
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    scope = allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')
    if scope.site_ids is None and scope.device_group_ids is None:
        return None

    clauses: list[str] = []
    params: list[str] = []
    if scope.site_ids:
        placeholders = ','.join('?' for _ in scope.site_ids)
        clauses.append(f"NULLIF(p.site_id, '') IN ({placeholders})")
        params.extend(scope.site_ids)
    elif scope.device_group_ids:
        # 设备组授权无法映射到前缀，按失败关闭处理。
        return []
    else:
        return []
    if scope.tenant_id:
        clauses.append('p.tenant_id = ?')
        params.append(scope.tenant_id)
    sql = 'SELECT p.id FROM prefixes p WHERE ' + ' AND '.join(clauses)
    rows = conn.execute(sql, tuple(params)).fetchall()
    visible = {str(_row_get(row, 'id') or '').strip() for row in rows or []}
    visible.discard('')
    return sorted(visible)


def _assert_prefix_visible(prefix_id: str, visible_ids: list[str] | None) -> None:
    if visible_ids is None:
        return
    if prefix_id not in visible_ids:
        raise PermissionError('当前账号没有该前缀的地址池权限。')


def _pool_prefix_id(conn, pool_id: str) -> str:
    row = conn.execute(
        'SELECT prefix_id FROM ipam_pools WHERE id = ?', (pool_id,),
    ).fetchone()
    if row is None:
        raise LookupError('地址池不存在。')
    prefix_id = str(_row_get(row, 'prefix_id') or '').strip()
    if not prefix_id:
        raise LookupError('地址池不存在。')
    return prefix_id


def _assert_pool_visible(conn, pool_id: str, visible_ids: list[str] | None) -> str:
    prefix_id = _pool_prefix_id(conn, pool_id)
    _assert_prefix_visible(prefix_id, visible_ids)
    return prefix_id


def _lease_scope(conn, lease_id: str) -> tuple[str, str]:
    row = conn.execute(
        '''SELECT lease.pool_id, pool.prefix_id
             FROM ipam_dhcp_leases lease
             LEFT JOIN ipam_pools pool ON pool.id = lease.pool_id
            WHERE lease.id = ?''',
        (lease_id,),
    ).fetchone()
    if row is None:
        raise LookupError('DHCP 租约不存在。')
    return (
        str(_row_get(row, 'pool_id') or '').strip(),
        str(_row_get(row, 'prefix_id') or '').strip(),
    )


def _assert_lease_visible(conn, lease_id: str, visible_ids: list[str] | None) -> None:
    pool_id, prefix_id = _lease_scope(conn, lease_id)
    if not pool_id:
        # 未绑定地址池的历史租约没有站点可判定，只对不受限账号开放。
        if visible_ids is not None:
            raise PermissionError('当前账号没有该 DHCP 租约的权限。')
        return
    _assert_prefix_visible(prefix_id, visible_ids)


def _visible_pool_ids(conn, visible_ids: list[str] | None) -> list[str] | None:
    if visible_ids is None:
        return None
    if not visible_ids:
        return []
    placeholders = ','.join('?' for _ in visible_ids)
    rows = conn.execute(
        f'SELECT id FROM ipam_pools WHERE prefix_id IN ({placeholders}) ORDER BY id',
        tuple(visible_ids),
    ).fetchall()
    return sorted({
        str(_row_get(row, 'id') or '').strip()
        for row in rows or []
        if str(_row_get(row, 'id') or '').strip()
    })


def _pool_item(row: dict[str, Any]) -> dict[str, Any]:
    item: dict[str, Any] = {}
    for field in _POOL_FIELDS:
        value = row.get(field)
        if field in {'revision', 'total_ips', 'used_ips'}:
            value = int(value or 0)
        elif field == 'utilization':
            try:
                value = round(float(value or 0), 1)
            except (TypeError, ValueError):
                value = 0.0
        elif field in {'allocation_allowed', 'mark_populated', 'mark_utilized', 'policy_pending'}:
            value = bool(value)
        elif field in {'created_at', 'updated_at', 'description', 'status', 'management_mode'}:
            value = str(value or '')
        item[field] = value
    return item


def _lease_item(row: dict[str, Any]) -> dict[str, Any]:
    item: dict[str, Any] = {}
    for field in _LEASE_FIELDS:
        value = row.get(field)
        if field == 'revision':
            value = int(value or 1)
        elif field in {
            'is_expired', 'scope_pending', 'blocks_local_allocation',
        }:
            value = bool(value)
        else:
            value = str(value or '')
        item[field] = value
    return item


def _audit_context(actor: str, user: dict[str, Any] | None) -> dict[str, Any]:
    return {
        'actor_username': actor,
        'actor_role': (user or {}).get('role') or '',
    }


def list_pools(
    conn, user, *, q: str = '', status: str = '', prefix_id: str = '',
    page: int = 1, page_size: int = 20,
) -> dict[str, Any]:
    safe_page = max(int(page or 1), 1)
    safe_size = min(max(int(page_size or 20), 1), MAX_PAGE_SIZE)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    requested_prefix = _clean(prefix_id, 128)
    if requested_prefix:
        _assert_prefix_visible(requested_prefix, visible_ids)
    result = _call(
        _service().list_pools, _translate_pool_error,
        q=_clean(q), status=_clean(status, 32), prefix_id=requested_prefix,
        page=safe_page, page_size=safe_size, allowed_prefix_ids=visible_ids,
    ) or {}
    return {
        'items': [
            _pool_item(row) for row in result.get('items') or []
            if isinstance(row, dict)
        ],
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or safe_page),
        'page_size': int(result.get('page_size') or safe_size),
        'total_pages': int(result.get('total_pages') or 1),
    }


def _pool_payload(data: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if not partial or 'name' in data:
        fields['name'] = _required(data.get('name'), '地址池名称')
    if not partial or 'prefix_id' in data:
        fields['prefix_id'] = _required(data.get('prefix_id'), '前缀', 128)
    if not partial or 'start_ip' in data:
        fields['start_ip'] = _host_address(data.get('start_ip'), '起始地址')
    if not partial or 'end_ip' in data:
        fields['end_ip'] = _host_address(data.get('end_ip'), '结束地址')
    if 'start_ip' in fields and 'end_ip' in fields:
        start = ipaddress.ip_address(fields['start_ip'])
        end = ipaddress.ip_address(fields['end_ip'])
        if start.version != end.version:
            raise ValueError('起始地址与结束地址必须使用同一地址族。')
        if int(start) > int(end):
            raise ValueError('起始地址不能大于结束地址。')
    if not partial or 'management_mode' in data:
        fields['management_mode'] = _enum(
            data.get('management_mode'), MANAGEMENT_MODES, '管理方式',
        )
    if not partial or 'allocation_allowed' in data:
        if 'allocation_allowed' not in data:
            raise ValueError('allocation_allowed 必须显式指定。')
        fields['allocation_allowed'] = _as_bool(
            data.get('allocation_allowed'), 'allocation_allowed',
        )
    if 'management_mode' in fields and 'allocation_allowed' in fields:
        if fields['management_mode'] != 'local_static' and fields['allocation_allowed']:
            raise ValueError('reserved 与 external 地址池不允许本地分配。')
    if 'description' in data or not partial:
        fields['description'] = _clean(data.get('description'), MAX_DESCRIPTION)
    if 'status' in data or not partial:
        fields['status'] = _enum(data.get('status'), POOL_STATUSES, '状态', 'active')
    for flag in ('mark_populated', 'mark_utilized'):
        if flag in data:
            fields[flag] = _as_bool(data.get(flag), flag)
    return fields


def create_pool(
    conn, data: dict[str, Any], actor: str, user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    fields = _pool_payload(data, partial=False)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    _assert_prefix_visible(fields['prefix_id'], visible_ids)
    result = _call(
        _service().create_pool, _translate_pool_error,
        name=fields['name'],
        prefix_id=fields['prefix_id'],
        start_ip=fields['start_ip'],
        end_ip=fields['end_ip'],
        management_mode=fields['management_mode'],
        allocation_allowed=fields['allocation_allowed'],
        mark_populated=bool(fields.get('mark_populated')),
        mark_utilized=bool(fields.get('mark_utilized')),
        description=fields['description'],
        status=fields['status'],
        idempotency_key=_clean(data.get('idempotency_key'), MAX_TEXT) or None,
        audit_context=_audit_context(actor, user),
    )
    if not result:
        raise LookupError('地址池创建失败。')
    return _pool_item(result) if isinstance(result, dict) else {'id': ''}


def update_pool(
    conn, pool_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id = _required(pool_id, '地址池 ID', 128)
    expected_revision = _revision(data)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    _assert_pool_visible(conn, normalized_id, visible_ids)
    fields = _pool_payload(data, partial=True)
    if not fields:
        raise ValueError('请至少提供一个要更新的字段。')
    if 'prefix_id' in fields:
        _assert_prefix_visible(fields['prefix_id'], visible_ids)
    result = _call(
        _service().update_pool, _translate_pool_error,
        normalized_id,
        expected_revision=expected_revision,
        audit_context=_audit_context(actor, user),
        **fields,
    )
    if not result:
        raise LookupError('地址池不存在。')
    return {'ok': True, 'id': normalized_id}


def delete_pool(
    conn, pool_id: str, expected_revision, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_id = _required(pool_id, '地址池 ID', 128)
    revision = _revision({'expected_revision': expected_revision})
    visible_ids = resolve_visible_prefix_ids(conn, user)
    _assert_pool_visible(conn, normalized_id, visible_ids)
    result = _call(
        _service().delete_pool, _translate_pool_error,
        normalized_id,
        expected_revision=revision,
        audit_context=_audit_context(actor, user),
    )
    if not result:
        raise LookupError('地址池不存在。')
    return {'ok': True, 'id': normalized_id}


def list_leases(
    conn, user, *, q: str = '', state: str = '', page: int = 1, page_size: int = 20,
) -> dict[str, Any]:
    safe_page = max(int(page or 1), 1)
    safe_size = min(max(int(page_size or 20), 1), MAX_PAGE_SIZE)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    allowed_pool_ids = _visible_pool_ids(conn, visible_ids)
    result = _call(
        _service().list_leases, _translate_lease_error,
        q=_clean(q), state=_clean(state, 32),
        page=safe_page, page_size=safe_size,
        allowed_pool_ids=allowed_pool_ids,
        include_unscoped_tenant=visible_ids is None,
    ) or {}
    return {
        'items': [
            _lease_item(row) for row in result.get('items') or []
            if isinstance(row, dict)
        ],
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or safe_page),
        'page_size': int(result.get('page_size') or safe_size),
        'total_pages': int(result.get('total_pages') or 1),
    }


def _lease_payload(data: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if not partial or 'address' in data:
        fields['address'] = _host_address(data.get('address'), '租约地址')
    if not partial or 'mac_address' in data:
        fields['mac_address'] = _mac(data.get('mac_address'))
    if 'hostname' in data or not partial:
        fields['hostname'] = _clean(data.get('hostname'))
    if 'dhcp_server' in data or not partial:
        fields['dhcp_server'] = _clean(data.get('dhcp_server'))
    if 'external_id' in data:
        fields['external_id'] = _clean(data.get('external_id')) or None
    if 'pool_id' in data:
        fields['pool_id'] = _clean(data.get('pool_id'), 128) or None
    if 'lease_state' in data or not partial:
        fields['lease_state'] = _enum(
            data.get('lease_state'), LEASE_STATES, '租约状态', 'active',
        )
    for field in ('lease_start', 'lease_end'):
        if field in data or not partial:
            fields[field] = _clean(data.get(field), 64)
    return fields


def create_lease(
    conn, data: dict[str, Any], actor: str, user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    fields = _lease_payload(data, partial=False)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    if fields.get('pool_id'):
        _assert_pool_visible(conn, fields['pool_id'], visible_ids)
    elif visible_ids is not None:
        raise PermissionError('受限账号必须把 DHCP 租约关联到可见地址池。')
    result = _call(
        _service().create_lease, _translate_lease_error,
        address=fields['address'],
        mac_address=fields['mac_address'],
        hostname=fields['hostname'],
        dhcp_server=fields['dhcp_server'],
        pool_id=fields.get('pool_id'),
        external_id=fields.get('external_id'),
        tenant_id='tenant-default',
        lease_state=fields['lease_state'],
        lease_start=fields['lease_start'],
        lease_end=fields['lease_end'],
        idempotency_key=_clean(data.get('idempotency_key'), MAX_TEXT) or None,
        audit_context=_audit_context(actor, user),
    )
    if not result:
        raise LookupError('DHCP 租约创建失败。')
    return _lease_item(result) if isinstance(result, dict) else {'id': ''}


def update_lease(
    conn, lease_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id = _required(lease_id, 'DHCP 租约 ID', 128)
    expected_revision = _revision(data)
    visible_ids = resolve_visible_prefix_ids(conn, user)
    _assert_lease_visible(conn, normalized_id, visible_ids)
    fields = _lease_payload(data, partial=True)
    if not fields:
        raise ValueError('请至少提供一个要更新的字段。')
    if fields.get('pool_id'):
        _assert_pool_visible(conn, fields['pool_id'], visible_ids)
    result = _call(
        _service().update_lease, _translate_lease_error,
        normalized_id,
        expected_revision=expected_revision,
        audit_context=_audit_context(actor, user),
        **fields,
    )
    if not result:
        raise LookupError('DHCP 租约不存在。')
    return {'ok': True, 'id': normalized_id}


def delete_lease(
    conn, lease_id: str, expected_revision, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_id = _required(lease_id, 'DHCP 租约 ID', 128)
    revision = _revision({'expected_revision': expected_revision})
    visible_ids = resolve_visible_prefix_ids(conn, user)
    _assert_lease_visible(conn, normalized_id, visible_ids)
    result = _call(
        _service().delete_lease, _translate_lease_error,
        normalized_id,
        expected_revision=revision,
        audit_context=_audit_context(actor, user),
    )
    if not result:
        raise LookupError('DHCP 租约不存在。')
    return {'ok': True, 'id': normalized_id}


def detect_conflicts(conn, user) -> dict[str, Any]:
    visible_ids = resolve_visible_prefix_ids(conn, user)
    result = _call(
        _service().detect_conflicts, _translate_pool_error,
        visible_ids,
    ) or {}
    ip_conflicts = [
        {
            'address_space_id': _clean(item.get('address_space_id'), 128),
            'address': _clean(item.get('address'), 128),
            'subnets': _clean(item.get('subnets'), 1000),
            'count': int(item.get('cnt') or 0),
        }
        for item in (result.get('ip_conflicts') or [])[:MAX_ITEMS]
        if isinstance(item, dict)
    ]
    mac_conflicts = [
        {
            'address_space_id': _clean(item.get('address_space_id'), 128),
            'mac_address': _clean(item.get('mac_address'), 64),
            'addresses': _clean(item.get('addresses'), 1000),
            'subnets': _clean(item.get('subnets'), 1000),
            'count': int(item.get('cnt') or 0),
        }
        for item in (result.get('mac_conflicts') or [])[:MAX_ITEMS]
        if isinstance(item, dict)
    ]
    return {
        'ip_conflicts': ip_conflicts,
        'mac_conflicts': mac_conflicts,
        'total_conflicts': int(result.get('total_conflicts') or 0),
        'scope_limited': visible_ids is not None,
    }
