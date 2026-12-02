"""CMDB 接口台账与监控阈值档案（只读列表 + 阈值写入）。

列表对齐引擎 ``cmdb_service.list_cmdb_interfaces``：按 ``has_ip`` /
``device_id`` / ``search`` 过滤并分页，返回项只保留白名单字段，不透出密码、
SNMP community、Vault 路径、指纹或任何引擎内部生成列。

阈值写入对齐引擎 ``cmdb_service.update_interface_monitoring_profile``，但先在
DRF 侧做本地校验，把引擎的英文阈值错误收敛为中文说明；引擎侧「接口不存在」
统一映射为 404。
"""
from __future__ import annotations

import math

MAX_SEARCH_LENGTH = 128
MAX_ID_LENGTH = 128
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20

INTERFACE_ROLES = (
    'uplink',
    'wan',
    'transit',
    'server',
    'storage',
    'management',
    'access',
    'loopback',
    'other',
    'unclassified',
)
ROLE_LABELS = {
    'uplink': '上联',
    'wan': '广域',
    'transit': '传输',
    'server': '服务器',
    'storage': '存储',
    'management': '管理',
    'access': '接入',
    'loopback': '环回',
    'other': '其他',
    'unclassified': '未分类',
}
PROFILE_FIELDS = (
    'interface_role',
    'utilization_warn_pct',
    'utilization_high_pct',
    'utilization_critical_pct',
)

# 只读返回字段白名单；引擎返回的任何额外列都不透出。
INTERFACE_FIELDS = (
    'id',
    'device_id',
    'device_hostname',
    'device_ip',
    'device_platform',
    'device_status',
    'interface_name',
    'description',
    'admin_status',
    'oper_status',
    'interface_type',
    'interface_ip',
    'ip_prefix_length',
    'has_ip',
    'ip_count',
    'link_count',
    'interface_observed_at',
    'interface_source',
    'profile_editable',
    'interface_role',
    'utilization_warn_pct',
    'utilization_high_pct',
    'utilization_critical_pct',
)

def _text(value, limit, label):
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{label}不能超过 {limit} 个字符')
    return text


def _page_int(value, default, *, label, maximum=None):
    if value in (None, ''):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是整数')
    if number < 1:
        raise ValueError(f'{label}必须大于等于 1')
    if maximum is not None:
        number = min(number, maximum)
    return number


def _has_ip(value):
    """``has_ip`` 只接受 true/false（含空值）；其他取值视为非法。"""
    if value in (None, ''):
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {'1', 'true', 'yes', 'on'}:
        return True
    if text in {'0', 'false', 'no', 'off'}:
        return False
    raise ValueError('has_ip 仅支持 true 或 false')


def normalize_list_params(params):
    """校验并归一接口列表参数；非法值抛 ValueError（映射为 400）。"""
    return {
        'has_ip': _has_ip(params.get('has_ip')),
        'device_id': _text(params.get('device_id'), MAX_ID_LENGTH, '设备 ID') or None,
        'search': _text(params.get('search') or params.get('q'), MAX_SEARCH_LENGTH, '关键词'),
        'page': _page_int(params.get('page'), 1, label='页码'),
        'page_size': _page_int(
            params.get('page_size') or params.get('limit'),
            DEFAULT_PAGE_SIZE,
            label='每页条数',
            maximum=MAX_PAGE_SIZE,
        ),
    }


def _percent(value, label):
    if isinstance(value, bool) or value is None or value == '':
        raise ValueError(f'{label}必须是 0 到 100 之间的数字')
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{label}必须是 0 到 100 之间的数字')
    if not math.isfinite(number) or number < 0 or number > 100:
        raise ValueError(f'{label}必须是 0 到 100 之间的数字')
    return number


