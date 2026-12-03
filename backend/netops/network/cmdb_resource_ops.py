"""CMDB 统一资源检索与字段权威质量（只读）。

引擎 ``cmdb_service.list_resource_search`` 以 ``devices`` 为资源总体、
``physical_assets`` 提供权威字段；本模块只做请求参数白名单、返回字段投影
与设备标签补充。字段权威质量接口只做只读统计；权威字段回填只由显式的
``backfill-authority`` 接口触发，且仅回填引擎判定的唯一匹配项，避免在浏览
页面时误改台账。
"""
from __future__ import annotations

from . import services as helpers

SEARCH_FIELDS = (
    'all',
    'hostname',
    'asset_tag',
    'serial_number',
    'ip',
    'management_ip',
    'business_ip',
    'vendor',
    'model',
    'platform',
)
SEARCH_MODES = ('fuzzy', 'exact')

# 只读返回字段白名单；引擎返回的任何额外列都不透出。
RESOURCE_FIELDS = (
    'device_id',
    'asset_id',
    'hostname',
    'asset_tag',
    'serial_number',
    'asset_type',
    'device_category',
    'device_role',
    'vendor',
    'model',
    'platform',
    'management_ip',
    'business_ip',
    'online_status',
    'lifecycle_status',
    'site_id',
    'site_code',
    'site_name',
    'device_status',
    'interface_count',
    'link_count',
)
TAG_FIELDS = ('id', 'category', 'code', 'label', 'label_zh', 'color')

ISSUE_LABELS = {
    'site_id_missing': '设备缺少站点 ID',
    'site_id_orphaned': '设备站点 ID 无对应站点',
    'site_name_mismatch': '设备站点名称与站点档案不一致',
    'asset_id_orphaned': '设备资产 ID 无对应台账',
    'asset_device_ip_mismatch': '设备管理 IP 与台账不一致',
    'duplicate_asset_links': '同一台账关联多台设备',
    'ip_missing_interface_id': '地址缺少接口 ID',
    'ip_orphaned_interface_id': '地址接口 ID 无对应接口',
    'topology_missing_interface_id': '链路缺少接口 ID',
    'topology_orphaned_interface_id': '链路接口 ID 无对应接口',
    'duplicate_vrf_names': 'VRF 名称重复',
    'duplicate_site_vlans': '站点内 VLAN 重复',
    'prefix_scope_missing': '前缀缺少租户/VRF/站点范围',
}

ISSUE_ADVICE = {
    'site_id_missing': '先回填 devices.site_id，再冻结 devices.site 文本字段。',
    'site_id_orphaned': '先回填 devices.site_id，再冻结 devices.site 文本字段。',
    'site_name_mismatch': '先回填 devices.site_id，再冻结 devices.site 文本字段。',
    'asset_id_orphaned': '先解决设备与台账的一对多关联和地址不一致，再强制一对一关系。',
    'asset_device_ip_mismatch': '先解决设备与台账的一对多关联和地址不一致，再强制一对一关系。',
    'duplicate_asset_links': '先解决设备与台账的一对多关联和地址不一致，再强制一对一关系。',
    'ip_missing_interface_id': '先回填 ip_addresses.interface_id，再让 interface_name 只作展示。',
    'ip_orphaned_interface_id': '先回填 ip_addresses.interface_id，再让 interface_name 只作展示。',
    'topology_missing_interface_id': '先回填链路源/目的接口 ID，再使用基于接口 ID 的拓扑接口。',
    'topology_orphaned_interface_id': '先回填链路源/目的接口 ID，再使用基于接口 ID 的拓扑接口。',
    'duplicate_vrf_names': '先清理重复命名与缺失范围，再以范围字段作为权威来源。',
    'duplicate_site_vlans': '先清理重复命名与缺失范围，再以范围字段作为权威来源。',
    'prefix_scope_missing': '先清理重复命名与缺失范围，再以范围字段作为权威来源。',
}

SUMMARY_KEYS = ('devices', 'interfaces', 'ip_addresses', 'topology_links', 'issue_count')

# 引擎回填计数器到中文标签的映射；顺序与上游返回一致。
BACKFILL_LABELS = (
    ('devices_site_id', '设备补齐站点 ID'),
    ('ip_addresses_interface_id', '地址补齐接口 ID'),
    ('topology_source_interface_id', '链路源端补齐接口 ID'),
    ('topology_target_interface_id', '链路目标端补齐接口 ID'),
)

MAX_KEYWORD_LENGTH = 128
MAX_ID_LENGTH = 128
MAX_SHORT_LENGTH = 64
MAX_TAG_IDS = 100
MAX_PAGE_SIZE = 500
DEFAULT_PAGE_SIZE = 50


def _text(value, limit, label):
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{label}不能超过 {limit} 个字符')
    return text


def _tag_ids(value):
    """接受数组或逗号/分号/中文逗号分隔的字符串。"""
    if value is None or value == '':
        return []
    if isinstance(value, str):
        normalized = value.replace('，', ',').replace(';', ',')
        raw = normalized.split(',')
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raise ValueError('tag_ids 仅支持数组或逗号分隔字符串')
    values = []
    for item in raw:
        text = str(item or '').strip()
        if not text:
            continue
        if len(text) > MAX_ID_LENGTH:
            raise ValueError(f'标签 ID 不能超过 {MAX_ID_LENGTH} 个字符')
        if text not in values:
            values.append(text)
    if len(values) > MAX_TAG_IDS:
        raise ValueError(f'标签筛选最多 {MAX_TAG_IDS} 个')
    return values


