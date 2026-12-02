"""前缀网络类型批量分类与分类统计。

引擎 ``ipam_service.batch_update_subnet_network_type`` 在单事务内为选中的
前缀写入人工网络类型（同时置 ``manual_override`` 与
``classification_status='manual'``），``prefix_discovery_service`` 的
``get_prefix_classification_summary`` 汇总自动/人工/未分类/混合/冲突等计数。

本适配层负责：

- 按调用者资源范围解析可见前缀集合并做授权断言；
- 校验网络类型枚举、ID 列表与修订号映射；
- 统计结果按可见范围收敛，并做字段白名单。

不返回租户内部标识，也不透出引擎原始异常。
"""
from __future__ import annotations

from typing import Any

MAX_ITEMS = 200
MAX_ID = 128

# 与引擎 ``ipam_service.PREFIX_NETWORK_TYPES`` 保持一致。
NETWORK_TYPES = (
    'management', 'server', 'user', 'user_access', 'network_service',
    'unclassified', 'wireless', 'voice', 'dmz', 'transit', 'loopback',
    'wan', 'vpn', 'storage', 'vip', 'p2p', 'container',
)

_SUMMARY_FIELDS = (
    'total', 'auto_count', 'manual_count', 'unclassified_count', 'mixed_count',
    'conflict_count', 'reuse_count', 'address_space_pending_count',
    'pending_duplicate_group_count', 'pending_duplicate_record_count',
    'stale_count',
)


def _service():
    from netops.engine.services import ipam_service

    return ipam_service


def _discovery_service():
    from netops.engine.services import prefix_discovery_service

    return prefix_discovery_service


def _row_get(row, key):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def normalize_network_type(value) -> str:
    """校验网络类型枚举；未知值抛 ``ValueError``。"""
    text = str(value or '').strip().lower()
    if not text:
        raise ValueError('network_type 不能为空。')
    if text not in NETWORK_TYPES:
        raise ValueError('不支持的网络类型。')
    return text


def normalize_ids(values) -> list[str]:
    """归一化前缀 ID 列表：去空白、去重并限制数量。"""
    if not isinstance(values, (list, tuple)):
        raise ValueError('ids 必须是前缀 ID 数组。')
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw or '').strip()
        if not text:
            raise ValueError('ids 不能包含空值。')
        if len(text) > MAX_ID:
            raise ValueError(f'前缀 ID 长度不能超过 {MAX_ID} 个字符。')
        if text in seen:
            continue
        seen.add(text)
        cleaned.append(text)
    if not cleaned:
        raise ValueError('ids 不能为空。')
    if len(cleaned) > MAX_ITEMS:
        raise ValueError(f'单次最多处理 {MAX_ITEMS} 个前缀。')
    return cleaned


def normalize_revisions(raw, ids: list[str]) -> dict[str, int] | None:
    """把 ``expected_revisions`` 归一化为 ``{id: int}``，并要求与 ids 完全一致。"""
    if raw in (None, '', {}):
        return None
    if not isinstance(raw, dict):
        raise ValueError('expected_revisions 必须是 {前缀 ID: 修订号} 对象。')
    normalized: dict[str, int] = {}
    for key, value in raw.items():
        prefix_id = str(key or '').strip()
        if not prefix_id:
            raise ValueError('expected_revisions 不能包含空 ID。')
        try:
            revision = int(value)
        except (TypeError, ValueError):
            raise ValueError('expected_revisions 的修订号必须是整数。') from None
        if revision < 1:
            raise ValueError('expected_revisions 的修订号必须大于等于 1。')
        normalized[prefix_id] = revision
    if set(normalized) != set(ids):
        raise ValueError('expected_revisions 必须与 ids 一一对应。')
    return normalized


def resolve_visible_prefix_ids(conn, user) -> list[str] | None:
    """按调用者资源范围解析可见前缀集合；``None`` 表示不受限。"""
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    scope = allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')
    if scope.site_ids is None and scope.device_group_ids is None:
        return None
    if not scope.site_ids:
        # 设备组授权无法映射到前缀，按失败关闭处理。
        return []
    placeholders = ','.join('?' for _ in scope.site_ids)
    clauses = [f"NULLIF(p.site_id, '') IN ({placeholders})"]
    params: list[Any] = list(scope.site_ids)
    if scope.tenant_id:
        clauses.append('p.tenant_id = ?')
        params.append(scope.tenant_id)
    rows = conn.execute(
        'SELECT p.id FROM prefixes p WHERE ' + ' AND '.join(clauses), tuple(params),
    ).fetchall()
    visible = {str(_row_get(row, 'id') or '').strip() for row in rows or []}
    visible.discard('')
    return sorted(visible)


def classification_summary(conn, user, *, site='all', status='all', q='', family='all'):
    """按可见前缀范围返回分类统计。"""
    visible = resolve_visible_prefix_ids(conn, user)
    payload = _discovery_service().get_prefix_classification_summary(
        site=str(site or 'all') or 'all',
        status=str(status or 'all') or 'all',
        q=str(q or ''),
        family=str(family or 'all') or 'all',
        allowed_prefix_ids=visible,
    )
    summary = {field: int((payload or {}).get(field) or 0) for field in _SUMMARY_FIELDS}
    summary['scope_limited'] = visible is not None
    return summary


def _assert_visible(ids: list[str], visible: list[str] | None) -> None:
    if visible is None:
        return
    allowed = set(visible)
    for prefix_id in ids:
        if prefix_id not in allowed:
            raise PermissionError('当前账号没有部分所选前缀的分类权限。')


def batch_set_network_type(conn, user, actor, ids, network_type, expected_revisions=None):
    """批量设置人工网络类型；返回引擎结果的白名单视图。"""
    normalized_type = normalize_network_type(network_type)
    normalized_ids = normalize_ids(ids)
    revisions = normalize_revisions(expected_revisions, normalized_ids)
    visible = resolve_visible_prefix_ids(conn, user)
    _assert_visible(normalized_ids, visible)
    result = _service().batch_update_subnet_network_type(
        normalized_ids,
        normalized_type,
        expected_revisions=revisions,
        audit_context={
            'actor_username': str(actor or ''),
            'actor_role': str((user or {}).get('role') or ''),
        },
    )
    payload = result if isinstance(result, dict) else {}
    return {
        'updated': int(payload.get('updated') or 0),
        'network_type': payload.get('network_type') or normalized_type,
        'ids': [str(value) for value in (payload.get('ids') or normalized_ids)],
    }
