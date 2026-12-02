"""配置备份设备覆盖：可备份设备清单与站点/类型/类别/角色树。

对齐引擎 ``config_backup_runner.list_devices_with_backups`` 的口径：
只纳入具备厂商默认备份命令或已发布平台备份动作的网络设备，服务器资产
一律排除；未产生过快照的设备也会返回，便于操作员发起首次备份。
"""
from __future__ import annotations

from functools import lru_cache

NON_SERVER_ASSET_SQL = (
    "LOWER(COALESCE(NULLIF(pa.asset_type, ''), 'network_device')) "
    "NOT IN ('server', 'host', 'physical_server')"
)

PROFILE_ACTION_SQL = """
    EXISTS (
        SELECT 1
        FROM platform_profiles bp
        JOIN platform_releases br
          ON br.id = bp.current_release_id AND br.status = 'PUBLISHED'
        JOIN platform_release_actions ba
          ON ba.release_id = br.id AND ba.action_code = 'get_running_config'
        WHERE bp.id = d.platform_profile_id
          AND UPPER(COALESCE(bp.status, 'ACTIVE')) <> 'ARCHIVED'
    )
"""

SITE_EXPR = "COALESCE(NULLIF(pa.site_id, ''), NULLIF(d.site_id, ''), NULLIF(d.site, ''), '')"
SITE_NAME_EXPR = (
    "COALESCE(NULLIF(s.site_name, ''), NULLIF(s.site_code, ''), "
    "NULLIF(d.site, ''), '未分配站点')"
)
ASSET_TYPE_EXPR = "COALESCE(NULLIF(pa.asset_type, ''), 'network_device')"
DEVICE_CATEGORY_EXPR = (
    "COALESCE(NULLIF(pa.device_category, ''), NULLIF(d.device_category, ''), 'other')"
)
DEVICE_ROLE_EXPR = (
    "COALESCE(NULLIF(pa.device_role, ''), NULLIF(d.role, ''), 'unassigned')"
)

JOINS_SQL = f"""
    LEFT JOIN physical_assets pa ON pa.id = d.asset_id
    LEFT JOIN sites s ON (
        s.id = {SITE_EXPR}
        OR (COALESCE(d.site_id, '') = '' AND (s.site_code = d.site OR s.site_name = d.site))
    )
    LEFT JOIN platform_profiles bp ON bp.id = d.platform_profile_id
    LEFT JOIN config_snapshots cs ON cs.device_id = d.id
"""

SELECT_SQL = f"""
    SELECT d.id, d.hostname, d.ip_address, d.platform, d.vendor,
           d.platform_profile_id, d.status,
           bp.vendor AS backup_profile_vendor,
           bp.platform_code AS backup_profile_platform_code,
           bp.parser_platform AS backup_profile_parser_platform,
           CASE WHEN {PROFILE_ACTION_SQL} THEN 1 ELSE 0 END
               AS has_published_backup_action,
           {SITE_EXPR} AS site_id,
           {SITE_NAME_EXPR} AS site_name,
           COALESCE(NULLIF(s.site_code, ''), '') AS site_code,
           {ASSET_TYPE_EXPR} AS asset_type,
           {DEVICE_CATEGORY_EXPR} AS device_category,
           {DEVICE_ROLE_EXPR} AS device_role,
           COUNT(cs.id) AS backup_count,
           MAX(cs.timestamp) AS latest_backup
    FROM devices d
    {JOINS_SQL}
"""

GROUP_BY_SQL = f"""
    GROUP BY d.id, d.hostname, d.ip_address, d.platform, d.vendor,
             d.platform_profile_id, d.status,
             bp.vendor, bp.platform_code, bp.parser_platform,
             s.site_name, s.site_code, pa.site_id, pa.asset_type,
             pa.device_category, pa.device_role, d.device_category, d.role
    ORDER BY
        CASE WHEN COUNT(cs.id) > 0 THEN 0 ELSE 1 END,
        COALESCE(MAX(cs.timestamp), '') DESC,
        d.hostname
"""