def normalize_search_filters(params):
    """校验并归一资源检索参数；非法值抛 ValueError（映射为 400）。"""
    search_field = _text(params.get('search_field'), MAX_SHORT_LENGTH, '检索字段') or 'all'
    if search_field not in SEARCH_FIELDS:
        raise ValueError('检索字段仅支持 ' + '、'.join(SEARCH_FIELDS))
    search_mode = _text(params.get('search_mode'), MAX_SHORT_LENGTH, '匹配方式') or 'fuzzy'
    if search_mode not in SEARCH_MODES:
        raise ValueError('匹配方式仅支持 fuzzy 或 exact')
    return {
        'q': _text(params.get('q') or params.get('search'), MAX_KEYWORD_LENGTH, '关键词'),
        'search_field': search_field,
        'search_mode': search_mode,
        'site_id': _text(params.get('site_id'), MAX_ID_LENGTH, '站点 ID'),
        'asset_type': _text(params.get('asset_type'), MAX_SHORT_LENGTH, '资产类型') or 'all',
        'device_category': _text(
            params.get('device_category'), MAX_SHORT_LENGTH, '设备类别',
        ),
        'vendor': _text(params.get('vendor'), MAX_KEYWORD_LENGTH, '厂商'),
        'platform': _text(params.get('platform'), MAX_SHORT_LENGTH, '平台'),
        'status': _text(params.get('status'), MAX_SHORT_LENGTH, '在线状态') or 'all',
        'lifecycle_status': _text(
            params.get('lifecycle_status'), MAX_SHORT_LENGTH, '生命周期',
        ) or 'all',
        'tag_ids': _tag_ids(params.get('tag_ids')),
        'tag_match_all': helpers.as_bool(params.get('tag_match_all'), True),
        'page': helpers.int_param(params.get('page'), 1),
        'page_size': helpers.int_param(
            params.get('page_size') or params.get('limit'),
            DEFAULT_PAGE_SIZE,
            maximum=MAX_PAGE_SIZE,
        ),
    }


def _tag_rows(conn, device_ids):
    """批量读取设备标签；空集合不查询。"""
    if not device_ids:
        return {}
    placeholders = ','.join('?' for _ in device_ids)
    rows = conn.execute(
        f"""
        SELECT ta.resource_id AS device_id, td.id, td.category, td.code,
               td.label, td.label_zh, td.color
        FROM tag_assignments ta
        JOIN tag_definitions td ON td.id = ta.tag_id
        WHERE ta.resource_type = 'device'
          AND td.is_active = 1
          AND ta.resource_id IN ({placeholders})
        ORDER BY td.category, td.sort_order, td.code
        """,
        device_ids,
    ).fetchall()
    tag_map = {}
    for row in rows:
        item = row if isinstance(row, dict) else {key: row[key] for key in row.keys()}
        device_id = str(item.pop('device_id') or '')
        tag_map.setdefault(device_id, []).append(
            {field: item.get(field) for field in TAG_FIELDS}
        )
    return tag_map


def project_resources(conn, payload):
    """把引擎分页结果投影为白名单字段并补充设备标签。"""
    items = list(payload.get('items') or [])
    device_ids = [str(item.get('device_id')) for item in items if item.get('device_id')]
    tag_map = _tag_rows(conn, device_ids)
    projected = []
    for item in items:
        row = {field: item.get(field) for field in RESOURCE_FIELDS}
        row['tags'] = tag_map.get(str(item.get('device_id') or ''), [])
        projected.append(row)
    total = int(payload.get('total') or 0)
    page = int(payload.get('page') or 1)
    page_size = int(payload.get('page_size') or DEFAULT_PAGE_SIZE)
    return {
        'items': projected,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': int(payload.get('total_pages') or max(1, -(-total // page_size))),
    }


def project_field_authority(payload):
    """把引擎字段权威统计收敛为中文标签与处置建议。"""
    raw_issues = payload.get('issues') or {}
    issues = []
    advice = []
    for code, count in raw_issues.items():
        number = int(count or 0)
        issues.append({
            'code': code,
            'label': ISSUE_LABELS.get(code, code),
            'count': number,
        })
        if number > 0:
            hint = ISSUE_ADVICE.get(code)
            if hint and hint not in advice:
                advice.append(hint)
    summary = payload.get('summary') or {}
    return {
        'scope': payload.get('scope') or 'cmdb_ipam_field_authority',
        'summary': {key: int(summary.get(key) or 0) for key in SUMMARY_KEYS},
        'issues': issues,
        'recommendations': advice,
        'backfill_exposed': True,
    }


def _as_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def project_backfill_result(payload):
    """把引擎回填结果投影为中文计数与回填后的权威质量。

    只返回聚合计数与质量摘要，不返回任何被修改的台账行、主机名或地址，
    因此调用方不会拿到敏感明细。
    """
    payload = payload if isinstance(payload, dict) else {}
    updated = payload.get('updated') or {}
    if not isinstance(updated, dict):
        updated = {}
    items = []
    changed = 0
    for key, label in BACKFILL_LABELS:
        count = _as_int(updated.get(key))
        changed += count
        items.append({'key': key, 'label': label, 'count': count})
    return {
        'updated': items,
        'changed': changed,
        'quality': project_field_authority(payload.get('quality') or {}),
    }


def project_tenants(rows):
    """租户记录只保留展示字段。"""
    return [
        {
            'id': str(item.get('id') or ''),
            'name': str(item.get('name') or ''),
            'description': str(item.get('description') or ''),
        }
        for item in (rows or [])
        if item.get('id')
    ]