def normalize_profile_payload(payload):
    """校验监控阈值 PATCH 载荷；非法值抛 ValueError（映射为 400）。"""
    data = payload if isinstance(payload, dict) else {}
    updates = {}
    role = data.get('interface_role')
    if role not in (None, ''):
        role_text = str(role).strip().lower()
        if role_text not in INTERFACE_ROLES:
            raise ValueError('接口角色仅支持 ' + '、'.join(INTERFACE_ROLES))
        updates['interface_role'] = role_text
    raw = {}
    for field in ('utilization_warn_pct', 'utilization_high_pct',
                  'utilization_critical_pct'):
        if field in data and data.get(field) not in (None, ''):
            raw[field] = _percent(data.get(field), field)
    if raw:
        ordered = (
            raw.get('utilization_warn_pct'),
            raw.get('utilization_high_pct'),
            raw.get('utilization_critical_pct'),
        )
        if all(value is not None for value in ordered) and not (
            ordered[0] < ordered[1] < ordered[2]
        ):
            raise ValueError(
                '利用率阈值必须满足 告警 < 高水位 < 严重，且依次递增',
            )
        updates.update(raw)
    if not updates:
        raise ValueError('至少提交一个监控阈值字段')
    return updates


def _row_dict(row):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _count(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _page(payload):
    items = payload.get('items') if isinstance(payload, dict) else None
    if items is None:
        items = payload or []
    return list(items)


def project_page(payload):
    """把引擎分页结果投影为白名单字段，保留汇总与设备候选。"""
    items = _page(payload)
    projected = []
    for item in items:
        row = {field: item.get(field) for field in INTERFACE_FIELDS}
        row['has_ip'] = bool(row.get('has_ip'))
        row['ip_count'] = _count(row.get('ip_count'))
        row['link_count'] = _count(row.get('link_count'))
        row['profile_editable'] = bool(row.get('profile_editable'))
        row['interface_role'] = str(row.get('interface_role') or 'unclassified')
        projected.append(row)
    if isinstance(payload, dict):
        total = _count(payload.get('total'))
        page = _count(payload.get('page')) or 1
        page_size = _count(payload.get('page_size')) or DEFAULT_PAGE_SIZE
        total_pages = _count(payload.get('total_pages')) or max(
            1, -(-total // page_size),
        )
        raw_summary = payload.get('summary') or {}
        summary = {
            'total': _count(raw_summary.get('total')) or total,
            'with_ip': _count(raw_summary.get('with_ip')),
            'oper_up': _count(raw_summary.get('oper_up')),
            'with_links': _count(raw_summary.get('with_links')),
        }
        device_options = [
            {
                'value': str(item.get('value') or ''),
                'label': str(item.get('label') or ''),
            }
            for item in (payload.get('device_options') or [])
            if item.get('value')
        ]
    else:
        total = len(projected)
        page = 1
        page_size = DEFAULT_PAGE_SIZE
        total_pages = 1
        summary = {
            'total': total,
            'with_ip': sum(1 for item in projected if item['has_ip']),
            'oper_up': sum(
                1 for item in projected
                if str(item.get('oper_status') or '').lower() == 'up'
            ),
            'with_links': sum(1 for item in projected if item['link_count'] > 0),
        }
        device_options = []
    return {
        'items': projected,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'summary': summary,
        'device_options': device_options,
    }


def project_profile(profile):
    """阈值写入结果只回显四个可编辑字段。"""
    data = profile if isinstance(profile, dict) else {}
    return {
        'id': str(data.get('id') or ''),
        'device_id': str(data.get('device_id') or ''),
        'interface_name': str(data.get('interface_name') or ''),
        'interface_role': str(data.get('interface_role') or 'unclassified'),
        'utilization_warn_pct': _percent_or_default(
            data.get('utilization_warn_pct'), 60.0,
        ),
        'utilization_high_pct': _percent_or_default(
            data.get('utilization_high_pct'), 75.0,
        ),
        'utilization_critical_pct': _percent_or_default(
            data.get('utilization_critical_pct'), 90.0,
        ),
    }


def _percent_or_default(value, default):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def role_label(value):
    return ROLE_LABELS.get(str(value or ''), str(value or ''))


def not_found(exc):
    """引擎侧「不存在」错误文本归一为 True，供视图映射 404。"""
    text = str(getattr(exc, 'detail', '') or exc or '')
    lowered = text.lower()
    return 'not found' in lowered or '不存在' in text
