"""监控网络设备服务端分页列表（适配层）。

对齐上游三个只读端点：

- ``GET /monitoring/network-devices``：监控页左侧设备清单，只取网络设备，
  在 SQL 层完成站点/在线状态/关键词筛选与分页，并返回站点下拉选项与
  在线/离线计数；
- ``GET /monitoring/network-device-search``：设备选择器搜索，在线优先排序，
  用 ``LIMIT limit + 1`` 判定 ``has_more``；
- ``GET /monitoring/search-devices``：在线设备关键词搜索（主机名 / IP）。

三个接口都先按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛，
再用 ``device_scope_predicate`` 拼站点/设备组范围条件；网络设备谓词排除
服务器类平台、``device_category``/``role`` 与 ``physical_assets.asset_type``
中的 server 资产。行按白名单投影，丢弃租户标识、设备凭据与引擎内部字段。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

MIN_PAGE = 1
MAX_PAGE = 100000
DEFAULT_PAGE_SIZE = 30
MIN_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100

DEFAULT_SEARCH_LIMIT = 100
MIN_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 200

DEFAULT_ONLINE_LIMIT = 20
MIN_ONLINE_LIMIT = 1
MAX_ONLINE_LIMIT = 50

MAX_QUERY = 120
MAX_ID = 128
MAX_TEXT = 200
MAX_SMALL = 64

ALL = 'all'
STATUS_FILTERS = (ALL, 'online', 'offline')

NETWORK_PREDICATE = """
    LOWER(COALESCE(d.platform, '')) NOT LIKE '%linux%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%ubuntu%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%centos%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%debian%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%redhat%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%rocky%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%alma%'
    AND LOWER(COALESCE(d.platform, '')) NOT LIKE '%server%'
    AND LOWER(COALESCE(d.device_category, '')) NOT LIKE '%server%'
    AND LOWER(COALESCE(d.role, '')) NOT LIKE '%server%'
    AND LOWER(COALESCE(pa.asset_type, '')) NOT LIKE '%server%'
