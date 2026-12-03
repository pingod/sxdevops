"""出口 IP 观测历史（适配层）。

对齐上游 ``GET /monitoring/outbound-egress-events``：引擎在每次出口 IP 快照
或带出口 IP 的手动探测时把观测写入 ``outbound_egress_ip_events``。这里按
``observed_at`` 倒序读取最近若干条事件，左连 ``outbound_probe_nodes`` 补充
节点名称，并逐行白名单投影：

- ``consistent`` / ``public_ip_verified`` 统一转成布尔值；
- ``changed`` 由「上一 IP 与确认 IP 均非空且不同」计算，避免前端重复判断；
- 不返回节点 ``source_ip``、启用状态等内部字段。

只读，不做写操作，也不访问真实网络。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

DEFAULT_LIMIT = 50
MIN_LIMIT = 1
MAX_LIMIT = 200

MAX_ID = 128
MAX_TEXT = 200
MAX_SMALL = 64

ITEM_FIELDS = (
    'id',
    'node_id',
    'node_name',
    'observed_at',
    'previous_ip',
    'confirmed_ip',
    'source_a_ip',
    'source_b_ip',
    'consistent',
    'changed',
    'error_message',
    'public_ip_source',
    'public_ip_verified',
)

_TEXT_FIELDS = {
    'id': MAX_ID,
    'node_id': MAX_ID,
    'node_name': MAX_TEXT,
    'observed_at': MAX_SMALL,
    'previous_ip': MAX_ID,
    'confirmed_ip': MAX_ID,
    'source_a_ip': MAX_ID,
    'source_b_ip': MAX_ID,
    'error_message': MAX_TEXT,
    'public_ip_source': MAX_SMALL,
}

_TRUE_VALUES = {'t', 'true', '1', 'yes', 'y', 'on'}

_QUERY = """
    SELECT e.id, e.node_id, COALESCE(n.node_name, '') AS node_name,
           e.observed_at, e.previous_ip, e.confirmed_ip,
           e.source_a_ip, e.source_b_ip, e.consistent,
           e.error_message, e.public_ip_source, e.public_ip_verified
    FROM outbound_egress_ip_events e
    LEFT JOIN outbound_probe_nodes n ON n.id = e.node_id
    ORDER BY e.observed_at DESC, e.id DESC
    LIMIT ?
"""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _params(params):
    return params if hasattr(params, 'get') else {}


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in _TRUE_VALUES


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def normalize_limit(params=None) -> int:
    raw = _params(params).get('limit')
    if raw in (None, ''):
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f'limit 必须是 {MIN_LIMIT} 到 {MAX_LIMIT} 之间的整数。',
        ) from None
    if value < MIN_LIMIT or value > MAX_LIMIT:
        raise ValueError(f'limit 必须是 {MIN_LIMIT} 到 {MAX_LIMIT} 之间的整数。')
    return value


def _item(row) -> dict[str, Any]:
    row = _row(row)
    payload: dict[str, Any] = {key: row.get(key) for key in ITEM_FIELDS}
    for key, limit in _TEXT_FIELDS.items():
        payload[key] = _text(payload.get(key), limit)
    payload['consistent'] = _bool(row.get('consistent'))
    payload['public_ip_verified'] = _bool(row.get('public_ip_verified'))
    payload['changed'] = bool(
        payload['previous_ip']
        and payload['confirmed_ip']
        and payload['previous_ip'] != payload['confirmed_ip']
    )
    return payload


def egress_events(conn, params=None) -> dict[str, Any]:
    """按观测时间倒序返回最近的出口 IP 观测事件。"""
    limit = normalize_limit(params)
    rows = conn.execute(_QUERY, (limit,)).fetchall()
    items = [_item(row) for row in rows]
    return {
        'items': items,
        'total': len(items),
        'limit': limit,
        'generated_at': _now(),
    }
