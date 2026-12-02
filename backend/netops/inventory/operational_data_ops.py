"""设备运营数据采集：分类选择、结果裁剪与中文错误收敛。

引擎 ``operational_data_service.collect_operational_data`` 通过 SSH/SNMP 执行
只读 show 命令，把接口、邻居、路由、设备环境等输出解析成结构化记录。这里只做
参数校验、输出裁剪与异常收敛，避免把引擎原始返回（可能包含超大日志或内部字段）
直接透传给前端。
"""
from __future__ import annotations

import math
from datetime import date, datetime, time
from typing import Any

from netops.core.db import engine_connection

MAX_CATEGORIES = 12
MAX_RECORDS = 500
MAX_RAW_OUTPUTS = 3
MAX_RAW_CHARS = 2000
MAX_TEXT = 500
MAX_COMMANDS = 20
MAX_FIELDS = 24

AUTH_ROLES = ('auto', 'admin', 'normal')
DEFAULT_AUTH_ROLE = 'auto'

# 分组顺序即页面展示顺序；分类键与引擎 SUPPORTED_CATEGORIES 保持一致。
CATEGORY_GROUPS = (
    ('基础信息', ('version', 'uptime', 'clock', 'environment', 'fan', 'power')),
    (
        '接口与邻居',
        ('interfaces', 'interface_description', 'neighbors', 'transceiver', 'eth_trunk', 'stack'),
    ),
    ('二层', ('vlan', 'mac_table', 'stp')),
    (
        '三层与路由',
        ('arp', 'routing_table', 'bgp', 'bgp_routes', 'ospf', 'eigrp', 'isis', 'rip', 'bfd'),
    ),
    ('运维日志', ('ntp', 'logs')),
)

CATEGORY_LABELS = {
    'version': '版本信息',
    'uptime': '运行时长',
    'clock': '时钟',
    'environment': '环境温湿度',
    'fan': '风扇',
    'power': '电源',
    'interfaces': '接口状态',
    'interface_description': '接口描述',
    'neighbors': 'LLDP 邻居',
    'transceiver': '光模块',
    'eth_trunk': '链路聚合',
    'stack': '堆叠',
    'vlan': 'VLAN',
    'mac_table': 'MAC 表',
    'stp': '生成树',
    'arp': 'ARP 表',
    'routing_table': '路由表',
    'bgp': 'BGP 邻居',
    'bgp_routes': 'BGP 路由',
    'ospf': 'OSPF 邻居',
    'eigrp': 'EIGRP 邻居',
    'isis': 'IS-IS 邻居',
    'rip': 'RIP',
    'bfd': 'BFD 会话',
    'ntp': 'NTP',
    'logs': '运行日志',
}

CATEGORY_GROUP_MAP = {
    key: group for group, keys in CATEGORY_GROUPS for key in keys
}
SUPPORTED_CATEGORIES = tuple(key for _, keys in CATEGORY_GROUPS for key in keys)
DEFAULT_CATEGORIES = (
    'version', 'uptime', 'interfaces', 'neighbors', 'arp', 'mac_table', 'vlan',
)


def _service():
    from netops.engine.services import operational_data_service

    return operational_data_service


def _device_row(device_id):
    with engine_connection() as conn:
        row = conn.execute('SELECT * FROM devices WHERE id = ?', (device_id,)).fetchone()
    return dict(row) if row else {}


def _clean_categories(value):
    if value is None or value == '':
        raise ValueError('请选择至少一个运营数据分类。')
    if isinstance(value, str):
        items = value.split(',')
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        raise ValueError('categories 必须是分类数组。')
    result = []
    for item in items:
        key = str(item or '').strip().lower()
        if key and key not in result:
            result.append(key)
    if not result:
        raise ValueError('请选择至少一个运营数据分类。')
    invalid = [key for key in result if key not in SUPPORTED_CATEGORIES]
    if invalid:
        raise ValueError(f'不支持的分类：{"、".join(invalid)}。')
    if len(result) > MAX_CATEGORIES:
        raise ValueError(f'一次最多采集 {MAX_CATEGORIES} 个分类。')
    return result


def _clean_auth_role(value):
    role = str(value or DEFAULT_AUTH_ROLE).strip().lower()
    if role not in AUTH_ROLES:
        raise ValueError('auth_role 只接受 auto、admin 或 normal。')
    return role


def _clean_bool(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _bounded_text(value, limit=MAX_TEXT):
    return str(value or '').strip()[:limit]


def _json_safe(value, depth=0):
    """把引擎记录收敛成可安全 JSON 化的值，并限制嵌套深度与长度。"""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        return value[:1000]
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode('utf-8', errors='replace')[:1000]
    if depth >= 6:
        return _bounded_text(value)
    if isinstance(value, dict):
        result = {}
        for key, item in list(value.items())[:60]:
            result[str(key)[:64]] = _json_safe(item, depth + 1)
        return result
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item, depth + 1) for item in list(value)[:200]]
    return _bounded_text(value)


