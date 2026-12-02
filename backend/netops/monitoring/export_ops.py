"""设备、接口与出向探测监控报表导出。

报表生成复用引擎 ``monitoring_export_service``：它从网络 CMDB 读取设备与
接口清单，再尽力合并 VictoriaMetrics 的实时资源/流量指标；出向探测报表
读取探测目标与最近结果。取不到指标时仍输出清单（指标列留空），因此本
模块不做在线采集，只负责参数校验、筛选白名单与响应元数据整理。
"""
from __future__ import annotations

MAX_KEYWORD = 128
MAX_TEXT = 64
MAX_FILENAME = 160
FORMATS = ('xlsx', 'csv')
DEFAULT_FORMAT = 'xlsx'
REPORT_TYPES = ('devices', 'interfaces', 'outbound')
TARGET_TYPES = ('ICMP', 'HTTP', 'TCP')

_DEVICE_FILTERS = ('keyword', 'vendor', 'site', 'role', 'status', 'high_load_only')
_INTERFACE_FILTERS = (
    'keyword', 'vendor', 'site', 'role', 'status', 'min_util', 'has_errors',
)
_OUTBOUND_FILTERS = ('keyword', 'isp', 'target_type')
_FILTERS = {
    'devices': _DEVICE_FILTERS,
    'interfaces': _INTERFACE_FILTERS,
    'outbound': _OUTBOUND_FILTERS,
}

_BOOL_TRUE = ('true', '1', 'yes', 'on')
_BOOL_FALSE = ('false', '0', 'no', 'off')


def _service():
    from netops.engine.services import monitoring_export_service

    return monitoring_export_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value, label, max_length=MAX_TEXT):
    text = str(value or '').strip()
    if len(text) > max_length:
        raise ValueError(f'{label}长度不能超过 {max_length} 个字符。')
    return text


def _format(value):
    text = str(value or '').strip().lower() or DEFAULT_FORMAT
    if text not in FORMATS:
        raise ValueError('format 仅支持 xlsx 或 csv。')
    return text


def _bool(value, label):
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in _BOOL_TRUE:
        return True
    if text in _BOOL_FALSE:
        return False
    raise ValueError(f'{label} 必须是布尔值。')


def _min_util(value):
    if value is None or value == '':
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError('min_util 必须是数字。') from None
    if number < 0 or number > 100:
        raise ValueError('min_util 必须在 0 到 100 之间。')
    return number


def _target_type(value):
    text = _text(value, 'target_type', MAX_TEXT).upper()
    if text and text not in TARGET_TYPES:
        raise ValueError('target_type 仅支持 ICMP、HTTP 或 TCP。')
    return text


def build_filters(report_type, params=None):
    """按报表类型收集并校验筛选参数，未提供的筛选不传给引擎。"""
    if report_type not in REPORT_TYPES:
        raise ValueError('report_type 仅支持 devices、interfaces 或 outbound。')
    params = _params(params)
    filters = {}
    for key in _FILTERS[report_type]:
        value = params.get(key)
        if key == 'keyword':
            text = _text(value, '关键词', MAX_KEYWORD)
            if text:
                filters[key] = text
        elif key in ('high_load_only', 'has_errors'):
            flag = _bool(value, key)
            if flag is not None:
                filters[key] = flag
        elif key == 'min_util':
            number = _min_util(value)
            if number is not None:
                filters[key] = number
        elif key == 'target_type':
            text = _target_type(value)
            if text:
                filters[key] = text
        else:
            text = _text(value, key)
            if text:
                filters[key] = text
    return filters


def _safe_filename(filename, report_type, format_type):
    name = str(filename or '').replace('\\', '/').split('/')[-1].strip()
    name = ''.join(char for char in name if ord(char) >= 32 and char != '"')
    if not name or '.' not in name:
        name = f'nexora_{report_type}.{format_type}'
    if len(name) > MAX_FILENAME:
        stem, _, suffix = name.rpartition('.')
        name = f'{stem[:MAX_FILENAME - len(suffix) - 1]}.{suffix}'
    return name


def export(report_type, params=None, conn=None):
    """生成报表并返回内容、文件名与媒体类型。"""
    format_type = _format(_params(params).get('format'))
    filters = build_filters(report_type, params)
    service = _service()
    generator = {
        'devices': service.generate_devices_report,
        'interfaces': service.generate_interfaces_report,
        'outbound': service.generate_outbound_report,
    }[report_type]
    content, filename, media_type = generator(
        conn=conn, format_type=format_type, filters=filters,
    )
    if not content:
        raise RuntimeError('报表生成失败，未返回内容。')
    return {
        'content': content,
        'filename': _safe_filename(filename, report_type, format_type),
        'media_type': media_type or (
            'text/csv; charset=utf-8'
            if format_type == 'csv'
            else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        ),
        'filters': filters,
        'format': format_type,
    }