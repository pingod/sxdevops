"""Wave 4 网络 CMDB 与 IPAM 的引擎适配辅助。

引擎模块在导入期读取 ``DATABASE_URL``，因此这里全部延迟导入；视图层通过
``NetopsServiceViewSet.call_service`` 调用引擎函数，本模块只补充引擎尚未提供
的只读查询与参数整理。
"""
from __future__ import annotations

DEFAULT_TENANT = 'tenant-default'

SITE_FIELDS = (
    'site_name', 'country', 'state_province', 'city', 'district',
    'contact_name', 'contact_phone', 'contact_email', 'timezone', 'address',
    'status', 'tenant_id',
)
SITE_UPDATE_FIELDS = ('site_code',) + SITE_FIELDS

RACK_FIELDS = (
    'name', 'site_id', 'datacenter', 'floor', 'room', 'row', 'rack_code',
    'total_u', 'description', 'status', 'power_capacity_watts',
    'placement_strategy', 'rack_type_id', 'width_mm', 'depth_mm',
    'allow_front_rear_mount', 'mount_policy',
)
RACK_UPDATE_FIELDS = RACK_FIELDS + ('remarks', 'cooling_zone', 'max_weight_kg')

VRF_FIELDS = ('vrf_name', 'rd', 'description', 'tenant_id')

VLAN_FIELDS = ('vlan_id', 'name', 'site_id', 'status', 'tenant_id')

PREFIX_CREATE_FIELDS = (
    'prefix', 'address_space_id', 'vrf_id', 'vlan_id', 'site_id', 'tenant_id',
    'status', 'name', 'gateway', 'description', 'network_type',
    'gateway_device_id', 'gateway_interface_id', 'traceable', 'idempotency_key',
)
PREFIX_UPDATE_FIELDS = (
    'prefix', 'address_space_id', 'vrf_id', 'vlan_id', 'site_id', 'tenant_id',
    'status', 'name', 'gateway', 'description', 'network_type',
    'gateway_device_id', 'gateway_interface_id', 'traceable', 'expected_revision',
)

ADDRESS_CREATE_FIELDS = (
    'address', 'hostname', 'device_id', 'interface_name', 'interface_id',
    'mac_address', 'device_type', 'description', 'status', 'purpose',
    'pool_id', 'requested_by', 'expires_at', 'source_type', 'source_ref',
    'idempotency_key',
)
ADDRESS_UPDATE_FIELDS = (
    'hostname', 'device_id', 'interface_name', 'interface_id', 'mac_address',
    'device_type', 'description', 'status', 'purpose', 'expires_at',
    'expected_revision',
)
ALLOCATE_FIELDS = (
    'hostname', 'device_id', 'interface_id', 'interface_name', 'device_type',
    'mac_address', 'purpose', 'pool_id', 'status', 'expires_at',
    'idempotency_key',
)


def payload_fields(data, allowed):
    """按白名单提取请求字段，忽略前端附带的只读属性。"""
    return {key: data[key] for key in allowed if key in data}


def as_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def int_param(value, default, *, minimum=1, maximum=None):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    number = max(minimum, number)
    if maximum is not None:
        number = min(number, maximum)
    return number


def audit_context(user, request=None):
    """构造引擎审计上下文；IPAM service 会把它写入 ``audit_events``。"""
    context = {
        'actor_id': getattr(user, 'username', '') or '',
        'actor_name': getattr(user, 'username', '') or '',
        'source': 'sxdevops',
    }
    if request is not None:
        context['request_id'] = request.headers.get('X-Request-Id', '')
    return context


PREFIX_DETAIL_SQL = """
    SELECT p.*, v.vrf_name, vl.vlan_id AS vlan_number,
           vl.name AS vlan_display_name, s.site_name, s.site_code,
           t.name AS tenant_name
      FROM prefixes p
      LEFT JOIN vrfs v ON v.id = p.vrf_id
      LEFT JOIN vlans vl ON vl.id = p.vlan_id
      LEFT JOIN sites s ON s.id = p.site_id
      LEFT JOIN tenants t ON t.id = p.tenant_id
     WHERE p.id = ?
"""


def get_prefix_detail(conn, prefix_id):
    """读取单个前缀的只读视图；引擎暂未提供 get_prefix。"""
    row = conn.execute(PREFIX_DETAIL_SQL, (prefix_id,)).fetchone()
    if not row:
        return None
    return dict(row)