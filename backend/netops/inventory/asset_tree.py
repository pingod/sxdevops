"""物理资产分类树（只读）。

对齐引擎 ``assets.asset_tree`` 的口径：按「站点 → 资产类型 → 设备类别 →
在线状态」把 ``physical_assets`` 分组计数，作为资产分类树的树源。
本仓库不做引擎的 ``allowed_resource_scope`` 行级范围裁剪（DRF 侧已由
``netops.device.view`` 统一鉴权），因此这里只做聚合计数。

树的每个节点只带分类键与计数，不含任何资产明细列，因此不会带出密码、
SNMP community、Vault 路径或主机密钥指纹。
"""
from __future__ import annotations

from datetime import datetime, timezone

UNASSIGNED_SITE_ID = 'unassigned'
UNASSIGNED_SITE_LABEL = '未分配站点'
OTHER_TYPE_LABEL = '其他类型'
OTHER_CATEGORY_LABEL = '未分类'

SITE_EXPR = (
    "COALESCE(NULLIF(TRIM(pa.site_id), ''), 'unassigned')"
)
SITE_LABEL_EXPR = (
    "COALESCE(NULLIF(TRIM(s.site_name), ''), NULLIF(TRIM(s.site_code), ''), "
    "'未分配站点')"
)
TYPE_EXPR = "COALESCE(NULLIF(TRIM(pa.asset_type), ''), 'other')"
CATEGORY_EXPR = "COALESCE(NULLIF(TRIM(pa.device_category), ''), 'other')"
ONLINE_STATUS_EXPR = (
    "LOWER(COALESCE(NULLIF(TRIM(d.status), ''), CASE "
    "WHEN LOWER(COALESCE(pa.status, '')) = 'active' THEN 'online' "
    "WHEN LOWER(COALESCE(pa.status, '')) IN "
    "('inactive', 'maintenance', 'decommissioned') THEN 'offline' "
    "ELSE 'pending' END))"
)

STATUS_ORDER = ('online', 'offline', 'pending', 'unknown')
TYPE_LABELS = {
    'server': '服务器',
    'network_device': '网络设备',
    'other': OTHER_TYPE_LABEL,
}
CATEGORY_LABELS = {
    'other': OTHER_CATEGORY_LABEL,
}
STATUS_LABELS = {
    'online': '在线',
    'offline': '离线',
    'pending': '待确认',
    'unknown': '未知',
}

TREE_SQL = f'''
    SELECT {SITE_EXPR} AS site_id,
           {SITE_LABEL_EXPR} AS site_label,
           {TYPE_EXPR} AS asset_type,
           {CATEGORY_EXPR} AS device_category,
           {ONLINE_STATUS_EXPR} AS online_status,
           COUNT(DISTINCT pa.id) AS asset_count
      FROM physical_assets pa
      LEFT JOIN sites s ON s.id = pa.site_id
      LEFT JOIN devices d ON d.asset_id = pa.id
     GROUP BY 1, 2, 3, 4, 5
'''


def _row(row):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _as_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0


def _text(value):
    return str(value or '').strip()


def _status_rank(value):
    try:
        return STATUS_ORDER.index(value)
    except ValueError:
        return len(STATUS_ORDER)


def _node(node_id, kind, label, count, children=None, branch=None):
    payload = {
        'id': node_id,
        'kind': kind,
        'label': label,
        'count': count,
        'children': children or [],
    }
    if branch is not None:
        payload['branch'] = branch
    return payload


def type_label(value):
    return TYPE_LABELS.get(value, value or OTHER_TYPE_LABEL)


def category_label(value):
    return CATEGORY_LABELS.get(value, value or OTHER_CATEGORY_LABEL)


def status_label(value):
    return STATUS_LABELS.get(value, value or '未知')


def build_tree(conn, now=None):
    """按站点/类型/类别/在线状态聚合，返回 ``{items, total, generated_at}``。"""
    rows = [_row(row) for row in conn.execute(TREE_SQL).fetchall()]

    sites = {}
    total = 0
    for item in rows:
        count = _as_int(item.get('asset_count'))
        if count <= 0:
            continue
        site_id = _text(item.get('site_id')) or UNASSIGNED_SITE_ID
        site_label = _text(item.get('site_label')) or UNASSIGNED_SITE_LABEL
        asset_type = _text(item.get('asset_type')).lower() or 'other'
        category = _text(item.get('device_category')).lower() or 'other'
        status = _text(item.get('online_status')).lower()
        if status not in STATUS_ORDER:
            status = 'unknown'

        site = sites.setdefault(site_id, {
            'label': site_label, 'count': 0, 'types': {},
        })
        site['count'] += count
        type_node = site['types'].setdefault(asset_type, {
            'count': 0, 'categories': {},
        })
        type_node['count'] += count
        category_node = type_node['categories'].setdefault(category, {
            'count': 0, 'statuses': {},
        })
        category_node['count'] += count
        category_node['statuses'][status] = (
            category_node['statuses'].get(status, 0) + count
        )
        total += count

    items = []
    for site_id, site in sites.items():
        type_nodes = []
        for asset_type, type_node in site['types'].items():
            category_nodes = []
            for category, category_node in type_node['categories'].items():
                status_nodes = [
                    _node(
                        f'{site_id}:{asset_type}:{category}:{status}',
                        'online_status', status_label(status), count,
                    )
                    for status, count in sorted(
                        category_node['statuses'].items(),
                        key=lambda pair: (_status_rank(pair[0]), pair[0]),
                    )
                ]
                category_nodes.append(_node(
                    f'{site_id}:{asset_type}:{category}',
                    'device_category',
                    category_label(category),
                    category_node['count'],
                    status_nodes,
                ))
            type_nodes.append(_node(
                f'{site_id}:{asset_type}',
                'asset_type',
                type_label(asset_type),
                type_node['count'],
                category_nodes,
                branch={'site_id': site_id, 'asset_type': asset_type},
            ))
        items.append(_node(
            site_id,
            'site',
            site['label'],
            site['count'],
            type_nodes,
            branch={'site_id': site_id, 'asset_type': ''},
        ))

    items.sort(key=lambda node: (
        node['id'] == UNASSIGNED_SITE_ID,
        node['label'],
        node['id'],
    ))
    return {
        'items': items,
        'total': total,
        'generated_at': (
            (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
        ),
    }
