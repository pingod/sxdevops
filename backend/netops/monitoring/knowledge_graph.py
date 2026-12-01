"""网络知识图谱：只读浏览、节点搜索与路径追踪。

数据来自引擎 ``graph_service.GraphService``，覆盖设备、接口、VLAN、VRF、
前缀、IP 地址、路由与网络终端。适配层只做类型/上限校验、结果裁剪与摘要，
不修改图谱、拓扑或任何业务表。
"""
from __future__ import annotations

NODE_TYPES = (
    'device',
    'interface',
    'vlan',
    'vrf',
    'prefix',
    'ip_address',
    'route',
    'endpoint',
)
DEFAULT_NODE_LIMIT = 1000
MAX_NODE_LIMIT = 5000
DEFAULT_SEARCH_LIMIT = 20
MAX_SEARCH_LIMIT = 200
MAX_QUERY_LENGTH = 128


def _service():
    from netops.engine.services.graph_service import GraphService

    return GraphService()


def _types(params):
    getlist = getattr(params, 'getlist', None)
    if callable(getlist):
        chunks = getlist('types')
    else:
        raw = params.get('types') if hasattr(params, 'get') else None
        chunks = [raw] if raw else []
    normalized = []
    for chunk in chunks:
        for item in str(chunk or '').split(','):
            value = item.strip().lower()
            if not value:
                continue
            if value not in NODE_TYPES:
                raise ValueError(
                    '不支持的节点类型：' + value + '；可选值：' + '、'.join(NODE_TYPES) + '。'
                )
            if value not in normalized:
                normalized.append(value)
    return normalized or None


def _limit(raw, default, maximum):
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数。')
    if value < 1 or value > maximum:
        raise ValueError(f'limit 必须在 1–{maximum} 之间。')
    return value


def _counts(nodes):
    counts = {node_type: 0 for node_type in NODE_TYPES}
    for node in nodes:
        node_type = str((node or {}).get('type') or '')
        if node_type:
            counts[node_type] = counts.get(node_type, 0) + 1
    return counts


def graph(params):
    """返回按类型过滤、按节点上限裁剪后的图谱与计数。"""
    types = _types(params)
    limit = _limit(
        params.get('limit') if hasattr(params, 'get') else None,
        DEFAULT_NODE_LIMIT,
        MAX_NODE_LIMIT,
    )
    payload = _service().get_graph(types_filter=types) or {}
    nodes = [node for node in payload.get('nodes') or [] if isinstance(node, dict)]
    edges = [edge for edge in payload.get('edges') or [] if isinstance(edge, dict)]
    limited_nodes = nodes[:limit]
    visible = {node.get('id') for node in limited_nodes}
    visible_edges = [
        edge for edge in edges
        if edge.get('source') in visible and edge.get('target') in visible
    ]
    return {
        'nodes': limited_nodes,
        'edges': visible_edges,
        'node_count': len(nodes),
        'edge_count': len(edges),
        'returned_node_count': len(limited_nodes),
        'returned_edge_count': len(visible_edges),
        'counts': _counts(nodes),
        'types': types or list(NODE_TYPES),
        'limit': limit,
        'truncated': len(nodes) > len(limited_nodes),
    }


def _match_values(node):
    values = [node.get('id'), node.get('name'), node.get('label')]
    properties = node.get('properties')
    if isinstance(properties, dict):
        for value in properties.values():
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                values.append(value)
    return [str(value).lower() for value in values if str(value or '').strip()]


def search(params):
    """按关键词匹配节点 ID、名称与属性值，结果数量受限。"""
    query = str(params.get('q') if hasattr(params, 'get') else '').strip()
    if not query:
        raise ValueError('搜索关键词不能为空。')
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f'搜索关键词不能超过 {MAX_QUERY_LENGTH} 个字符。')
    types = _types(params)
    limit = _limit(
        params.get('limit') if hasattr(params, 'get') else None,
        DEFAULT_SEARCH_LIMIT,
        MAX_SEARCH_LIMIT,
    )
    payload = _service().get_graph(types_filter=types) or {}
    keyword = query.lower()
    matches = [
        node for node in payload.get('nodes') or []
        if isinstance(node, dict)
        and any(keyword in value for value in _match_values(node))
    ]
    return {
        'query': query,
        'results_count': len(matches),
        'returned_count': min(len(matches), limit),
        'limit': limit,
        'types': types or list(NODE_TYPES),
        'nodes': matches[:limit],
    }


def path(data):
    """按无向图做 BFS，返回节点与边交替的路径。"""
    data = data if isinstance(data, dict) else {}
    source = str(data.get('source') or '').strip()
    target = str(data.get('target') or '').strip()
    if not source or not target:
        raise ValueError('source 与 target 不能为空。')
    result = _service().find_path(source, target) or []
    if not result:
        raise LookupError('知识图谱中未找到起点与终点之间的路径。')
    nodes = [item.get('data') for item in result if item.get('type') == 'node']
    edges = [item.get('data') for item in result if item.get('type') == 'edge']
    return {
        'source': source,
        'target': target,
        'hops_count': len(edges),
        'nodes': nodes,
        'edges': edges,
        'path': result,
    }