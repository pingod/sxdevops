"""IPAM 利用率分析与容量概览（只读适配层）。

对齐引擎 ``ipam_service.get_utilization_analytics`` 与 ``ipam_service.ipam_summary``
的口径：

- ``analytics`` 按 ``network_scope`` 汇总前缀容量。``business`` 只统计已分类为
  业务网络类型的前缀，``all`` 保留历史全量口径；输出概览、Top 5 高利用率前缀、
  站点分布与最近 14 天分配趋势。
- ``summary`` 输出子网数、地址数、总容量、已用、保留与可分配剩余，并补算容量
  利用率。

两个引擎函数各自打开连接、不接受 ``conn``，因此视图通过 ``call_service`` 直接
调用；调用前先用当前账号的资源范围解析可见前缀集合，作为 ``allowed_prefix_ids``
传入。设备组授权无法映射到前缀时按失败关闭处理（空集合，引擎侧收敛为 ``1 = 0``）。

本适配层只做白名单投影与中文错误收敛，不返回引擎原始异常、租户、VRF、网关、
管理 IP、凭据或厂商内部字段，并丢弃引擎为兼容保留的逐前缀扁平 ``items``。
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import prefix_classification_ops

NETWORK_SCOPES = ('business', 'all')
DEFAULT_NETWORK_SCOPE = 'all'

_INT_OVERVIEW_FIELDS = (
    'prefixes_count', 'ips_count', 'pools_count', 'vips_count', 'leases_count',
    'total_ips', 'used_ips', 'registered_ips', 'reserved_ips',
    'effective_used_ips', 'allocatable_free_ips', 'free_ips',
    'capacity_prefixes_count', 'excluded_prefixes_count',
    'scope_excluded_prefixes_count', 'interconnect_prefixes_excluded_count',
)
_RATE_OVERVIEW_FIELDS = (
    'utilization_rate', 'registered_utilization_rate',
    'effective_utilization_rate',
)
_TEXT_OVERVIEW_FIELDS = ('network_scope', 'capacity_policy')

_INT_PREFIX_FIELDS = (
    'total_ips', 'used_ips', 'registered_ips', 'reserved_ips',
    'allocatable_capacity_ips', 'allocatable_free_ips', 'effective_used_ips',
)
_RATE_PREFIX_FIELDS = (
    'utilization', 'registered_utilization', 'effective_utilization',
)
_TEXT_PREFIX_FIELDS = (
    'id', 'prefix', 'name', 'status', 'network_type', 'allocation_blocked_reason',
)
_BOOL_PREFIX_FIELDS = ('capacity_eligible', 'allocation_ready')

_INT_SUMMARY_FIELDS = (
    'total_subnets', 'total_addresses', 'total_capacity', 'total_used',
    'total_reserved', 'total_allocatable_free', 'total_effective_used',
    'capacity_prefixes_count', 'excluded_prefixes_count',
)


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0


def _as_rate(value) -> float:
    try:
        return round(float(value or 0), 1)
    except (TypeError, ValueError):
        return 0.0


def _as_text(value) -> str:
    return str(value or '').strip()


def _as_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {'1', 'true', 'yes'}
    return bool(value)


def _timestamp(now=None) -> str:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()


def normalize_network_scope(value) -> str:
    """校验利用率统计口径；仅接受 ``business`` 与 ``all``。"""
    scope = _as_text(value).lower() or DEFAULT_NETWORK_SCOPE
    if scope not in NETWORK_SCOPES:
        raise ValueError('network_scope 仅支持 business 或 all。')
    return scope


def visible_prefix_ids(conn, user) -> list[str] | None:
    """按调用者资源范围解析可见前缀集合；``None`` 表示不受限。"""
    return prefix_classification_ops.resolve_visible_prefix_ids(conn, user)


def _project_overview(payload) -> dict:
    source = payload if isinstance(payload, dict) else {}
    overview: dict = {}
    for field in _INT_OVERVIEW_FIELDS:
        overview[field] = _as_int(source.get(field))
    for field in _RATE_OVERVIEW_FIELDS:
        overview[field] = _as_rate(source.get(field))
    for field in _TEXT_OVERVIEW_FIELDS:
        overview[field] = _as_text(source.get(field))
    return overview


def _project_prefix(row) -> dict:
    source = row if isinstance(row, dict) else {}
    item: dict = {}
    for field in _TEXT_PREFIX_FIELDS:
        item[field] = _as_text(source.get(field))
    for field in _INT_PREFIX_FIELDS:
        item[field] = _as_int(source.get(field))
    for field in _RATE_PREFIX_FIELDS:
        item[field] = _as_rate(source.get(field))
    for field in _BOOL_PREFIX_FIELDS:
        item[field] = _as_bool(source.get(field))
    return item


def _project_site(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {
        'site': _as_text(source.get('site')) or '未分配站点',
        'total_ips': _as_int(source.get('total_ips')),
        'used_ips': _as_int(source.get('used_ips')),
        'utilization': _as_rate(source.get('utilization')),
    }


def _project_trend(row) -> dict:
    source = row if isinstance(row, dict) else {}
    return {
        'day': _as_text(source.get('day')),
        'allocated': _as_int(source.get('allocated')),
    }


def _as_list(value) -> list:
    return value if isinstance(value, (list, tuple)) else []


def project_analytics(payload, *, network_scope: str, now=None) -> dict:
    """把引擎 analytics 结果投影为白名单响应。"""
    source = payload if isinstance(payload, dict) else {}
    overview = _project_overview(source.get('overview'))
    if not overview['network_scope']:
        overview['network_scope'] = network_scope
    top_utilized = [
        _project_prefix(row)
        for row in _as_list(source.get('top_utilized_prefixes'))[:5]
    ]
    site_breakdown = [
        _project_site(row) for row in _as_list(source.get('site_breakdown'))
    ]
    forecast_trend = [
        _project_trend(row) for row in _as_list(source.get('forecast_trend'))[-14:]
    ]
    return {
        'network_scope': network_scope,
        'overview': overview,
        'top_utilized_prefixes': top_utilized,
        'site_breakdown': site_breakdown,
        'forecast_trend': forecast_trend,
        'generated_at': _timestamp(now),
    }


def project_summary(payload, *, now=None) -> dict:
    """把引擎 ipam_summary 结果投影为白名单响应并补算利用率。"""
    source = payload if isinstance(payload, dict) else {}
    summary = {field: _as_int(source.get(field)) for field in _INT_SUMMARY_FIELDS}
    capacity = summary['total_capacity']
    summary['registered_utilization'] = (
        round(summary['total_used'] / capacity * 100, 1) if capacity > 0 else 0.0
    )
    summary['capacity_utilization'] = (
        round(summary['total_effective_used'] / capacity * 100, 1)
        if capacity > 0 else 0.0
    )
    summary['generated_at'] = _timestamp(now)
    return summary
