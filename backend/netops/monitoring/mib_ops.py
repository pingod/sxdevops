"""SNMP MIB 资源库浏览。

列表、统计、详情、OID 节点检索与符号目录复用引擎 ``snmp_mib_service``；
空库时用 ``snmp_preset_service`` 补齐内置标准/厂商 MIB。适配层只做参数
校验、字段白名单与节点截断，不解析 MIB 原文，也不返回 MIB 文件内容。
"""
from __future__ import annotations

MAX_SEARCH = 128
MAX_VENDOR = 64
MAX_STATUS = 32
MAX_ID = 64
MAX_QUERY = 128
MIN_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 40
MAX_PAGE = 100000
MAX_NODES = 500
MAX_DESCRIPTION = 500
DEFAULT_NODE_LIMIT = 50
MAX_NODE_LIMIT = 200
STATUSES = ('parsed', 'zero_node', 'failed', 'unresolved_oid')
SCOPES = ('all', 'node')
CATEGORIES = ('public', 'private')

_LIST_FIELDS = (
    'id', 'name', 'vendor', 'filename', 'file_size', 'node_count',
    'source_type', 'parse_status', 'parse_error', 'parser_version',
    'created_at', 'updated_at',
)
_DETAIL_FIELDS = (
    'id', 'name', 'vendor', 'filename', 'file_size', 'node_count',
    'source_type', 'description', 'source_id', 'source_commit',
    'relative_path', 'sha256', 'parse_status', 'parse_error',
    'parser_version', 'import_run_id', 'module_oid', 'is_active',
    'created_at', 'updated_at',
)
_NODE_FIELDS = (
    'id', 'mib_id', 'mib_name', 'vendor', 'source_type', 'node_name', 'oid',
    'syntax_type', 'access_type', 'status', 'description', 'recommended_mode',
    'recommended_counter_bits',
)


def _service():
    from netops.engine.services import snmp_mib_service

    return snmp_mib_service


def _preset():
    from netops.engine.services import snmp_preset_service

    return snmp_preset_service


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
    if page > MAX_PAGE:
        raise ValueError(f'page 不能超过 {MAX_PAGE}。')
    raw_size = params.get('page_size')
    if raw_size is None or raw_size == '':
        page_size = DEFAULT_PAGE_SIZE
    else:
        try:
            page_size = int(raw_size)
        except (TypeError, ValueError):
            raise ValueError('page_size 必须是 10 到 100 的整数。') from None
    if page_size < MIN_PAGE_SIZE or page_size > MAX_PAGE_SIZE:
        raise ValueError('page_size 必须是 10 到 100 的整数。')
    return page, page_size


def _status(value):
    text = _text(value, 'status', MAX_STATUS).lower()
    if text and text not in STATUSES:
        raise ValueError('status 仅支持 parsed、zero_node、failed 或 unresolved_oid。')
    return text


def _scope(value):
    text = _text(value, 'scope', 16).lower() or 'all'
    if text not in SCOPES:
        raise ValueError('scope 仅支持 all 或 node。')
    return text


def _category(value):
    text = _text(value, 'category', 16).lower() or 'public'
    if text not in CATEGORIES:
        raise ValueError('category 仅支持 public 或 private。')
    return text


def _allowed_vendors(category):
    """私有分类只放行已登记的网络与安全厂商，避免任意厂商名穿透。"""
    if category != 'private':
        return None
    from netops.engine.services.snmp_vendor_registry import (
        ASSET_NETWORK_VENDORS,
        ASSET_SECURITY_VENDORS,
    )

    return [*ASSET_NETWORK_VENDORS, *ASSET_SECURITY_VENDORS]


def _node_limit(value):
    if value is None or value == '':
        return DEFAULT_NODE_LIMIT
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是 1 到 200 的整数。') from None
    if limit < 1 or limit > MAX_NODE_LIMIT:
        raise ValueError('limit 必须是 1 到 200 的整数。')
    return limit


def _count(row):
    if row is None:
        return 0
    if isinstance(row, (tuple, list)):
        return int(row[0] or 0)
    try:
        return int(row['total'] or 0)
    except (KeyError, TypeError):
        return int(row[0] or 0)


def _ensure_seeded(conn):
    """空库时补齐内置 MIB，避免首次访问看到空资源库。"""
    row = conn.execute('SELECT COUNT(*) AS total FROM snmp_mibs').fetchone()
    if _count(row) == 0:
        _preset().seed_builtin_mibs()


def _pick(row, fields):
    if not isinstance(row, dict):
        return {}
    return {key: row.get(key) for key in fields if key in row}


def _trim_text(value, limit=MAX_DESCRIPTION):
    if not isinstance(value, str):
        return value
    return value[:limit]