TEXT_FILTERS = ('search', 'site_id', 'asset_type', 'device_category', 'device_role')
MAX_TEXT_LENGTH = 128
MAX_PAGE = 100000
MAX_PAGE_SIZE = 100

PUBLIC_FIELDS = (
    'id', 'hostname', 'ip_address', 'platform', 'status', 'site_id',
    'site_name', 'site_code', 'asset_type', 'device_category',
    'device_role', 'backup_count', 'latest_backup',
)


def _row(row):
    if row is None:
        return {}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@lru_cache(maxsize=1)
def backup_identity():
    """延迟导入引擎的厂商/平台别名与候选判定，避免导入期读取 ``DATABASE_URL``。"""
    from netops.engine.services.config_backup_command_service import (
        CONFIG_BACKUP_DEFAULT_PLATFORM_TOKENS,
        CONFIG_BACKUP_DEFAULT_VENDOR_TOKENS,
        is_config_backup_candidate,
    )

    return (
        tuple(CONFIG_BACKUP_DEFAULT_VENDOR_TOKENS),
        tuple(CONFIG_BACKUP_DEFAULT_PLATFORM_TOKENS),
        is_config_backup_candidate,
    )


def identity_sql():
    """厂商默认命令或平台备份动作任一命中即视为可备份设备。"""
    vendor_tokens, platform_tokens, _checker = backup_identity()
    vendor_conditions = " OR ".join(
        "LOWER(COALESCE(d.vendor, '')) LIKE ?" for _ in vendor_tokens
    )
    platform_conditions = " OR ".join(
        "LOWER(COALESCE(d.platform, '')) LIKE ?" for _ in platform_tokens
    )
    default_identity_sql = (
        f'(({vendor_conditions}) OR '
        "(LOWER(TRIM(COALESCE(d.vendor, ''))) IN ('', 'other') AND "
        f'({platform_conditions})))'
    )
    params = [f'{token}%' for token in vendor_tokens]
    params.extend(f'{token}%' for token in platform_tokens)
    return default_identity_sql, params


def normalize_filters(params):
    """只保留白名单文本过滤项，去空白并限制长度。"""
    filters = {}
    for key in TEXT_FILTERS:
        value = params.get(key) if params is not None else None
        text = str(value or '').strip()
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError(f'{key} 长度不能超过 {MAX_TEXT_LENGTH} 个字符。')
        filters[key] = text
    return filters


def _where_clause(filters, identity, identity_params):
    clauses = [f'(({identity}) OR ({PROFILE_ACTION_SQL}))', NON_SERVER_ASSET_SQL]
    values = list(identity_params)
    site_id = filters.get('site_id') or ''
    if site_id == 'unassigned':
        clauses.append(f"{SITE_EXPR} = ''")
    elif site_id:
        clauses.append(f'{SITE_EXPR} = ?')
        values.append(site_id)
    for key, expr in (
        ('asset_type', ASSET_TYPE_EXPR),
        ('device_category', DEVICE_CATEGORY_EXPR),
        ('device_role', DEVICE_ROLE_EXPR),
    ):
        value = filters.get(key) or ''
        if value:
            clauses.append(f'{expr} = ?')
            values.append(value)
    search = filters.get('search') or ''
    if search:
        fuzzy = f'%{search.lower()}%'
        clauses.append(
            '(LOWER(d.hostname) LIKE ? '
            "OR LOWER(COALESCE(d.ip_address, '')) LIKE ? "
            "OR LOWER(COALESCE(s.site_name, '')) LIKE ?)"
        )
        values.extend([fuzzy, fuzzy, fuzzy])
    return ' WHERE ' + ' AND '.join(clauses), values


def _is_candidate(checker, row):
    try:
        return bool(checker(
            row.get('vendor'),
            row.get('platform'),
            row.get('asset_type'),
            has_published_profile_action=bool(row.get('has_published_backup_action')),
            profile_vendor=row.get('backup_profile_vendor'),
            profile_platform_code=row.get('backup_profile_platform_code'),
            profile_parser_platform=row.get('backup_profile_parser_platform'),
        ))
    except Exception:  # noqa: BLE001 - 单台设备判定失败按不可备份处理
        return False


