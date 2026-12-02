"""IPAM 原生模型目录：VLAN 分组、路由目标、RIR、聚合与 ASN（适配层）。

引擎 ``ipam_native_models_service`` 已实现 NetBox 对齐的原生模型读写，但
Django 侧没有暴露。本适配层：

- 统一字段校验与中文错误收敛（重名、越界、引用占用映射为 409）；
- 输出字段白名单，不透出租户内部标识或引擎原始异常；
- 写操作由视图镜像事件墙。

这些是租户级目录对象，不做站点级资源范围收敛；当前为单租户部署。
"""
from __future__ import annotations

import ipaddress
from typing import Any

MAX_TEXT = 200
MAX_DESCRIPTION = 500
MAX_ITEMS = 200
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_PAGE = 100000

_VLAN_GROUP_FIELDS = (
    'id', 'name', 'slug', 'scope_type', 'scope_id', 'min_vid', 'max_vid',
    'description', 'vlan_count', 'created_at', 'updated_at',
)
_ROUTE_TARGET_FIELDS = ('id', 'name', 'description', 'created_at', 'updated_at')
_VRF_RT_FIELDS = ('id', 'name', 'description')
_RIR_FIELDS = (
    'id', 'name', 'slug', 'is_private', 'description',
    'aggregate_count', 'asn_count', 'created_at', 'updated_at',
)
_AGGREGATE_FIELDS = (
    'id', 'prefix', 'ip_version', 'rir_id', 'rir_name', 'date_added',
    'description', 'child_prefix_count', 'created_at', 'updated_at',
)
_ASN_FIELDS = (
    'id', 'asn', 'rir_id', 'rir_name', 'site_id', 'site_name',
    'description', 'created_at', 'updated_at',
)


def _service():
    from netops.engine.services import ipam_native_models_service

    return ipam_native_models_service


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


def _int_value(value: Any, label: str, *, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是整数。') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{label}必须在 {minimum}-{maximum} 之间。')
    return number