"""

SITE_ID_EXPR = "COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''), '')"
SITE_NAME_EXPR = (
    "COALESCE(NULLIF(s.site_name, ''), "
    "CASE WHEN SUBSTR(COALESCE(d.site, ''), 1, 5) = 'site-' THEN '' "
    "ELSE COALESCE(d.site, '') END, {site_id_expr}, '')"
).format(site_id_expr=SITE_ID_EXPR)

_FROM = (
    'FROM devices d '
    'LEFT JOIN physical_assets pa ON pa.id = d.asset_id '
    'LEFT JOIN sites s ON s.id = d.site_id'
)

NETWORK_ITEM_FIELDS = (
    'id',
    'hostname',
    'ip_address',
    'platform',
    'status',
    'compliance',
    'role',
    'device_category',
    'model',
    'version',
    'sys_name',
    'site_id',
    'site',
)

SELECTOR_ITEM_FIELDS = (
    'id',
    'hostname',
    'ip_address',
    'platform',
    'status',
    'model',
    'version',
)

ONLINE_ITEM_FIELDS = (
    'id',
    'hostname',
    'ip_address',
    'platform',
    'role',
    'site',
    'status',
    'device_category',
)


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _row_get(row, key, default=None):
    if row is None:
        return default
    if isinstance(row, dict):
        return row.get(key, default)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def _params(params):
    return params if hasattr(params, 'get') else {}


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _scope_parts(conn, user):
    from netops.engine.services.rack_scope_service import (
        RackScope, device_scope_predicate,
    )

    scope = _scope(conn, user)
    predicate, predicate_params = device_scope_predicate(
        RackScope(
            tenant_id=scope.tenant_id,
            site_ids=scope.site_ids,
            device_group_ids=scope.device_group_ids,
        ),
        device_alias='d',
    )
    clauses: list[str] = []
    values: list[Any] = []
    if predicate:
        clauses.append(predicate)
        values.extend(predicate_params)
    if scope.tenant_id:
        clauses.append('s.tenant_id = ?')
        values.append(str(scope.tenant_id))
    return clauses, values, scope


def _bounded_int(params, key, default, minimum, maximum, message) -> int:
    raw = params.get(key)
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(message) from None
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(message)
    return value


def _query(params, *, required: bool = False) -> str:
    raw = params.get('q')
    if raw is not None and len(str(raw).strip()) > MAX_QUERY:
        raise ValueError(f'q 长度不能超过 {MAX_QUERY} 个字符。')
    value = _text(raw, MAX_QUERY)
    if required and not value:
        raise ValueError('q 不能为空。')
    return value


def _site_filter(params) -> str:
    raw = params.get('site_id')
    if raw is not None and len(str(raw).strip()) > MAX_QUERY:
        raise ValueError(f'site_id 长度不能超过 {MAX_QUERY} 个字符。')
    value = _text(raw, MAX_QUERY)
    return '' if value.lower() in ('', ALL) else value


def _status_filter(params) -> str:
    value = _text(params.get('status'), MAX_SMALL).lower() or ALL
    if value not in STATUS_FILTERS:
        raise ValueError('status 仅支持 all、online 或 offline。')
    return value


def _pagination(params) -> tuple[int, int]:
    page = _bounded_int(
        params, 'page', 1, MIN_PAGE, MAX_PAGE,
        f'page 必须是 {MIN_PAGE} 到 {MAX_PAGE} 之间的整数。',
    )
    page_size = _bounded_int(
        params, 'page_size', DEFAULT_PAGE_SIZE, MIN_PAGE_SIZE, MAX_PAGE_SIZE,
        f'page_size 必须是 {MIN_PAGE_SIZE} 到 {MAX_PAGE_SIZE} 之间的整数。',
    )
    return page, page_size


def _search_limit(params, default, minimum, maximum, message) -> int:
    return _bounded_int(params, 'limit', default, minimum, maximum, message)


def _where(scope_clauses, scope_params, query, site) -> tuple[str, list[Any]]:
    clauses = ['(' + NETWORK_PREDICATE.strip() + ')']
    params: list[Any] = list(scope_params)
    clauses.extend(scope_clauses)
    if query:
        pattern = f'%{query}%'
        clauses.append(
            "(LOWER(COALESCE(d.hostname, '')) LIKE LOWER(?) "
            "OR LOWER(COALESCE(d.ip_address, '')) LIKE LOWER(?))"
        )
        params.extend([pattern, pattern])
    if site:
        clauses.append(f'{SITE_ID_EXPR} = ?')
        params.append(site)
    return ' AND '.join(clauses), params


def _status_counts(conn, where, params) -> dict[str, int]:
    row = conn.execute(
        f"""
        SELECT
            SUM(CASE WHEN LOWER(COALESCE(d.status, '')) = 'online'
                     THEN 1 ELSE 0 END) AS online_count,
            SUM(CASE WHEN LOWER(COALESCE(d.status, '')) <> 'online'
                     THEN 1 ELSE 0 END) AS offline_count
        {_FROM}
        WHERE {where}
        """,
        tuple(params),
    ).fetchone()
    return {
        'online': _int(_row_get(row, 'online_count')),
        'offline': _int(_row_get(row, 'offline_count')),
    }


def _site_options(conn, where, params) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT {SITE_ID_EXPR} AS id,
               {SITE_NAME_EXPR} AS name,
               COUNT(*) AS device_count
        {_FROM}
        WHERE {where}
        GROUP BY {SITE_ID_EXPR}, {SITE_NAME_EXPR}
        HAVING {SITE_ID_EXPR} <> ''
        ORDER BY LOWER({SITE_NAME_EXPR}) ASC
        """,
        tuple(params),
    ).fetchall()
    options = []
    for row in rows:
        option_id = _text(_row_get(row, 'id'), MAX_ID)
        if not option_id:
            continue
        options.append({
            'id': option_id,
            'name': _text(_row_get(row, 'name'), MAX_TEXT) or option_id,
            'device_count': _int(_row_get(row, 'device_count')),
        })
    return options


_TEXT_FIELDS = {
    'id': MAX_ID,
    'hostname': MAX_TEXT,
    'ip_address': MAX_ID,
    'platform': MAX_SMALL,
    'status': MAX_SMALL,
    'site_id': MAX_ID,
    'site': MAX_TEXT,
    'role': MAX_TEXT,
    'device_category': MAX_TEXT,
    'model': MAX_TEXT,
    'version': MAX_TEXT,
    'sys_name': MAX_TEXT,
    'compliance': MAX_TEXT,
}


def _item(row, fields=NETWORK_ITEM_FIELDS) -> dict[str, Any]:
    row = _row(row)
    payload = {key: row.get(key) for key in fields}
    for key, limit in _TEXT_FIELDS.items():
        if key in payload:
            payload[key] = _text(payload[key], limit)
    return payload


