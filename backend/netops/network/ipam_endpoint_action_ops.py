"""IPAM 当前发现终端的登记与 MAC 校准（适配层）。

对齐上游 ``POST /api/ipam/reconciliation/register`` 与
``POST /api/ipam/reconciliation/calibrate``：

- 登记：把一条仍有效的 ARP/ND 观测按操作者显式选择的前缀登记为 IP 地址；
- 校准：把 IPAM 地址的 MAC 更新为同一地址空间内唯一当前观测的 MAC。

适配层只做参数校验、目标范围校验、引擎错误中文化与白名单投影；真正的
并发控制、版本比较、地址创建与审计由引擎完成。写成功由视图写事件墙。
"""
from __future__ import annotations

from typing import Any

MAX_ID = 128
MAX_TIME = 64
MAX_MAC = 64

REGISTER_ERRORS = (
    ('scope_confirmation_required', '请确认目标前缀与终端实际范围一致。'),
    ('observation_not_current', '该终端观测已失效，请刷新后重试。'),
    ('observation_version_ambiguous', '该终端存在多个当前观测，无法确定版本。'),
    ('observation_version_changed', '终端观测在提交前发生变化，请刷新后重试。'),
    ('registration_requires_ip_observation', '仅带 IP 的当前 ARP/ND 观测可登记为地址。'),
    ('infrastructure_address_not_terminal', '该地址属于基础设施（网关/接口/管理地址），不能登记为终端。'),
    ('subnet_not_found', '目标前缀不存在。'),
    ('subnet_not_active', '目标前缀未启用或已归档。'),
    ('subnet_tenant_does_not_match_source', '目标前缀与终端观测不在同一租户。'),
    ('subnet_address_space_required', '目标前缀未归属地址空间。'),
    ('subnet_address_space_invalid', '目标前缀的地址空间无效。'),
    ('subnet_address_space_not_active', '目标前缀的地址空间未启用。'),
    ('observation_address_space_mismatch', '终端观测与目标前缀的地址空间不一致。'),
    ('ip_not_in_subnet', '终端 IP 不在所选前缀内。'),
    ('subnet_scope_changed', '目标前缀范围在提交前发生变化，请刷新后重试。'),
    ('source_device_not_found', '终端来源设备不存在。'),
    ('subnet_prefix_invalid', '目标前缀格式无效。'),
)

CALIBRATE_ERRORS = (
    ('mac_calibration_confirmation_required', '请确认将 IPAM MAC 更新为当前观测值。'),
    ('observation_not_current', '该终端观测已失效，请刷新后重试。'),
    ('observation_version_ambiguous', '该终端存在多个当前观测，无法确定版本。'),
    ('observation_version_changed', '终端观测在提交前发生变化，请刷新后重试。'),
    ('observation_not_calibration_safe', '该观测不满足 MAC 校准条件。'),
    ('observation_scope_does_not_match_ipam', '终端观测与 IPAM 地址范围不一致。'),
    ('observation_not_unique_in_address_space', '该 IP 在当前地址空间内存在多条观测，无法自动校准。'),
    ('ipam_address_not_found', 'IPAM 地址不存在。'),
    ('ipam_prefix_not_found', 'IPAM 地址所属前缀不存在。'),
    ('ipam_address_not_active', 'IPAM 地址未启用或已释放。'),
    ('ipam_scope_changed', 'IPAM 地址范围在提交前发生变化，请刷新后重试。'),
    ('ipam_mac_version_changed', 'IPAM MAC 已被其他操作更新，请刷新后重试。'),
    ('mac_calibration_not_required', 'IPAM MAC 已与观测一致，无需校准。'),
)

REGISTER_FALLBACK = '终端登记失败，请检查观测与前缀状态。'
CALIBRATE_FALLBACK = 'MAC 校准失败，请检查观测与 IPAM 地址状态。'


def _service():
    from netops.engine.services import ipam_discovery_service

    return ipam_discovery_service


def _data(data) -> dict:
    if data is None:
        return {}
    if isinstance(data, dict):
        return data
    return dict(data)


