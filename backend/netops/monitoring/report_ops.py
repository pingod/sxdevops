"""监控报表预览：设备资源与接口流量的 KPI、筛选选项与分页明细。

与导出共用引擎 ``monitoring_export_service`` 的数据获取与 ``export_ops``
的筛选校验；适配层只做字段白名单与分页，避免把引擎内部结构直接暴露给
前端。VictoriaMetrics 不可用时引擎仍返回清单，指标字段为空。
"""
from __future__ import annotations

from . import export_ops

REPORT_TYPES = ('devices', 'interfaces', 'outbound')
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200

_DEVICE_FIELDS = (
    'id', 'hostname', 'ip_address', 'vendor', 'platform', 'role', 'site_name',
    'status', 'cpu_usage', 'memory_usage', 'temperature', 'temperature_str',
    'risk_level', 'advice', 'sample_quality', 'sample_time', 'metric_sources',
)
_INTERFACE_FIELDS = (
    'id', 'device_id', 'hostname', 'ip_address', 'vendor', 'role', 'site_name',
    'interface_name', 'description', 'admin_status', 'oper_status', 'speed',
    'speed_str', 'in_bps', 'out_bps', 'in_bps_str', 'out_bps_str', 'in_util',
    'out_util', 'max_util', 'in_errors', 'out_errors', 'in_discards',
    'out_discards', 'total_errors', 'health_status', 'alert_level', 'advice',
    'sample_quality', 'sample_time',
)
_OUTBOUND_FIELDS = (
    'id', 'name', 'target_type', 'target', 'isp', 'is_active', 'active_str',
    'latency_ms', 'packet_loss', 'health_grade', 'status', 'sample_quality',
    'sample_time', 'error_type', 'recent_sample_count',
)
_OPTION_KEYS = {
    'devices': ('vendors', 'sites', 'roles'),
    'interfaces': ('vendors', 'sites', 'roles'),
    'outbound': ('isps', 'target_types'),
}
_FIELDS = {
    'devices': _DEVICE_FIELDS,
    'interfaces': _INTERFACE_FIELDS,
    'outbound': _OUTBOUND_FIELDS,
}


def _service():
    from netops.engine.services import monitoring_export_service

    return monitoring_export_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _page_params(params):
    raw_page = params.get('page')
    if raw_page is None or raw_page == '':
        page = 1
    else:
        try:
            page = int(raw_page)
        except (TypeError, ValueError):
            raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    raw_size = params.get('page_size')
    if raw_size is None or raw_size == '':
        page_size = DEFAULT_PAGE_SIZE
    else:
        try:
            page_size = int(raw_size)
        except (TypeError, ValueError):
            raise ValueError('page_size 必须是 1 到 200 的整数。') from None
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ValueError('page_size 必须是 1 到 200 的整数。')
    return page, page_size


def _pick(row, fields):
    if not isinstance(row, dict):
        return {}
    return {key: row.get(key) for key in fields if key in row}


def _options(data, report_type):
    keys = _OPTION_KEYS[report_type]
    raw = data.get('options')
    if not isinstance(raw, dict):
        return {key: [] for key in keys}
    return {
        key: [str(value) for value in raw.get(key) or []]
        for key in keys
    }


def _summary(data):
    raw = data.get('summary')
    return raw if isinstance(raw, dict) else {}


def preview(report_type, params=None, conn=None):
    """返回报表 KPI、筛选选项与当前页明细。"""
    if report_type not in REPORT_TYPES:
        raise ValueError('report_type 必须是 devices、interfaces 或 outbound。')
    params = _params(params)
    page, page_size = _page_params(params)
    filters = export_ops.build_filters(report_type, params)
    service = _service()
    fetcher = {
        'devices': service.fetch_devices_report_data,
        'interfaces': service.fetch_interfaces_report_data,
        'outbound': service.fetch_outbound_report_data,
    }[report_type]
    data = fetcher(conn=conn, filters=filters) or {}
    items = data.get('items')
    if not isinstance(items, list):
        items = []
    total = len(items)
    start = (page - 1) * page_size
    fields = _FIELDS[report_type]
    return {
        'report_type': report_type,
        'summary': _summary(data),
        'options': _options(data, report_type),
        'items': [_pick(item, fields) for item in items[start:start + page_size]],
        'total': total,
        'page': page,
        'page_size': page_size,
        'generated_at': str(data.get('generated_at') or ''),
        'filters': filters,
    }