def network_devices(conn, user, params=None) -> dict[str, Any]:
    """分页返回授权范围内的网络设备清单。"""
    params = _params(params)
    query = _query(params)
    site = _site_filter(params)
    status_filter = _status_filter(params)
    page, page_size = _pagination(params)
    scope_clauses, scope_params, scope = _scope_parts(conn, user)
    where, where_params = _where(scope_clauses, scope_params, query, site)

    counts = _status_counts(conn, where, where_params)
    if status_filter == 'online':
        total = counts['online']
    elif status_filter == 'offline':
        total = counts['offline']
    else:
        total = counts['online'] + counts['offline']
    site_options = _site_options(conn, where, where_params)

    status_clauses = [where]
    status_params = list(where_params)
    if status_filter == 'online':
        status_clauses.append("LOWER(COALESCE(d.status, '')) = 'online'")
    elif status_filter == 'offline':
        status_clauses.append("LOWER(COALESCE(d.status, '')) <> 'online'")
    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT d.id, d.hostname, d.ip_address, d.platform, d.status,
               d.compliance, d.role, d.device_category, d.model, d.version,
               d.sys_name,
               {SITE_ID_EXPR} AS site_id,
               {SITE_NAME_EXPR} AS site
        {_FROM}
        WHERE {' AND '.join(status_clauses)}
        ORDER BY LOWER(COALESCE(d.hostname, '')) ASC, d.id ASC
        LIMIT ? OFFSET ?
        """,
        tuple(status_params) + (page_size, offset),
    ).fetchall()

    return {
        'items': [_item(row) for row in rows],
        'total': total,
        'page': page,
        'page_size': page_size,
        'pages': (total + page_size - 1) // page_size if total else 0,
        'query': query,
        'site_id': site or ALL,
        'status': status_filter,
        'site_options': site_options,
        'status_counts': counts,
        'scope_limited': _scope_limited(scope),
        'generated_at': _now(),
    }


def network_device_search(conn, user, params=None) -> dict[str, Any]:
    """设备选择器搜索：在线优先，``LIMIT limit + 1`` 判定是否还有更多。"""
    params = _params(params)
    query = _query(params, required=True)
    limit = _search_limit(
        params, DEFAULT_SEARCH_LIMIT, MIN_SEARCH_LIMIT, MAX_SEARCH_LIMIT,
        f'limit 必须是 {MIN_SEARCH_LIMIT} 到 {MAX_SEARCH_LIMIT} 之间的整数。',
    )
    scope_clauses, scope_params, scope = _scope_parts(conn, user)
    where, where_params = _where(scope_clauses, scope_params, query, '')
    rows = conn.execute(
        f"""
        SELECT d.id, d.hostname, d.ip_address, d.platform, d.status,
               d.model, d.version
        {_FROM}
        WHERE {where}
        ORDER BY CASE WHEN LOWER(COALESCE(d.status, '')) = 'online'
                      THEN 0 ELSE 1 END,
                 LOWER(COALESCE(d.hostname, '')), d.id
        LIMIT ?
        """,
        tuple(where_params) + (limit + 1,),
    ).fetchall()
    has_more = len(rows) > limit
    return {
        'items': [
            _item(row, SELECTOR_ITEM_FIELDS) for row in rows[:limit]
        ],
        'query': query,
        'limit': limit,
        'has_more': has_more,
        'scope_limited': _scope_limited(scope),
    }


def search_devices(conn, user, params=None) -> dict[str, Any]:
    """在线设备关键词搜索（主机名 / IP），用于轻量选择器。"""
    params = _params(params)
    query = _query(params)
    limit = _search_limit(
        params, DEFAULT_ONLINE_LIMIT, MIN_ONLINE_LIMIT, MAX_ONLINE_LIMIT,
        f'limit 必须是 {MIN_ONLINE_LIMIT} 到 {MAX_ONLINE_LIMIT} 之间的整数。',
    )
    scope_clauses, scope_params, scope = _scope_parts(conn, user)
    if not query:
        return {
            'items': [],
            'query': '',
            'limit': limit,
            'scope_limited': _scope_limited(scope),
        }
    where = ["LOWER(COALESCE(d.status, '')) = 'online'"]
    where.extend(scope_clauses)
    pattern = f'%{query}%'
    where.append(
        "(LOWER(COALESCE(d.hostname, '')) LIKE LOWER(?) "
        "OR LOWER(COALESCE(d.ip_address, '')) LIKE LOWER(?))"
    )
    params_values = list(scope_params) + [pattern, pattern]
    rows = conn.execute(
        f"""
        SELECT d.id, d.hostname, d.ip_address, d.platform, d.role,
               COALESCE(NULLIF(s.site_name, ''),
                        CASE WHEN SUBSTR(COALESCE(d.site, ''), 1, 5) = 'site-'
                             THEN '' ELSE COALESCE(d.site, '') END,
                        '') AS site,
               d.status, d.device_category
        FROM devices d
        LEFT JOIN sites s ON s.id = d.site_id
        WHERE {' AND '.join(where)}
        ORDER BY LOWER(COALESCE(d.hostname, '')) ASC, d.id ASC
        LIMIT ?
        """,
        tuple(params_values) + (limit,),
    ).fetchall()
    return {
        'items': [_item(row, ONLINE_ITEM_FIELDS) for row in rows],
        'query': query,
        'limit': limit,
        'scope_limited': _scope_limited(scope),
    }