def _text(value: Any, limit: int = MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _required(data, key: str, label: str, limit: int) -> str:
    value = _text(_data(data).get(key), limit)
    if not value:
        raise ValueError(f'{label}不能为空。')
    return value


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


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


def _message(code: str, table, fallback: str) -> str:
    text = str(code or '').strip().lower()
    for marker, chinese in table:
        if marker == text or marker in text:
            return chinese
    return fallback


def _translate(exc, table, fallback):
    text = str(exc or '')
    if isinstance(exc, LookupError):
        return LookupError(_message(text, table, '目标资源不存在。'))
    return ValueError(_message(text, table, fallback))


def _prefix_scope(conn, subnet_id: str) -> dict:
    row = conn.execute(
        'SELECT id, tenant_id, site_id FROM prefixes WHERE id = ?',
        (subnet_id,),
    ).fetchone()
    if row is None:
        raise LookupError('目标前缀不存在。')
    return {
        'tenant_id': str(_row_value(row, 'tenant_id') or ''),
        'site_id': str(_row_value(row, 'site_id') or ''),
    }


def _address_scope(conn, ipam_address_id: str) -> dict:
    row = conn.execute(
        """SELECT p.tenant_id, p.site_id
             FROM ip_addresses ip
             JOIN prefixes p ON p.id = ip.subnet_id
            WHERE ip.id = ?""",
        (ipam_address_id,),
    ).fetchone()
    if row is None:
        raise LookupError('IPAM 地址不存在。')
    return {
        'tenant_id': str(_row_value(row, 'tenant_id') or ''),
        'site_id': str(_row_value(row, 'site_id') or ''),
    }


def _assert_visible(user, action: str, scope: dict) -> None:
    from netops.engine.core.rbac import authorize_resource

    allowed = authorize_resource(
        user if isinstance(user, dict) else {},
        'ip_address',
        action,
        tenant_id=scope.get('tenant_id') or None,
        site_id=scope.get('site_id') or None,
    )
    if not allowed:
        raise PermissionError('当前账号没有该地址的写权限。')


def _project_register(result) -> dict[str, Any]:
    source = result if isinstance(result, dict) else {}
    scope = source.get('scope') if isinstance(source.get('scope'), dict) else {}
    source_scope = (
        source.get('source_scope')
        if isinstance(source.get('source_scope'), dict) else {}
    )
    return {
        'ok': bool(source.get('ok')),
        'ipam_address_id': _text(source.get('ipam_address_id')),
        'observation_id': _text(source.get('observation_id')),
        'created': bool(source.get('created')),
        'scope': {
            'site_id': _text(scope.get('site_id')),
            'vrf_id': _text(scope.get('vrf_id')),
            'subnet_id': _text(scope.get('subnet_id')),
        },
        'source_scope': {
            'site_id': _text(source_scope.get('site_id')),
            'vrf_id': _text(source_scope.get('vrf_id')),
            'address_space_id': _text(source_scope.get('address_space_id')),
            'context_status': _text(source_scope.get('context_status')),
        },
    }


def _project_calibrate(result) -> dict[str, Any]:
    source = result if isinstance(result, dict) else {}
    scope = source.get('scope') if isinstance(source.get('scope'), dict) else {}
    return {
        'ok': bool(source.get('ok')),
        'ipam_address_id': _text(source.get('ipam_address_id')),
        'observation_id': _text(source.get('observation_id')),
        'previous_mac': _text(source.get('previous_mac'), MAX_MAC),
        'mac': _text(source.get('mac'), MAX_MAC),
        'observed_at': _text(source.get('observed_at'), MAX_TIME),
        'scope': {
            'site_id': _text(scope.get('site_id')),
            'vrf_id': _text(scope.get('vrf_id')),
            'address_space_id': _text(scope.get('address_space_id')),
        },
    }


def register(conn, user, data, *, requested_by='') -> dict[str, Any]:
    """把一条当前观测登记到操作者显式选择的前缀。"""
    observation_id = _required(data, 'observation_id', 'observation_id', MAX_ID)
    subnet_id = _required(data, 'subnet_id', 'subnet_id', MAX_ID)
    expected_observed_at = _required(
        data, 'expected_observed_at', 'expected_observed_at', MAX_TIME,
    )
    confirmed_scope = _as_bool(_data(data).get('confirmed_scope'))

    scope = _prefix_scope(conn, subnet_id)
    _assert_visible(user, 'create', scope)
    if not confirmed_scope:
        raise ValueError('请确认目标前缀与终端实际范围一致。')

    try:
        result = _service().register_current_endpoint_observation(
            observation_id=observation_id,
            subnet_id=subnet_id,
            expected_observed_at=expected_observed_at,
            confirmed_scope=True,
            requested_by=_text(requested_by, 120),
        )
    except (LookupError, ValueError) as exc:
        raise _translate(exc, REGISTER_ERRORS, REGISTER_FALLBACK) from None
    return _project_register(result)


def calibrate(conn, user, data) -> dict[str, Any]:
    """把 IPAM 地址的 MAC 校准为当前唯一观测值。"""
    observation_id = _required(data, 'observation_id', 'observation_id', MAX_ID)
    ipam_address_id = _required(
        data, 'ipam_address_id', 'ipam_address_id', MAX_ID,
    )
    expected_observed_at = _required(
        data, 'expected_observed_at', 'expected_observed_at', MAX_TIME,
    )
    expected_mac_address = _required(
        data, 'expected_mac_address', 'expected_mac_address', MAX_MAC,
    )
    confirmed = _as_bool(_data(data).get('confirmed'))

    scope = _address_scope(conn, ipam_address_id)
    _assert_visible(user, 'update', scope)
    if not confirmed:
        raise ValueError('请确认将 IPAM MAC 更新为当前观测值。')

    try:
        result = _service().calibrate_current_endpoint_mac(
            observation_id=observation_id,
            ipam_address_id=ipam_address_id,
            expected_observed_at=expected_observed_at,
            expected_mac_address=expected_mac_address,
            confirmed=True,
        )
    except (LookupError, ValueError) as exc:
        raise _translate(exc, CALIBRATE_ERRORS, CALIBRATE_FALLBACK) from None
    return _project_calibrate(result)
