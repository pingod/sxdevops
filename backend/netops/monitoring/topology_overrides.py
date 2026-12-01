"""拓扑人工覆盖：逐节点全局布局与链路关系确认。"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

TENANT_ID = 'tenant-default'
MAX_LAYOUT_NODES = 2000
RELATION_TYPES = {
    'PHYSICAL', 'HIERARCHICAL', 'PEER', 'HA', 'HA_PEER', 'VRRP_HSRP',
    'STACK', 'IRF', 'CSS', 'VC', 'MLAG_PEER', 'VPC_PEER',
    'L2_NEIGHBOR', 'L3_NEIGHBOR', 'LOGICAL', 'ENDPOINT', 'TUNNEL',
    'WAN', 'INTER_SITE', 'CONTROL', 'OOB', 'BRANCH', 'RING', 'UNKNOWN',
}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _json(value, default):
    try:
        data = json.loads(value or '')
    except (TypeError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _position(value):
    if not isinstance(value, dict):
        raise ValueError('坐标必须是 {x, y} 对象')
    try:
        x = float(value.get('x'))
        y = float(value.get('y'))
    except (TypeError, ValueError):
        raise ValueError('坐标必须是数字') from None
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError('坐标必须是有限数字')
    return {'x': round(x, 2), 'y': round(y, 2), 'manual': 1}


def get_node_layouts(conn):
    rows = conn.execute(
        "SELECT id, layout_override_json FROM topology_nodes "
        "WHERE tenant_id = ? AND COALESCE(layout_override_json, '') <> ''",
        (TENANT_ID,),
    ).fetchall()
    positions = {}
    for raw in rows:
        row = raw if isinstance(raw, dict) else dict(raw)
        position = _json(row.get('layout_override_json'), {})
        if isinstance(position.get('x'), (int, float)) and isinstance(position.get('y'), (int, float)):
            positions[str(row['id'])] = position
    return {'positions': positions, 'total': len(positions)}


def save_node_layouts(conn, data, actor=''):
    payload = data if isinstance(data, dict) else {}
    positions = payload.get('positions')
    if not isinstance(positions, dict) or not positions:
        raise ValueError('positions 必须是非空对象')
    if len(positions) > MAX_LAYOUT_NODES:
        raise ValueError(f'单次最多保存 {MAX_LAYOUT_NODES} 个节点')
    normalized = {str(node_id): _position(value) for node_id, value in positions.items()}
    placeholders = ', '.join('?' for _ in normalized)
    rows = conn.execute(
        f'SELECT id, layout_override_json FROM topology_nodes '
        f'WHERE tenant_id = ? AND id IN ({placeholders})',
        (TENANT_ID, *normalized.keys()),
    ).fetchall()
    found = {str(row['id'] if isinstance(row, dict) else row[0]) for row in rows}
    missing = sorted(node_id for node_id in normalized if node_id not in found)
    if missing:
        raise ValueError(f'拓扑节点不存在: {", ".join(missing[:10])}')
    from netops.engine.services.topology_graph_service import _record_history

    now = _now()
    for raw in rows:
        row = raw if isinstance(raw, dict) else dict(raw)
        node_id = str(row['id'])
        before = _json(row.get('layout_override_json'), {}) or {}
        after = normalized[node_id]
        conn.execute(
            'UPDATE topology_nodes SET layout_override_json = ?, updated_at = ? WHERE id = ?',
            (json.dumps(after, ensure_ascii=False), now, node_id),
        )
        _record_history(
            conn, tenant_id=TENANT_ID, entity_type='node', entity_id=node_id,
            event_type='layout_manual_override', before=before, after=after,
            source='manual', actor=actor,
        )
    conn.commit()
    return {'saved': len(normalized), 'positions': normalized}


def override_edge_relation(conn, edge_id, data, actor=''):
    payload = data if isinstance(data, dict) else {}
    relation = str(payload.get('relation_type') or '').strip().upper()
    relation = {'L2': 'L2_NEIGHBOR', 'L3': 'L3_NEIGHBOR'}.get(relation, relation)
    if relation not in RELATION_TYPES:
        raise ValueError('不支持的拓扑关系类型')
    row = conn.execute(
        'SELECT id, source_node_id, target_node_id, relation_type, semantic_relation, '
        'is_manual, manual_confirmed, metadata_json FROM topology_edges '
        'WHERE id = ? AND tenant_id = ?',
        (str(edge_id), TENANT_ID),
    ).fetchone()
    if not row:
        raise LookupError('拓扑链路不存在')
    edge = row if isinstance(row, dict) else dict(row)
    before = dict(edge)
    metadata = _json(edge.get('metadata_json'), {})
    metadata.update({
        'relation_override_by': actor,
        'relation_override_at': _now(),
    })
    conn.execute(
        'UPDATE topology_edges SET relation_type = ?, semantic_relation = ?, '
        'is_manual = 1, manual_confirmed = 1, metadata_json = ?, updated_at = ? '
        'WHERE id = ? AND tenant_id = ?',
        (relation, relation, json.dumps(metadata, ensure_ascii=False), _now(),
         str(edge_id), TENANT_ID),
    )
    from netops.engine.services.topology_graph_service import _record_history

    after = {**before, 'relation_type': relation, 'semantic_relation': relation,
             'is_manual': 1, 'manual_confirmed': 1}
    _record_history(
        conn, tenant_id=TENANT_ID, entity_type='edge', entity_id=str(edge_id),
        event_type='relation_manual_confirmed', before=before, after=after,
        source='manual', actor=actor, edge_id=str(edge_id),
    )
    conn.commit()
    return {
        'id': str(edge_id),
        'source_node_id': str(edge.get('source_node_id') or ''),
        'target_node_id': str(edge.get('target_node_id') or ''),
        'relation_type': relation,
        'is_manual': True,
        'manual_confirmed': True,
    }
