"""服务器资产只读查询。

``physical_assets`` 同时保存网络设备与服务器。本模块只做只读检索：
显式列出允许返回的列，绝不返回密码、SNMP community、Vault 路径或
主机密钥指纹等敏感字段。
"""
from __future__ import annotations

DEFAULT_ASSET_TYPE = 'server'
MAX_KEYWORD_LENGTH = 128
MAX_PAGE_SIZE = 200

# 只读返回列白名单；新增列必须同时确认不含敏感信息。
ASSET_COLUMNS = (
    'id',
    'asset_type',
    'asset_tag',
    'serial_number',
    'vendor',
    'model',
    'hostname',
    'site_id',
    'rack',
    'rack_unit',
    'rack_id',
    'rack_position',
    'rack_mount_kind',
    'rack_location_status',
    'management_ip',
    'business_ip',
    'device_role',
    'vlan',
    'uplink_switch',
    'uplink_port',
    'status',
    'purchase_date',
    'warranty_expiry',
    'department',
    'notes',
    'created_at',
    'updated_at',
    'lifecycle_status',
    'platform',
    'connection_method',
    'credential_id',
    'admin_credential_id',
    'snmp_credential_id',
    'credential_source',
    'is_managed',
    'device_category',
    'function',
    'zone',
    'power_watts',
    'u_height',
    'planned_start_u',
    'asset_origin',
    'source_type',
    'last_confirmed_at',
    'last_observed_at',
    'management_port',
    'snmp_port',
    'winrm_enabled',
    'winrm_port',
    'auth_model',
    'requires_strict_audit',
)

# 明确禁止外泄的列；测试会断言这些列名不出现在 SELECT 语句里。
SECRET_COLUMNS = (
    'password',
    'normal_password',
    'admin_password',
    'enable_password',
    'snmp_community',
    'vault_path',
    'winrm_cert_fingerprint',
    'ssh_host_key_fingerprint',
    'takeover_exempt_reason',
)

SORT_FIELDS = {
    'hostname': "COALESCE(pa.hostname, '')",
    'management_ip': "COALESCE(pa.management_ip, '')",
    'asset_tag': "COALESCE(pa.asset_tag, '')",
    'vendor': "COALESCE(pa.vendor, '')",
    'model': "COALESCE(pa.model, '')",
    'updated_at': "COALESCE(pa.updated_at, '')",
}

KEYWORD_COLUMNS = (
    'pa.hostname',
    'pa.asset_tag',
    'pa.serial_number',
    'pa.management_ip',
    'pa.business_ip',
    'pa.model',
    'pa.vendor',
)

_SELECT_LIST = ',\n               '.join(
    f'pa.{column} AS {column}' for column in ASSET_COLUMNS
)

_SELECT_SQL = f"""
        SELECT {_SELECT_LIST},
               COALESCE(s.site_code, '') AS site_code,
               COALESCE(s.site_name, '') AS site_name,
               (SELECT d.id FROM devices d WHERE d.asset_id = pa.id LIMIT 1) AS device_id
          FROM physical_assets pa
          LEFT JOIN sites s ON s.id = pa.site_id
"""

# 允许返回的键：白名单列 + 联表字段；即使驱动返回了额外列也会被裁掉。
_RESPONSE_KEYS = frozenset(ASSET_COLUMNS) | {'site_code', 'site_name', 'device_id'}


def _text(value):
    return str(value or '').strip()


def _truthy(value):
    return _text(value).lower() in {'1', 'true', 'yes', 'on'}


def _bool_or_none(value):
    text = _text(value).lower()
    if text in {'1', 'true', 'yes', 'on'}:
        return True
    if text in {'0', 'false', 'no', 'off'}:
        return False
    return None


def _int(value, default):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def normalize_filters(params):
    """把查询参数收敛成只含白名单键的过滤条件。"""
    params = params or {}
    asset_type = _text(params.get('asset_type')).lower() or DEFAULT_ASSET_TYPE
    if asset_type == 'all':
        asset_type = ''
    keyword = _text(params.get('keyword') or params.get('search'))[:MAX_KEYWORD_LENGTH]
    sort_key = _text(params.get('sort_key'))
    if sort_key not in SORT_FIELDS:
        sort_key = 'hostname'
    direction = _text(params.get('sort_direction')).lower()
    return {
        'asset_type': asset_type,
        'keyword': keyword,
        'site_id': _text(params.get('site_id')),
        'status': _text(params.get('status')),
        'lifecycle_status': _text(params.get('lifecycle_status')),
        'vendor': _text(params.get('vendor')),
        'device_role': _text(params.get('device_role')),
        'is_managed': _bool_or_none(params.get('is_managed')),
        'sort_key': sort_key,
        'sort_direction': 'desc' if direction == 'desc' else 'asc',
        'page_size': max(1, min(_int(params.get('page_size') or params.get('limit'), 20), MAX_PAGE_SIZE)),
    }