def _int_value(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _category_payload(item, include_raw):
    key = str(item.get('key') or '').strip()
    if not key:
        return None
    records = item.get('records')
    records = records if isinstance(records, list) else []
    record_total = max(_int_value(item.get('count'), len(records)), len(records))
    safe_records = [_json_safe(record) for record in records[:MAX_RECORDS]]
    fields = []
    for record in safe_records[:MAX_RECORDS]:
        if not isinstance(record, dict):
            continue
        for field in record:
            if field not in fields:
                fields.append(field)
            if len(fields) >= MAX_FIELDS:
                break
        if len(fields) >= MAX_FIELDS:
            break
    payload = {
        'key': key,
        'label': CATEGORY_LABELS.get(key, key),
        'group': CATEGORY_GROUP_MAP.get(key, ''),
        'success': bool(item.get('success')),
        'count': record_total,
        'record_total': record_total,
        'truncated': record_total > MAX_RECORDS,
        'records': safe_records,
        'fields': fields,
        'commands': [
            _bounded_text(command, 240)
            for command in (item.get('commands') or [])[:MAX_COMMANDS]
        ],
        'parser': _bounded_text(item.get('parser'), 120),
        'parse_status': _bounded_text(item.get('parse_status'), 60),
        'source': _bounded_text(item.get('source') or 'ssh', 40),
    }
    for field in ('error_code', 'error', 'message'):
        if item.get(field):
            payload[field] = _bounded_text(item.get(field))
    if include_raw:
        outputs = []
        for raw in (item.get('raw_outputs') or [])[:MAX_RAW_OUTPUTS]:
            if not isinstance(raw, dict):
                continue
            outputs.append({
                'command': _bounded_text(raw.get('command'), 240),
                'output': _bounded_text(raw.get('output'), MAX_RAW_CHARS),
                'truncated': len(str(raw.get('output') or '')) > MAX_RAW_CHARS,
            })
        payload['raw_outputs'] = outputs
    return payload


def _payload(device, result, categories, auth_role, include_raw):
    result = result if isinstance(result, dict) else {}
    items = []
    for item in result.get('categories') or []:
        if not isinstance(item, dict):
            continue
        if str(item.get('key') or '').strip() not in categories:
            continue
        payload = _category_payload(item, include_raw)
        if payload:
            items.append(payload)
    order = {key: index for index, key in enumerate(categories)}
    items.sort(key=lambda item: order.get(item['key'], len(order)))
    summary = {
        'requested_categories': list(categories),
        'category_count': len(items),
        'successful_categories': sum(1 for item in items if item['success']),
        'failed_categories': sum(1 for item in items if not item['success']),
        'total_records': sum(item['count'] for item in items),
        'returned_records': sum(len(item['records']) for item in items),
        'truncated_categories': [
            item['key'] for item in items if item['truncated']
        ],
    }
    return {
        'device': {
            'id': device.id,
            'hostname': device.hostname,
            'ip_address': device.ip_address,
            'platform': device.platform,
        },
        'collected_at': _json_safe(result.get('collected_at') or ''),
        'categories': items,
        'summary': summary,
        'auth_role': auth_role,
        'include_raw': include_raw,
    }


def collect(device, data=None):
    """按分类采集设备运营数据；只返回裁剪后的结构化结果。

    引擎按设备凭据执行只读命令，不接收平台账号口令；审计由视图写事件墙。
    """
    data = data if isinstance(data, dict) else {}
    categories = _clean_categories(data.get('categories'))
    auth_role = _clean_auth_role(data.get('auth_role'))
    include_raw = _clean_bool(data.get('include_raw'))
    row = _device_row(device.id)
    if not row:
        raise LookupError('设备不存在。')
    try:
        result = _service().collect_operational_data(
            dict(row),
            categories=list(categories),
            auth_role=auth_role,
        )
    except ValueError as exc:
        raise ValueError(f'运营数据采集失败：{_bounded_text(exc)}') from exc
    except (TimeoutError, ConnectionError, OSError) as exc:
        raise TimeoutError('设备连接失败或超时，请检查凭据与网络连通性。') from exc
    except Exception as exc:  # noqa: BLE001 - 统一收敛为引擎错误
        raise RuntimeError(
            '运营数据采集失败，请检查设备凭据、平台类型与采集策略。'
        ) from exc
    return _payload(device, result, categories, auth_role, include_raw)