def list_mibs(params=None, conn=None):
    """分页返回 MIB 模块与仓库统计。"""
    params = _params(params)
    search = _text(params.get('search'), 'search', MAX_SEARCH)
    vendor = _text(params.get('vendor'), 'vendor', MAX_VENDOR)
    status = _status(params.get('status'))
    page, page_size = _page_params(params)
    _ensure_seeded(conn)
    service = _service()
    items, total = service.list_mibs_page(
        conn, search=search, vendor=vendor, page=page,
        page_size=page_size, status=status,
    )
    stats = service.get_mib_repository_stats(
        conn, search=search, vendor=vendor, status=status,
    )
    return {
        'items': [_pick(item, _LIST_FIELDS) for item in items or []],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'stats': stats if isinstance(stats, dict) else {},
    }


def get_mib(mib_id, conn=None):
    """返回模块元数据与截断后的 OID 符号节点。"""
    mib_id = _text(mib_id, 'mib_id', MAX_ID)
    if not mib_id:
        raise ValueError('mib_id 不能为空。')
    data = _service().get_mib_detail(conn, mib_id)
    if not data:
        raise LookupError('MIB 模块不存在。')
    raw_nodes = data.get('nodes')
    if not isinstance(raw_nodes, list):
        raw_nodes = []
    nodes = []
    for node in raw_nodes:
        picked = _pick(node, _NODE_FIELDS)
        if 'description' in picked:
            picked['description'] = _trim_text(picked['description'])
        nodes.append(picked)
    result = _pick(data, _DETAIL_FIELDS)
    if 'description' in result:
        result['description'] = _trim_text(result['description'])
    result['nodes'] = nodes[:MAX_NODES]
    result['node_total'] = len(nodes)
    result['truncated'] = len(nodes) > MAX_NODES
    result['resolved_node_count'] = int(data.get('resolved_node_count') or 0)
    result['unresolved_node_count'] = int(data.get('unresolved_node_count') or 0)
    return result


def search_nodes(params=None, conn=None):
    """跨 MIB 模块检索 OID 符号节点。"""
    params = _params(params)
    query = _text(params.get('query'), 'query', MAX_QUERY)
    if not query:
        raise ValueError('query 不能为空。')
    vendor = _text(params.get('vendor'), 'vendor', MAX_VENDOR)
    mib_id = _text(params.get('mib_id'), 'mib_id', MAX_ID)
    scope = _scope(params.get('scope'))
    limit = _node_limit(params.get('limit'))
    _ensure_seeded(conn)
    items = _service().search_mib_nodes(
        conn, query=query, vendor=vendor, mib_id=mib_id,
        limit=limit, scope=scope,
    )
    picked = []
    for item in items or []:
        node = _pick(item, _NODE_FIELDS)
        if 'description' in node:
            node['description'] = _trim_text(node['description'])
        picked.append(node)
    return {
        'items': picked,
        'total': len(picked),
        'query': query,
        'scope': scope,
        'limit': limit,
    }


def list_nodes(params=None, conn=None):
    """分页返回符号目录：public 只含标准库，private 只含注册厂商库。"""
    params = _params(params)
    query = _text(params.get('q'), 'q', MAX_QUERY)
    vendor = _text(params.get('vendor'), 'vendor', MAX_VENDOR)
    category = _category(params.get('category'))
    page, page_size = _page_params(params)
    allowed_vendors = _allowed_vendors(category)
    _ensure_seeded(conn)
    service = _service()
    total = service.count_mib_nodes(
        conn, query=query, vendor=vendor, category=category,
        allowed_vendors=allowed_vendors,
    )
    items = service.search_mib_nodes(
        conn, query=query, vendor=vendor, limit=page_size,
        offset=(page - 1) * page_size, category=category,
        allowed_vendors=allowed_vendors,
    )
    vendors = service.list_mib_node_vendors(
        conn, category=category, allowed_vendors=allowed_vendors,
    )
    picked = []
    for item in items or []:
        node = _pick(item, _NODE_FIELDS)
        if 'description' in node:
            node['description'] = _trim_text(node['description'])
        picked.append(node)
    return {
        'items': picked,
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
        'category': category,
        'vendor': vendor,
        'query': query,
        'vendors': [str(name) for name in vendors or [] if str(name or '').strip()],
    }


def delete_module(mib_id, conn=None):
    """删除 MIB 模块及其符号节点，返回模块名与释放节点数。"""
    mib_id = _text(mib_id, 'mib_id', MAX_ID)
    if not mib_id:
        raise ValueError('mib_id 不能为空。')
    service = _service()
    detail = service.get_mib_detail(conn, mib_id)
    if not detail:
        raise LookupError('MIB 模块不存在。')
    name = str(detail.get('name') or '')
    raw_nodes = detail.get('nodes')
    released = len(raw_nodes) if isinstance(raw_nodes, list) else int(detail.get('node_count') or 0)
    if not service.delete_mib(conn, mib_id):
        raise LookupError('MIB 模块不存在。')
    conn.commit()
    return {'id': mib_id, 'name': name, 'released_nodes': released}


def reset_builtin():
    """重建内置标准/厂商 MIB，返回重建模块数。"""
    return {'count': int(_preset().reset_builtin_mibs() or 0)}