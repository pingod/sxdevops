"""虚拟 IP：列表、创建、更新与删除的适配层。

引擎 `ipam_service` 负责前缀归属、租户、地址冲突、修订号与冗余组引用校验；
这里做字段校验、设备存在性检查、字段裁剪与中文错误收敛。
"""
from __future__ import annotations

import ipaddress
from typing import Any

MAX_PAGE_SIZE = 100
VIP_STATUSES = {'active', 'disabled', 'released', 'deprecated'}
_VIP_FIELDS = (
    'id', 'address', 'vip_type', 'prefix_id', 'prefix_cidr', 'prefix_name',
    'address_space_id', 'address_space_name', 'device_id', 'device_name',
    'backup_device_id', 'backup_device_name', 'interface_name', 'description',
    'real_servers', 'status', 'revision', 'created_at', 'updated_at',
    'scope_pending',
)


def _service():
    from netops.engine.services import ipam_service

    return ipam_service


def _device_exists(device_id: str) -> bool:
    from netops.inventory.models import Device

    return Device.objects.filter(pk=device_id).exists()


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


def _address(value: Any) -> str:
    text = _clean(value, 128)
    if not text:
        raise ValueError('虚拟 IP 地址不能为空。')
    if '/' in text:
        raise ValueError('虚拟 IP 地址不能带掩码前缀。')
    try:
        return str(ipaddress.ip_address(text))
    except ValueError as exc:
        raise ValueError('虚拟 IP 地址不合法。') from exc


def _status(value: Any, *, default: str = 'active') -> str:
    text = _clean(value, 32).lower() or default
    if text not in VIP_STATUSES:
        raise ValueError('状态只接受 active、disabled、released 或 deprecated。')
    return text


def _vip_type(value: Any) -> str:
    return _required(value, '虚拟 IP 类型', 32)


def _device(value: Any, label: str) -> str:
    text = _clean(value, 128)
    if text and not _device_exists(text):
        raise LookupError(f'{label}不存在。')
    return text


def _assert_devices(device_id: str, backup_device_id: str) -> None:
    if device_id and backup_device_id and device_id.casefold() == backup_device_id.casefold():
        raise ValueError('主用与备用设备不能相同。')


def _translate_error(exc: ValueError) -> Exception:
    text = str(exc)
    lowered = text.lower()
    if 'stale' in lowered or 'changed during' in lowered:
        return FileExistsError('虚拟 IP 已被其他操作修改，请刷新后重试。')
    if 'cannot delete a vip while it is linked' in lowered:
        return FileExistsError('虚拟 IP 仍关联冗余组，请先在冗余组中解绑。')
    if 'primary and backup' in lowered:
        return ValueError('主用与备用设备不能相同。')
    if 'tenant' in lowered:
        return FileExistsError('前缀租户与虚拟 IP 不一致。')
    if 'conflict' in lowered or 'overlap' in lowered or 'already' in lowered:
        return FileExistsError('该地址与现有虚拟 IP 冲突。')
    if 'prefix' in lowered or 'address space' in lowered:
        return ValueError('请选择有效前缀，且地址必须属于该前缀。')
    if 'address' in lowered:
        return ValueError('虚拟 IP 地址不合法。')
    return ValueError('虚拟 IP 操作参数不合法，请检查后重试。')


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise _translate_error(exc) from exc


def _vip_item(row: dict[str, Any]) -> dict[str, Any]:
    item = {}
    for field in _VIP_FIELDS:
        value = row.get(field)
        if field == 'revision':
            value = int(value or 1)
        elif field == 'scope_pending':
            value = bool(value)
        elif field in {'created_at', 'updated_at'}:
            value = str(value or '')
        item[field] = value
    return item


