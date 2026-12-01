"""拓扑图节点检索与最短路径（只读）。

数据来自引擎 ``topology_graph_service.get_graph`` 的活动节点与链路。
检索只匹配名称、标识与元数据中的标量值；路径按无向图做 BFS 最短跳数，
不修改拓扑、采集或人工确认结果。
"""
from __future__ import annotations

from collections import deque

MAX_SEARCH_LIMIT = 50


def _node_summary(node):
    return {
        'id': str(node.get('id') or ''),
        'node_type': str(node.get('node_type') or ''),
        'display_name': str(node.get('display_name') or ''),
        'canonical_key': str(node.get('canonical_key') or ''),
        'device_id': str(node.get('device_id') or ''),
        'site_id': str(node.get('site_id') or ''),
        'role_identity': str(node.get('role_identity') or ''),
        'status': str(node.get('status') or ''),
        'last_seen': node.get('last_seen'),
    }


def _edge_summary(edge):
    return {
        'id': str(edge.get('id') or ''),
        'source_node_id': str(edge.get('source_node_id') or ''),
        'target_node_id': str(edge.get('target_node_id') or ''),
        'source_interface': str(edge.get('source_interface') or ''),
        'target_interface': str(edge.get('target_interface') or ''),
        'relation_type': str(edge.get('relation_type') or ''),
        'semantic_relation': str(edge.get('semantic_relation') or ''),
        'status': str(edge.get('status') or ''),
        'is_manual': bool(edge.get('is_manual')),
        'evidence_count': int(edge.get('evidence_count') or 0),
    }


def _metadata_values(metadata):
    if not isinstance(metadata, dict):
        return
    for value in metadata.values():
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            yield str(value)
        elif isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, (str, int, float)) and not isinstance(item, bool):
                    yield str(item)


def _node_haystack(node):
    values = [
        node.get('id'),
        node.get('display_name'),
        node.get('canonical_key'),
        node.get('device_id'),
        node.get('site_id'),
        node.get('role_identity'),
        node.get('function'),
        node.get('zone'),
    ]
    values.extend(_metadata_values(node.get('metadata')))
    return [str(value).lower() for value in values if str(value or '').strip()]


def search_nodes(graph, query, limit=20):
    """按关键词匹配节点，返回 NEXORA 兼容的结果结构。"""
    keyword = str(query or '').strip().lower()
    safe_limit = max(1, min(int(limit or 20), MAX_SEARCH_LIMIT))
    if not keyword:
        return {'query': '', 'results_count': 0, 'nodes': []}
    matches = []
    for node in graph.get('nodes') or []:
        if not isinstance(node, dict):
            continue
        if any(keyword in value for value in _node_haystack(node)):
            matches.append(_node_summary(node))
            if len(matches) >= safe_limit:
                break
    return {
        'query': keyword,
        'results_count': len(matches),
        'nodes': matches,
    }


def find_path(graph, source, target):
    """按无向活动链路做 BFS，返回节点与链路交替的路径。"""
    source_id = str(source or '').strip()
    target_id = str(target or '').strip()
    nodes = {
        str(node.get('id')): node
        for node in graph.get('nodes') or []
        if isinstance(node, dict) and node.get('id')
    }
    if source_id not in nodes:
        raise LookupError('起始节点不存在。')
    if target_id not in nodes:
        raise LookupError('目标节点不存在。')

    if source_id == target_id:
        path = [{'type': 'node', 'data': _node_summary(nodes[source_id])}]
        return {
            'source': source_id,
            'target': target_id,
            'hops_count': 1,
            'path': path,
        }

    adjacency = {}
    for edge in graph.get('edges') or []:
        if not isinstance(edge, dict):
            continue
        left = str(edge.get('source_node_id') or '')
        right = str(edge.get('target_node_id') or '')
        if left not in nodes or right not in nodes:
            continue
        adjacency.setdefault(left, []).append((right, edge))
        adjacency.setdefault(right, []).append((left, edge))

    previous = {}
    visited = {source_id}
    queue = deque([source_id])
    found = False
    while queue:
        current = queue.popleft()
        if current == target_id:
            found = True
            break
        for neighbor, edge in adjacency.get(current, []):
            if neighbor in visited:
                continue
            visited.add(neighbor)
            previous[neighbor] = (current, edge)
            queue.append(neighbor)
    if not found:
        raise LookupError('未找到可用路径。')

    chain = []
    current = target_id
    while current != source_id:
        parent, edge = previous[current]
        chain.append((current, edge))
        current = parent
    chain.reverse()

    path = [{'type': 'node', 'data': _node_summary(nodes[source_id])}]
    for node_id, edge in chain:
        path.append({'type': 'edge', 'data': _edge_summary(edge)})
        path.append({'type': 'node', 'data': _node_summary(nodes[node_id])})
    return {
        'source': source_id,
        'target': target_id,
        'hops_count': len(chain) + 1,
        'path': path,
    }