def _scope_tree(rows):
    """构建站点 → 资产类型 → 设备类别 → 角色树，节点携带筛选分支。"""
    root = {
        'id': 'root', 'kind': 'root', 'label': '全部资产',
        'count': 0, 'branch': {}, 'children': [],
    }

    def find_or_create(parent, node_id, kind, label, branch):
        node = next((item for item in parent['children'] if item['id'] == node_id), None)
        if node is None:
            node = {
                'id': node_id, 'kind': kind, 'label': label or '未分配',
                'count': 0, 'branch': branch, 'children': [],
            }
            parent['children'].append(node)
        node['count'] += 1
        return node

    for row in rows:
        site_id = str(row.get('site_id') or 'unassigned')
        site_name = str(row.get('site_name') or row.get('site_code') or '未分配站点')
        asset_type = str(row.get('asset_type') or 'network_device')
        category = str(row.get('device_category') or 'other')
        role = str(row.get('device_role') or 'unassigned')
        root['count'] += 1
        site = find_or_create(
            root, f'site:{site_id}', 'site', site_name, {'site_id': site_id},
        )
        asset = find_or_create(
            site, f"{site['id']}:type:{asset_type}", 'type', asset_type,
            {'site_id': site_id, 'asset_type': asset_type},
        )
        category_node = find_or_create(
            asset, f"{asset['id']}:category:{category}", 'category', category,
            {
                'site_id': site_id, 'asset_type': asset_type,
                'device_category': category,
            },
        )
        find_or_create(
            category_node, f"{category_node['id']}:role:{role}", 'role', role,
            {
                'site_id': site_id, 'asset_type': asset_type,
                'device_category': category,
                'device_role': '' if role == 'unassigned' else role,
            },
        )
    return [root]


def _options(rows):
    """给前端筛选下拉提供站点/类型/类别/角色及计数。"""

    def collect(kind, key, label_key=None, skip=''):
        counter = {}
        for row in rows:
            value = str(row.get(key) or skip).strip()
            if not value or value == skip:
                continue
            label = str(row.get(label_key) or value) if label_key else value
            entry = counter.setdefault(value, {'value': value, 'label': label, 'count': 0})
            entry['count'] += 1
        return {
            'kind': kind,
            'items': sorted(counter.values(), key=lambda item: (-item['count'], item['value'])),
        }

    return {
        'sites': collect('site', 'site_id', 'site_name'),
        'asset_types': collect('type', 'asset_type'),
        'device_categories': collect('category', 'device_category'),
        'device_roles': collect('role', 'device_role', 'unassigned'),
    }


def _public(row):
    return {key: row.get(key) for key in PUBLIC_FIELDS}


def build_coverage(conn, params=None, *, page=1, page_size=20):
    """查询可备份设备清单，返回分页结果、汇总、筛选选项与站点树。"""
    filters = normalize_filters(params)
    page = min(MAX_PAGE, max(1, _as_int(page, 1)))
    page_size = min(MAX_PAGE_SIZE, max(1, _as_int(page_size, 20)))

    identity, identity_params = identity_sql()
    where_sql, values = _where_clause(filters, identity, identity_params)
    rows = conn.execute(SELECT_SQL + where_sql + GROUP_BY_SQL, tuple(values)).fetchall()

    _vendor_tokens, _platform_tokens, checker = backup_identity()
    eligible = [_row(row) for row in rows]
    eligible = [row for row in eligible if _is_candidate(checker, row)]

    total = len(eligible)
    backed = sum(1 for row in eligible if _as_int(row.get('backup_count')) > 0)
    offset = (page - 1) * page_size
    page_rows = [_public(row) for row in eligible[offset:offset + page_size]]

    return {
        'items': page_rows,
        'total': total,
        'page': page,
        'page_size': page_size,
        'summary': {
            'total': total,
            'backed': backed,
            'unbacked': total - backed,
        },
        'options': _options(eligible),
        'tree': _scope_tree(eligible),
    }
