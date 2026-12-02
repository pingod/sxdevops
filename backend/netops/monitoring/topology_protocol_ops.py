"""拓扑协议证据：OSPF / IS-IS / BGP / 路由表 / 接口描述 / STP 的浏览与按设备采集。

证据本身由引擎 ``topology_protocol_service`` 通过只读 show 命令采集并写入
``topology_protocol_observations``；本模块只做筛选、分页、字段裁剪与采集
结果收敛，不生成拓扑链路，也不返回命令原文或设备凭据。
"""
from __future__ import annotations

import json

TENANT_ID = 'tenant-default'

# 引擎写入的 protocol 值：路由表统一记为 routing。
PROTOCOLS = ('ospf', 'isis', 'bgp', 'routing', 'stp', 'interface_description')

PROTOCOL_LABELS = {
    'ospf': 'OSPF 邻居',
    'isis': 'IS-IS 邻居',
    'bgp': 'BGP 邻居',
    'routing': '路由表',
    'stp': '生成树',
    'interface_description': '接口描述',
}

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200
MAX_DEVICE_ID = 128
MAX_QUERY = 128
MAX_TEXT = 200

# 观测 JSON 中允许返回的元数据键；其余（命令原文等）一律丢弃。
METADATA_KEYS = (
    'category', 'state', 'role', 'instance', 'area', 'level', 'prefix',
    'metric', 'remote_as', 'session_type', 'description',
)

_SELECT = """
SELECT o.id, o.discovery_run_id, o.source_device_id, o.target_device_id,
       o.target_identity, o.target_ip, o.source_interface, o.target_interface,
       o.protocol, o.relation_type, o.direction, o.observation_json,
       o.confidence, o.status, o.first_seen, o.last_seen, o.is_active,
       COALESCE(sd.hostname, '') AS source_hostname,
       COALESCE(sd.ip_address, '') AS source_ip,
       COALESCE(td.hostname, '') AS target_hostname
  FROM topology_protocol_observations o
  LEFT JOIN devices sd ON sd.id = o.source_device_id
  LEFT JOIN devices td ON td.id = o.target_device_id
"""

_FROM = """
  FROM topology_protocol_observations o
  LEFT JOIN devices sd ON sd.id = o.source_device_id
  LEFT JOIN devices td ON td.id = o.target_device_id
"""


def _service():
    from netops.engine.services import topology_protocol_service

    return topology_protocol_service


def _params(params):
    if params is None:
        return {}
    if isinstance(params, dict):
        return params
    return dict(params)


def _text(value, label, max_length):
    text = str(value or '').strip()
    if len(text) > max_length:
        raise ValueError(f'{label}长度不能超过 {max_length} 个字符。')
    return text


def _truthy(value):
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _page(params):
    raw_page = params.get('page')
    if raw_page is None or str(raw_page).strip() == '':
        page = 1
    else:
        try:
            page = int(raw_page)
        except (TypeError, ValueError):
            raise ValueError('page 必须是正整数。') from None
    if page < 1:
        raise ValueError('page 必须是正整数。')
    raw_size = params.get('page_size') or params.get('limit') or DEFAULT_PAGE_SIZE
    try:
        page_size = int(raw_size)
    except (TypeError, ValueError):
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。') from None
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1 到 {MAX_PAGE_SIZE} 之间。')
    return page, page_size


def normalize_filters(params=None):
    """收敛查询参数；未知协议或越界分页直接报 400。"""
    params = _params(params)
    protocol = str(params.get('protocol') or '').strip().lower()
    if protocol == 'all':
        protocol = ''
    if protocol and protocol not in PROTOCOLS:
        raise ValueError('protocol 仅支持：' + '、'.join(PROTOCOLS) + '。')
    page, page_size = _page(params)
    return {
        'protocol': protocol,
        'device_id': _text(
            params.get('device_id') or params.get('source_device_id'),
            'device_id', MAX_DEVICE_ID,
        ),
        'query': _text(params.get('query') or params.get('q'), 'query', MAX_QUERY),
        'include_inactive': _truthy(params.get('include_inactive')),
        'page': page,
        'page_size': page_size,
    }


def _where(filters, *, active_only=False):
    conditions = ['o.tenant_id = ?']
    values = [TENANT_ID]
    if filters.get('protocol'):
        conditions.append('o.protocol = ?')
        values.append(filters['protocol'])
    if filters.get('device_id'):
        conditions.append('o.source_device_id = ?')
        values.append(filters['device_id'])
    if filters.get('query'):
        pattern = f"%{filters['query']}%"
        conditions.append(
            "(o.target_identity LIKE ? OR o.target_ip LIKE ? "
            "OR o.source_device_id LIKE ? OR COALESCE(sd.hostname, '') LIKE ? "
            "OR COALESCE(td.hostname, '') LIKE ?)"
        )
        values.extend([pattern] * 5)
    if active_only:
        conditions.append('o.is_active = 1')
    return ' WHERE ' + ' AND '.join(conditions), values


def _metadata(observation):
    metadata = observation.get('metadata')
    if not isinstance(metadata, dict):
        metadata = {}
    result = {}
    for key in METADATA_KEYS:
        value = metadata.get(key)
        if value in (None, ''):
            continue
        if key == 'description':
            value = str(value)[:MAX_TEXT]
        result[key] = value
    return result