def _bool_value(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _pick(item, fields) -> dict:
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def page_params(page, page_size) -> tuple[int, int]:
    try:
        page_no = int(page or 1)
    except (TypeError, ValueError):
        page_no = 1
    try:
        size = int(page_size or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    return min(max(page_no, 1), MAX_PAGE), min(max(size, 1), MAX_PAGE_SIZE)


def _translate(exc: Exception) -> Exception:
    text = str(exc)
    lowered = text.lower()
    if 'not found' in lowered or 'does not exist' in lowered:
        return LookupError('目录对象不存在。')
    if 'already exists' in lowered or 'overlaps' in lowered or 'outside' in lowered:
        return FileExistsError('目录对象与现有记录冲突。')
    if 'cannot delete' in lowered or 'reference' in lowered:
        return FileExistsError('目录对象仍被引用，无法删除。')
    if 'required' in lowered or 'must' in lowered or 'invalid' in lowered:
        return ValueError('目录对象参数不合法，请检查后重试。')
    return ValueError('目录对象操作失败，请检查后重试。')


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise _translate(exc) from exc


def _page(items, page, page_size):
    page_no, size = page_params(page, page_size)
    start = (page_no - 1) * size
    return {
        'items': items[start:start + size],
        'total': len(items),
        'page': page_no,
        'page_size': size,
    }


# ── VLAN 分组 ────────────────────────────────────────────────────────────────

def list_vlan_groups(*, scope_id='', page=1, page_size=DEFAULT_PAGE_SIZE):
    rows = _call(_service().list_vlan_groups, scope_id=_clean(scope_id, MAX_TEXT))
    items = []
    for row in rows or []:
        item = _pick(row, _VLAN_GROUP_FIELDS)
        item['vlan_count'] = int(item.get('vlan_count') or 0)
        item['min_vid'] = int(item.get('min_vid') or 0)
        item['max_vid'] = int(item.get('max_vid') or 0)
        items.append(item)
    return _page(items, page, page_size)


def create_vlan_group(data):
    data = data if isinstance(data, dict) else {}
    name = _required(data.get('name'), 'VLAN 分组名称')
    scope_type = _clean(data.get('scope_type'), 16).lower()
    if scope_type not in ('', 'site'):
        raise ValueError('分组范围只接受 site 或留空。')
    scope_id = _clean(data.get('scope_id'), MAX_TEXT)
    if scope_type == 'site' and not scope_id:
        raise ValueError('站点范围必须指定站点。')
    min_vid = _int_value(data.get('min_vid', 1), '最小 VLAN ID', minimum=1, maximum=4094)
    max_vid = _int_value(data.get('max_vid', 4094), '最大 VLAN ID', minimum=1, maximum=4094)
    if min_vid > max_vid:
        raise ValueError('最小 VLAN ID 不能大于最大 VLAN ID。')
    row = _call(
        _service().create_vlan_group,
        name=name, scope_type=scope_type, scope_id=scope_id,
        min_vid=min_vid, max_vid=max_vid,
        description=_clean(data.get('description'), MAX_DESCRIPTION),
    )
    return _pick(row, _VLAN_GROUP_FIELDS)


def assign_vlan_group(vlan_id, group_id):
    target = _required(vlan_id, 'VLAN ID')
    group = _clean(group_id, MAX_TEXT) or None
    row = _call(_service().assign_vlan_to_group, target, group)
    return {
        'id': _row_get(row, 'id'),
        'vlan_id': int(_row_get(row, 'vlan_id') or 0),
        'name': _clean(_row_get(row, 'name')),
        'vlan_group_id': _clean(_row_get(row, 'vlan_group_id')) or None,
    }


def delete_vlan_group(group_id):
    target = _required(group_id, '分组 ID')
    deleted = _call(_service().delete_vlan_group, target)
    if not deleted:
        raise LookupError('VLAN 分组不存在。')
    return {'deleted': True, 'id': target}


# ── 路由目标与 VRF 绑定 ──────────────────────────────────────────────────────

def list_route_targets(*, page=1, page_size=DEFAULT_PAGE_SIZE):
    rows = _call(_service().list_route_targets)
    return _page([_pick(row, _ROUTE_TARGET_FIELDS) for row in rows or []], page, page_size)


def create_route_target(data):
    data = data if isinstance(data, dict) else {}
    name = _required(data.get('name'), '路由目标名称', 64)
    if ':' not in name:
        raise ValueError('路由目标必须符合 ASN:nn 或 IP:nn 格式。')
    row = _call(
        _service().create_route_target,
        name=name, description=_clean(data.get('description'), MAX_DESCRIPTION),
    )
    return _pick(row, _ROUTE_TARGET_FIELDS)


def delete_route_target(target_id):
    target = _required(target_id, '路由目标 ID')
    deleted = _call(_service().delete_route_target, target)
    if not deleted:
        raise LookupError('路由目标不存在。')
    return {'deleted': True, 'id': target}


def _rt_items(rows):
    return [_pick(row, _VRF_RT_FIELDS) for row in rows or [] if isinstance(row, dict)]


def get_vrf_route_targets(vrf_id):
    target = _required(vrf_id, 'VRF ID')
    row = _call(_service().get_vrf_route_targets, target)
    payload = row if isinstance(row, dict) else {}
    return {
        'vrf_id': _clean(payload.get('vrf_id')),
        'vrf_name': _clean(payload.get('vrf_name')),
        'import_targets': _rt_items(payload.get('import_targets')),
        'export_targets': _rt_items(payload.get('export_targets')),
    }


def set_vrf_route_targets(vrf_id, data):
    target = _required(vrf_id, 'VRF ID')
    data = data if isinstance(data, dict) else {}

    def _ids(values):
        if not isinstance(values, (list, tuple)):
            raise ValueError('路由目标列表必须是数组。')
        cleaned = []
        for value in values:
            text = _clean(value, MAX_TEXT)
            if not text:
                raise ValueError('路由目标列表不能包含空值。')
            if text not in cleaned:
                cleaned.append(text)
        if len(cleaned) > MAX_ITEMS:
            raise ValueError(f'单次最多绑定 {MAX_ITEMS} 个路由目标。')
        return cleaned

    row = _call(
        _service().set_vrf_route_targets, target,
        import_target_ids=_ids(data.get('import_target_ids') or []),
        export_target_ids=_ids(data.get('export_target_ids') or []),
    )
    payload = row if isinstance(row, dict) else {}
    return {
        'vrf_id': _clean(payload.get('vrf_id')) or target,
        'vrf_name': _clean(payload.get('vrf_name')),
        'import_targets': _rt_items(payload.get('import_targets')),
        'export_targets': _rt_items(payload.get('export_targets')),
    }


# ── RIR、聚合与 ASN ─────────────────────────────────────────────────────────

def list_rirs(*, page=1, page_size=DEFAULT_PAGE_SIZE):
    rows = _call(_service().list_rirs)
    items = []
    for row in rows or []:
        item = _pick(row, _RIR_FIELDS)
        item['is_private'] = bool(item.get('is_private'))
        item['aggregate_count'] = int(item.get('aggregate_count') or 0)
        item['asn_count'] = int(item.get('asn_count') or 0)
        items.append(item)
    return _page(items, page, page_size)


def create_rir(data):
    data = data if isinstance(data, dict) else {}
    row = _call(
        _service().create_rir,
        name=_required(data.get('name'), 'RIR 名称'),
        is_private=_bool_value(data.get('is_private')),
        description=_clean(data.get('description'), MAX_DESCRIPTION),
    )
    item = _pick(row, _RIR_FIELDS)
    item['is_private'] = bool(item.get('is_private'))
    return item


def delete_rir(rir_id):
    target = _required(rir_id, 'RIR ID')
    deleted = _call(_service().delete_rir, target)
    if not deleted:
        raise LookupError('RIR 不存在。')
    return {'deleted': True, 'id': target}


def list_aggregates(*, rir_id='', page=1, page_size=DEFAULT_PAGE_SIZE):
    rows = _call(_service().list_aggregates, rir_id=_clean(rir_id, MAX_TEXT))
    items = []
    for row in rows or []:
        item = _pick(row, _AGGREGATE_FIELDS)
        item['ip_version'] = int(item.get('ip_version') or 4)
        item['child_prefix_count'] = int(item.get('child_prefix_count') or 0)
        items.append(item)
    return _page(items, page, page_size)


def create_aggregate(data):
    data = data if isinstance(data, dict) else {}
    raw_prefix = _required(data.get('prefix'), '聚合前缀', 64)
    try:
        network = ipaddress.ip_network(raw_prefix, strict=False)
    except ValueError:
        raise ValueError('聚合前缀不合法。') from None
    row = _call(
        _service().create_aggregate,
        prefix=str(network),
        rir_id=_required(data.get('rir_id'), 'RIR'),
        date_added=_clean(data.get('date_added'), 32),
        description=_clean(data.get('description'), MAX_DESCRIPTION),
    )
    item = _pick(row, _AGGREGATE_FIELDS)
    item['ip_version'] = int(item.get('ip_version') or network.version)
    return item


def delete_aggregate(aggregate_id):
    target = _required(aggregate_id, '聚合 ID')
    deleted = _call(_service().delete_aggregate, target)
    if not deleted:
        raise LookupError('聚合不存在。')
    return {'deleted': True, 'id': target}


def list_asns(*, rir_id='', page=1, page_size=DEFAULT_PAGE_SIZE):
    rows = _call(_service().list_asns, rir_id=_clean(rir_id, MAX_TEXT))
    items = []
    for row in rows or []:
        item = _pick(row, _ASN_FIELDS)
        item['asn'] = int(item.get('asn') or 0)
        item['site_id'] = _clean(item.get('site_id')) or None
        items.append(item)
    return _page(items, page, page_size)


def create_asn(data):
    data = data if isinstance(data, dict) else {}
    asn = _int_value(data.get('asn'), 'ASN', minimum=1, maximum=4294967295)
    row = _call(
        _service().create_asn,
        asn=asn,
        rir_id=_required(data.get('rir_id'), 'RIR'),
        site_id=_clean(data.get('site_id'), MAX_TEXT) or None,
        description=_clean(data.get('description'), MAX_DESCRIPTION),
    )
    item = _pick(row, _ASN_FIELDS)
    item['asn'] = int(item.get('asn') or asn)
    item['site_id'] = _clean(item.get('site_id')) or None
    return item


def delete_asn(asn_id):
    target = _required(asn_id, 'ASN ID')
    deleted = _call(_service().delete_asn, target)
    if not deleted:
        raise LookupError('ASN 不存在。')
    return {'deleted': True, 'id': target}