def _where(filters):
    conditions = []
    params = []
    if filters.get('asset_type'):
        conditions.append("COALESCE(NULLIF(pa.asset_type, ''), 'other') = ?")
        params.append(filters['asset_type'])
    if filters.get('site_id'):
        conditions.append('pa.site_id = ?')
        params.append(filters['site_id'])
    if filters.get('status'):
        conditions.append('pa.status = ?')
        params.append(filters['status'])
    if filters.get('lifecycle_status'):
        conditions.append('pa.lifecycle_status = ?')
        params.append(filters['lifecycle_status'])
    if filters.get('device_role'):
        conditions.append('pa.device_role = ?')
        params.append(filters['device_role'])
    if filters.get('vendor'):
        conditions.append('LOWER(COALESCE(pa.vendor, \'\')) = LOWER(?)')
        params.append(filters['vendor'])
    is_managed = filters.get('is_managed')
    if is_managed is not None:
        conditions.append('COALESCE(pa.is_managed, 0) = ?')
        params.append(1 if is_managed else 0)
    keyword = filters.get('keyword')
    if keyword:
        conditions.append(
            '(' + ' OR '.join(f'COALESCE({column}, \'\') ILIKE ?' for column in KEYWORD_COLUMNS) + ')'
        )
        params.extend([f'%{keyword}%'] * len(KEYWORD_COLUMNS))
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ''
    return where, params


def _row_dict(row, allowed=None):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        data = {key: row[key] for key in row.keys()}
    else:
        data = dict(row)
    if allowed is not None:
        data = {key: value for key, value in data.items() if key in allowed}
    return data


def _scalar(row):
    if row is None:
        return ''
    if hasattr(row, 'keys'):
        keys = list(row.keys())
        return row[keys[0]] if keys else ''
    try:
        return row[0]
    except (IndexError, KeyError, TypeError):
        return ''


def _distinct_values(conn, sql):
    rows = conn.execute(sql).fetchall()
    seen = []
    for row in rows:
        value = _text(_scalar(row))
        if value and value not in seen:
            seen.append(value)
    return seen


def list_assets(conn, filters, offset=0, limit=20):
    """分页列出服务器资产；返回 ``items/total`` 与分页元数据。"""
    where, params = _where(filters)
    total_row = conn.execute(
        f'SELECT COUNT(*) AS cnt FROM physical_assets pa{where}', params,
    ).fetchone()
    total = int(_scalar(total_row) or 0)
    order_column = SORT_FIELDS[filters['sort_key']]
    prefix = '-' if filters['sort_direction'] == 'desc' else ''
    order_sql = f"{order_column} {'DESC' if prefix else 'ASC'}, pa.id"
    rows = conn.execute(
        f'{_SELECT_SQL}{where} ORDER BY {order_sql} LIMIT ? OFFSET ?',
        params + [limit, offset],
    ).fetchall()
    items = [_row_dict(row, _RESPONSE_KEYS) for row in rows]
    return {
        'items': items,
        'total': total,
        'offset': offset,
        'limit': limit,
    }


def get_asset(conn, asset_id):
    """按 ID 读取单个资产；不存在时返回 ``None``。"""
    normalized = _text(asset_id)
    if not normalized:
        return None
    row = conn.execute(f'{_SELECT_SQL} WHERE pa.id = ?', [normalized]).fetchone()
    item = _row_dict(row, _RESPONSE_KEYS)
    return item or None


def list_options(conn):
    """筛选下拉选项：资产类型、状态、生命周期、厂商与站点。"""
    asset_types = _distinct_values(
        conn,
        "SELECT DISTINCT COALESCE(NULLIF(asset_type, ''), 'other') AS value "
        'FROM physical_assets ORDER BY value',
    )
    statuses = _distinct_values(
        conn,
        "SELECT DISTINCT status AS value FROM physical_assets "
        "WHERE COALESCE(NULLIF(status, ''), '') <> '' ORDER BY value",
    )
    lifecycle_statuses = _distinct_values(
        conn,
        "SELECT DISTINCT lifecycle_status AS value FROM physical_assets "
        "WHERE COALESCE(NULLIF(lifecycle_status, ''), '') <> '' ORDER BY value",
    )
    vendors = _distinct_values(
        conn,
        "SELECT DISTINCT vendor AS value FROM physical_assets "
        "WHERE COALESCE(NULLIF(vendor, ''), '') <> '' ORDER BY value",
    )
    site_rows = conn.execute(
        'SELECT id, site_code, site_name FROM sites ORDER BY site_name, id',
    ).fetchall()
    sites = [
        {
            'id': _text(item.get('id')),
            'site_code': _text(item.get('site_code')),
            'site_name': _text(item.get('site_name')),
        }
        for item in (_row_dict(row) for row in site_rows)
        if _text(item.get('id'))
    ]
    return {
        'asset_types': asset_types,
        'statuses': statuses,
        'lifecycle_statuses': lifecycle_statuses,
        'vendors': vendors,
        'sites': sites,
        'default_asset_type': DEFAULT_ASSET_TYPE,
    }
