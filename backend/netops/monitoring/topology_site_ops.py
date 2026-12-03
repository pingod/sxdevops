"""拓扑站点卡片（适配层）。

对齐上游 ``GET /topology/sites``：按调用者资源范围返回站点级拓扑概览卡片，
包含设备在线/离线数、链路数、跨站点链路、失效链路、未解析邻居与最近采集
状态。

- 资源范围沿用 ``allowed_resource_scope(asset/view)``，站点与授权设备集合
  同时作为过滤条件，受限账号看不到范围外站点的计数；
- 引擎 ``get_topology_site_summaries`` 自行打开连接，本层只做参数组装与
  白名单投影；
- 卡片不返回租户标识、站点别名或原始观测数据。
"""
from __future__ import annotations

CARD_INT_FIELDS = (
    'device_count', 'online_devices', 'offline_devices', 'link_count',
    'cross_site_links', 'stale_links', 'orphan_devices',
)
CARD_FIELDS = (
    'site_id', 'site_code', 'site_name', 'site_status',
    *CARD_INT_FIELDS,
    'last_discovery_at', 'last_discovery_status',
)


def _project_card(card):
    if not isinstance(card, dict):
        return None
    payload = {}
    for field in CARD_FIELDS:
        value = card.get(field)
        if field in CARD_INT_FIELDS:
            try:
                payload[field] = max(0, int(value or 0))
            except (TypeError, ValueError):
                payload[field] = 0
        elif field in ('last_discovery_at', 'last_discovery_status'):
            payload[field] = '' if value is None else str(value)
        else:
            payload[field] = str(value or '')
    return payload


def list_sites(conn, user) -> dict:
    """返回调用者可见站点的拓扑概览卡片。"""
    from .topology_links_ops import authorized_device_ids, resolve_scope

    actor = user if isinstance(user, dict) else {}
    scope = resolve_scope(conn, actor)
    device_ids = authorized_device_ids(conn, scope)
    tenant_id = None
    site_ids = None
    if scope is not None:
        tenant_id = str(getattr(scope, 'tenant_id', '') or '') or None
        raw_site_ids = getattr(scope, 'site_ids', None)
        if raw_site_ids is not None:
            site_ids = [str(item) for item in raw_site_ids]

    from netops.engine.services.topology_service import get_topology_site_summaries

    cards = get_topology_site_summaries(
        tenant_id=tenant_id,
        site_ids=site_ids,
        device_ids=device_ids,
    )
    items = [
        card for card in (_project_card(item) for item in (cards or [])) if card
    ]
    return {'items': items, 'total': len(items)}