def list_vips(
    *, q: str = '', vip_type: str = '', status: str = '',
    prefix_id: str = '', page: int = 1, page_size: int = 20,
) -> dict[str, Any]:
    safe_page = max(int(page or 1), 1)
    safe_size = min(max(int(page_size or 20), 1), MAX_PAGE_SIZE)
    result = _call(
        _service().list_vips,
        q=_clean(q, 200),
        vip_type=_clean(vip_type, 32),
        status=_clean(status, 32),
        prefix_id=_clean(prefix_id, 128),
        page=safe_page,
        page_size=safe_size,
    ) or {}
    return {
        'items': [
            _vip_item(row) for row in result.get('items') or []
            if isinstance(row, dict)
        ],
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or safe_page),
        'page_size': int(result.get('page_size') or safe_size),
        'total_pages': int(result.get('total_pages') or 1),
    }


def create_vip(
    data: dict[str, Any], actor: str, user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    address = _address(data.get('address'))
    vip_type = _vip_type(data.get('vip_type'))
    prefix_id = _required(data.get('prefix_id'), '前缀', 128)
    status = _status(data.get('status'))
    device_id = _device(data.get('device_id'), '主用设备')
    backup_device_id = _device(data.get('backup_device_id'), '备用设备')
    _assert_devices(device_id, backup_device_id)
    result = _call(
        _service().create_vip,
        address=address,
        vip_type=vip_type,
        device_id=device_id or None,
        backup_device_id=backup_device_id or None,
        interface_name=_clean(data.get('interface_name'), 200),
        description=_clean(data.get('description'), 500),
        real_servers=_clean(data.get('real_servers'), 1000),
        status=status,
        prefix_id=prefix_id,
        idempotency_key=_clean(data.get('idempotency_key'), 200) or None,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('虚拟 IP 创建失败。')
    return _vip_item(result) if isinstance(result, dict) else {'id': ''}


def update_vip(
    vip_id: str, data: dict[str, Any], actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = data if isinstance(data, dict) else {}
    normalized_id = _required(vip_id, '虚拟 IP ID', 128)
    expected_revision = _revision(data)
    fields: dict[str, Any] = {}
    if 'address' in data:
        fields['address'] = _address(data.get('address'))
    if 'vip_type' in data:
        fields['vip_type'] = _vip_type(data.get('vip_type'))
    if 'prefix_id' in data:
        fields['prefix_id'] = _required(data.get('prefix_id'), '前缀', 128)
    if 'status' in data:
        fields['status'] = _status(data.get('status'))
    if 'device_id' in data:
        fields['device_id'] = _device(data.get('device_id'), '主用设备')
    if 'backup_device_id' in data:
        fields['backup_device_id'] = _device(data.get('backup_device_id'), '备用设备')
    for key, limit in (
        ('interface_name', 200), ('description', 500), ('real_servers', 1000),
    ):
        if key in data:
            fields[key] = _clean(data.get(key), limit)
    if not fields:
        raise ValueError('请至少提供一个要更新的字段。')
    if 'device_id' in fields or 'backup_device_id' in fields:
        _assert_devices(
            str(fields.get('device_id') or ''),
            str(fields.get('backup_device_id') or ''),
        )
    result = _call(
        _service().update_vip,
        normalized_id,
        expected_revision=expected_revision,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
        **fields,
    )
    if not result:
        raise LookupError('虚拟 IP 不存在。')
    return {'ok': True, 'id': normalized_id}


def delete_vip(
    vip_id: str, expected_revision: int, actor: str,
    user: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_id = _required(vip_id, '虚拟 IP ID', 128)
    try:
        revision = int(expected_revision)
    except (TypeError, ValueError) as exc:
        raise ValueError('expected_revision 必须是整数。') from exc
    if revision < 1:
        raise ValueError('expected_revision 必须大于等于 1。')
    result = _call(
        _service().delete_vip,
        normalized_id,
        expected_revision=revision,
        audit_context={
            'actor_username': actor,
            'actor_role': (user or {}).get('role') or '',
        },
    )
    if not result:
        raise LookupError('虚拟 IP 不存在。')
    return {'ok': True, 'id': normalized_id}