def _record(row):
    item = dict(row)
    try:
        observation = json.loads(item.pop('observation_json', '') or '{}')
    except (TypeError, ValueError):
        observation = {}
    if not isinstance(observation, dict):
        observation = {}
    return {
        'id': item.get('id'),
        'discovery_run_id': item.get('discovery_run_id') or '',
        'source_device_id': item.get('source_device_id') or '',
        'source_hostname': item.get('source_hostname') or '',
        'source_ip': item.get('source_ip') or '',
        'target_device_id': item.get('target_device_id') or '',
        'target_hostname': item.get('target_hostname') or '',
        'target_identity': item.get('target_identity') or '',
        'target_ip': item.get('target_ip') or '',
        'source_interface': item.get('source_interface') or '',
        'target_interface': item.get('target_interface') or '',
        'protocol': item.get('protocol') or '',
        'relation_type': item.get('relation_type') or '',
        'direction': item.get('direction') or '',
        'semantic_relation': observation.get('semantic_relation') or '',
        'confidence': float(item.get('confidence') or 0),
        'status': item.get('status') or '',
        'is_active': bool(item.get('is_active')),
        'first_seen': item.get('first_seen') or '',
        'last_seen': item.get('last_seen') or '',
        'metadata': _metadata(observation),
    }


def build_summary(rows):
    """按协议汇总活动/失效观测；用于列表顶部的统计条。"""
    by_protocol = {}
    for row in rows:
        item = dict(row)
        protocol = str(item.get('protocol') or '')
        bucket = by_protocol.setdefault(protocol, {'active': 0, 'stale': 0})
        if int(item.get('active_count') or 0):
            bucket['active'] += int(item['active_count'])
        if int(item.get('stale_count') or 0):
            bucket['stale'] += int(item['stale_count'])
    items = []
    active_total = 0
    stale_total = 0
    for protocol in PROTOCOLS:
        bucket = by_protocol.get(protocol)
        if not bucket:
            continue
        items.append({
            'protocol': protocol,
            'label': PROTOCOL_LABELS[protocol],
            'active': bucket['active'],
            'stale': bucket['stale'],
        })
        active_total += bucket['active']
        stale_total += bucket['stale']
    return {
        'by_protocol': items,
        'active': active_total,
        'stale': stale_total,
        'total': active_total + stale_total,
    }


def list_evidence(params=None, *, conn):
    """分页返回协议观测证据与按协议汇总。"""
    filters = normalize_filters(params)
    where, values = _where(filters, active_only=not filters['include_inactive'])
    count_row = conn.execute('SELECT COUNT(*) AS total' + _FROM + where, tuple(values)).fetchone()
    total = int((dict(count_row).get('total') if count_row else 0) or 0)
    offset = (filters['page'] - 1) * filters['page_size']
    rows = conn.execute(
        _SELECT + where + ' ORDER BY o.last_seen DESC, o.id ASC LIMIT ? OFFSET ?',
        tuple(values + [filters['page_size'], offset]),
    ).fetchall()
    summary_where, summary_values = _where(filters)
    summary_rows = conn.execute(
        'SELECT o.protocol, '
        'SUM(CASE WHEN o.is_active = 1 THEN 1 ELSE 0 END) AS active_count, '
        'SUM(CASE WHEN o.is_active = 0 THEN 1 ELSE 0 END) AS stale_count'
        + _FROM + summary_where + ' GROUP BY o.protocol',
        tuple(summary_values),
    ).fetchall()
    return {
        'items': [_record(row) for row in rows],
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
        'total_pages': (total + filters['page_size'] - 1) // filters['page_size'],
        'include_inactive': filters['include_inactive'],
        'protocols': [
            {'value': key, 'label': PROTOCOL_LABELS[key]} for key in PROTOCOLS
        ],
        'summary': build_summary(summary_rows),
    }


def collect_evidence(device_id, *, conn):
    """按设备采集一次协议证据并写回观测表。

    采集通过设备凭据执行只读命令，可能耗时较长；结果只包含计数与分类状态。
    """
    device_id = _text(device_id, 'device_id', MAX_DEVICE_ID)
    if not device_id:
        raise ValueError('请提供 device_id。')
    row = conn.execute('SELECT * FROM devices WHERE id = ?', (device_id,)).fetchone()
    device = dict(row) if row else {}
    if not device:
        raise LookupError('设备不存在。')
    try:
        result = _service().collect_protocol_evidence(device)
    except (ValueError, LookupError):
        raise
    except Exception as exc:  # noqa: BLE001 - 统一收敛为中文提示
        raise RuntimeError(
            '协议证据采集失败，请检查设备凭据、平台类型与采集策略。'
        ) from exc
    if not isinstance(result, dict) or not result.get('success'):
        raise RuntimeError('协议证据采集失败，请检查设备凭据、平台类型与采集策略。')
    categories = []
    for item in result.get('categories') or []:
        if not isinstance(item, dict):
            continue
        categories.append({
            'key': str(item.get('key') or ''),
            'success': bool(item.get('success')),
            'count': int(item.get('count') or 0),
            'parse_status': str(item.get('parse_status') or ''),
        })
    return {
        'success': True,
        'device': {
            'id': str(device.get('id') or ''),
            'hostname': str(device.get('hostname') or ''),
            'ip_address': str(device.get('ip_address') or ''),
            'platform': str(device.get('platform') or ''),
        },
        'observations_count': int(result.get('observations_count') or 0),
        'protocols': [str(item) for item in result.get('protocols') or []],
        'categories': categories,
    }
