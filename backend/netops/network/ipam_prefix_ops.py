"""IPAM 前缀可用建议、删除预检与范围完整性审计（只读适配层）。

对齐引擎 ``ipam_service`` 的四个只读函数：

- ``get_next_available_ip_details``：按地址池可选范围给出下一个可用主机地址
  与待复核发现数；``pool_id`` 只接受当前前缀地址空间内已启用的地址池。
- ``get_next_available_prefix``：给出指定长度下第一个未被占用的子前缀。
- ``preview_delete_subnet``：删除前统计地址、地址池、VIP、租约与子前缀依赖，
  并给出是否可删；引擎的英文阻断项在这里翻译为中文。
- ``audit_ipam_scope_integrity``：审计地址/地址池/VIP 的地址空间不一致、
  未归属地址空间的历史前缀与重复历史 CIDR。

四个引擎函数各自打开连接、不接受 ``conn``，因此视图只借用连接解析当前账号
的可见前缀集合（``prefix_classification_ops.resolve_visible_prefix_ids``），
再调用引擎函数。设备组授权无法映射到前缀时按失败关闭处理（空集合）。

本模块只做参数校验、可见性断言、字段白名单与中文错误收敛，不返回租户、
地址空间 ID、VRF、网关、管理 IP、凭据或引擎原始异常。
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone

from . import prefix_classification_ops

MAX_ID = 128
MAX_DETAIL_ROWS = 200

_SUMMARY_FIELDS = (
    'prefix_ip_space_mismatch_count',
    'prefix_pool_space_mismatch_count',
    'prefix_vip_space_mismatch_count',
    'unmapped_legacy_prefix_count',
    'duplicate_legacy_cidr_count',
)

_POOL_ERROR_MESSAGES = (
    ('before selecting a Pool', '前缀尚未归属地址空间，不能按地址池计算可用地址。'),
    ('not active in this address space', '所选地址池在该地址空间中未启用。'),
    ('policy is pending confirmation', '所选地址池策略待确认，暂不可分配。'),
    ('does not allow local allocation', '所选地址池不允许本地分配。'),
    ('range is not contained by this Prefix', '所选地址池范围不在该前缀内。'),
)

_BLOCKER_PATTERNS = (
    (re.compile(r'active formal IP address'), '前缀下还有 {count} 个在用正式地址'),
    (re.compile(r'IP pool'), '前缀下还有 {count} 个地址池'),
    (re.compile(r'VIP record'), '前缀下还有 {count} 条 VIP 记录'),
    (re.compile(r'DHCP lease'), '前缀下还有 {count} 条关联地址池的 DHCP 租约'),
)


def _text(value, limit=MAX_ID) -> str:
    return str(value or '').strip()[:limit]


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _row_get(row, key):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def _timestamp(now=None) -> str:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()


def _service():
    from netops.engine.services import ipam_service

    return ipam_service


def normalize_prefix_id(value) -> str:
    """校验前缀主键。"""
    prefix_id = _text(value)
    if not prefix_id:
        raise ValueError('前缀 ID 不能为空。')
    return prefix_id


def normalize_pool_id(value) -> str:
    """校验可选的地址池 ID；留空表示不限定地址池。"""
    return _text(value)


def normalize_prefix_len(value) -> int:
    """校验子前缀长度，必须是 1–128 的整数。"""
    if value in (None, ''):
        raise ValueError('prefix_len 不能为空。')
    try:
        prefix_len = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError('prefix_len 必须是整数。') from None
    if prefix_len < 1 or prefix_len > 128:
        raise ValueError('prefix_len 必须在 1 到 128 之间。')
    return prefix_len


def resource_scope(conn, user):
    """按调用者资源范围解析可见前缀集合；``None`` 表示不受限。"""
    return prefix_classification_ops.resolve_visible_prefix_ids(conn, user)


def _assert_visible(prefix_id: str, visible) -> None:
    if visible is None:
        return
    if prefix_id in set(visible):
        return
    raise PermissionError('当前账号没有该前缀的操作权限。')


def _load_prefix(conn, prefix_id: str) -> dict:
    """读取前缀的只读基础信息；不存在抛 ``LookupError``。"""
    row = conn.execute(
        'SELECT id, prefix, name, status, address_space_id '
        'FROM prefixes WHERE id = ?',
        (prefix_id,),
    ).fetchone()
    if row is None:
        raise LookupError('前缀不存在。')
    return {
        'id': _text(_row_get(row, 'id')),
        'prefix': _text(_row_get(row, 'prefix')),
        'name': _text(_row_get(row, 'name')),
        'status': _text(_row_get(row, 'status')).lower(),
        'address_space_id': _text(_row_get(row, 'address_space_id')),
    }


def _translate_pool_error(exc: ValueError) -> str:
    message = str(exc)
    for token, chinese in _POOL_ERROR_MESSAGES:
        if token in message:
            return chinese
    return '地址池配置不满足分配条件，无法计算可用地址。'


def load_next_available_ip(conn, user, prefix_id, *, pool_id='', now=None) -> dict:
    """返回下一个可用地址与待复核发现数。"""
    normalized_id = normalize_prefix_id(prefix_id)
    normalized_pool = normalize_pool_id(pool_id)
    prefix = _load_prefix(conn, normalized_id)
    _assert_visible(normalized_id, resource_scope(conn, user))
    if prefix['status'] == 'container':
        raise ValueError('容器前缀只承载子前缀，不分配主机地址。')
    if not prefix['address_space_id']:
        raise ValueError('前缀尚未归属地址空间，无法计算可用地址。')
    try:
        payload = _service().get_next_available_ip_details(
            normalized_id, pool_id=normalized_pool or None,
        )
    except ValueError as exc:
        raise ValueError(_translate_pool_error(exc)) from None
    payload = payload if isinstance(payload, dict) else {}
    return {
        'prefix_id': normalized_id,
        'prefix': prefix['prefix'],
        'next_available_ip': _text(payload.get('next_available_ip'), 64) or None,
        'pending_discovery_count': _as_int(payload.get('pending_discovery_count')),
        'generated_at': _timestamp(now),
    }


def load_next_available_prefix(conn, user, prefix_id, prefix_len, *, now=None) -> dict:
    """返回指定长度下第一个未占用的子前缀。"""
    normalized_id = normalize_prefix_id(prefix_id)
    target_len = normalize_prefix_len(prefix_len)
    prefix = _load_prefix(conn, normalized_id)
    _assert_visible(normalized_id, resource_scope(conn, user))
    if not prefix['address_space_id']:
        raise ValueError('前缀尚未归属地址空间，无法计算可用子前缀。')
    try:
        parent_net = ipaddress.ip_network(prefix['prefix'], strict=False)
    except ValueError:
        raise ValueError('前缀不是合法的网段，无法计算可用子前缀。') from None
    if target_len <= parent_net.prefixlen:
        raise ValueError('子前缀长度必须大于父前缀长度。')
    if target_len > parent_net.max_prefixlen:
        raise ValueError('子前缀长度超出该地址族上限。')
    candidate = _service().get_next_available_prefix(normalized_id, target_len)
    next_prefix = _text(candidate, 64)
    return {
        'prefix_id': normalized_id,
        'parent_prefix': prefix['prefix'],
        'prefix_len': target_len,
        'next_available_prefix': next_prefix or None,
        'reason': '' if next_prefix else '该长度下没有可用子前缀。',
        'generated_at': _timestamp(now),
    }


def _translate_blocker(text: str) -> str:
    message = _text(text, 256)
    match = re.search(r'(\d+)', message)
    count = match.group(1) if match else '若干'
    for pattern, template in _BLOCKER_PATTERNS:
        if pattern.search(message):
            return template.format(count=count)
    return '前缀仍被其他对象引用，暂不可删除。'


def load_delete_preview(conn, user, prefix_id, *, now=None) -> dict:
    """返回删除前的依赖计数与中文阻断项。"""
    normalized_id = normalize_prefix_id(prefix_id)
    prefix = _load_prefix(conn, normalized_id)
    _assert_visible(normalized_id, resource_scope(conn, user))
    payload = _service().preview_delete_subnet(normalized_id)
    if not isinstance(payload, dict):
        raise LookupError('前缀不存在。')
    blockers = payload.get('blockers')
    normalized_blockers = [
        _translate_blocker(item) for item in (blockers or []) if _text(item)
    ]
    return {
        'prefix_id': _text(payload.get('prefix_id')) or normalized_id,
        'prefix': _text(payload.get('prefix')) or prefix['prefix'],
        'name': _text(payload.get('name')) or prefix['name'],
        'status': _text(payload.get('status')) or prefix['status'],
        'revision': _as_int(payload.get('revision')) or 1,
        'active_ip_count': _as_int(payload.get('active_ip_count')),
        'released_ip_count': _as_int(payload.get('released_ip_count')),
        'pool_count': _as_int(payload.get('pool_count')),
        'vip_count': _as_int(payload.get('vip_count')),
        'lease_count': _as_int(payload.get('lease_count')),
        'child_prefix_count': _as_int(payload.get('child_prefix_count')),
        'can_delete': bool(payload.get('can_delete')) and not normalized_blockers,
        'blockers': normalized_blockers,
        'generated_at': _timestamp(now),
    }


def _project_mismatch(rows, id_key: str) -> list[dict]:
    items: list[dict] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        items.append({
            'id': _text(row.get(id_key)),
            'address': _text(row.get('address'), 64),
            'prefix_id': _text(row.get('prefix_id')),
            'prefix': _text(row.get('prefix'), 64),
        })
    return items


def _project_pool_mismatch(rows) -> list[dict]:
    items: list[dict] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        items.append({
            'id': _text(row.get('pool_id')),
            'name': _text(row.get('pool_name')),
            'prefix_id': _text(row.get('prefix_id')),
            'prefix': _text(row.get('prefix'), 64),
        })
    return items


def _project_unmapped(rows) -> list[dict]:
    items: list[dict] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        items.append({
            'id': _text(row.get('prefix_id')),
            'prefix': _text(row.get('prefix'), 64),
            'name': _text(row.get('name')),
            'status': _text(row.get('status')),
        })
    return items


def _project_duplicates(rows) -> list[dict]:
    items: list[dict] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        prefix_ids = [
            _text(value) for value in (row.get('prefix_ids') or []) if _text(value)
        ]
        items.append({
            'prefix': _text(row.get('prefix'), 64),
            'prefix_ids': prefix_ids,
            'count': _as_int(row.get('count')) or len(prefix_ids),
        })
    return items


def _truncate(items: list[dict]) -> tuple[list[dict], bool]:
    if len(items) <= MAX_DETAIL_ROWS:
        return items, False
    return items[:MAX_DETAIL_ROWS], True


def load_scope_integrity(conn, user, *, now=None) -> dict:
    """返回前缀范围完整性审计结果（明细单类最多 200 条）。"""
    visible = resource_scope(conn, user)
    payload = _service().audit_ipam_scope_integrity(allowed_prefix_ids=visible)
    payload = payload if isinstance(payload, dict) else {}
    raw_summary = payload.get('summary') if isinstance(payload.get('summary'), dict) else {}
    summary = {field: _as_int(raw_summary.get(field)) for field in _SUMMARY_FIELDS}
    summary['healthy'] = bool(raw_summary.get('healthy'))
    ip_items, ip_truncated = _truncate(
        _project_mismatch(payload.get('prefix_ip_space_mismatches'), 'ip_id'),
    )
    pool_items, pool_truncated = _truncate(
        _project_pool_mismatch(payload.get('prefix_pool_space_mismatches')),
    )
    vip_items, vip_truncated = _truncate(
        _project_mismatch(payload.get('prefix_vip_space_mismatches'), 'vip_id'),
    )
    unmapped_items, unmapped_truncated = _truncate(
        _project_unmapped(payload.get('unmapped_legacy_prefixes')),
    )
    duplicate_items, duplicate_truncated = _truncate(
        _project_duplicates(payload.get('duplicate_legacy_cidrs')),
    )
    return {
        'summary': summary,
        'ip_mismatches': ip_items,
        'pool_mismatches': pool_items,
        'vip_mismatches': vip_items,
        'unmapped_legacy_prefixes': unmapped_items,
        'duplicate_legacy_cidrs': duplicate_items,
        'truncated': {
            'ip_mismatches': ip_truncated,
            'pool_mismatches': pool_truncated,
            'vip_mismatches': vip_truncated,
            'unmapped_legacy_prefixes': unmapped_truncated,
            'duplicate_legacy_cidrs': duplicate_truncated,
        },
        'scope_limited': visible is not None,
        'generated_at': _timestamp(now),
    }


MAX_BATCH_DELETE = 200

_DELETE_ERROR_MESSAGES = (
    ('revision is stale', '前缀版本已过期，请刷新后重试。'),
    ('must include every selected', 'expected_revisions 必须覆盖全部所选前缀。'),
    ('must not contain duplicates', 'ids 不能重复。'),
    ('non-empty list', 'ids 不能为空。'),
    ('active formal ip addresses', '所选前缀下仍有在用正式地址，请先释放、迁移或删除地址。'),
    ('ip pools', '所选前缀下仍有地址池，请先删除地址池。'),
    ('vip records', '所选前缀仍关联 VIP，请先迁移或删除 VIP。'),
    ('dhcp lease', '所选前缀仍有 DHCP 租约，请先处理租约。'),
)


def normalize_batch_ids(ids) -> list[str]:
    """校验批量删除的前缀 ID 列表。"""
    if isinstance(ids, str) or not isinstance(ids, (list, tuple)):
        raise ValueError('ids 必须是非空数组。')
    normalized = [_text(value) for value in ids]
    if not normalized or any(not value for value in normalized):
        raise ValueError('ids 不能为空。')
    if len(normalized) > MAX_BATCH_DELETE:
        raise ValueError(f'单次最多删除 {MAX_BATCH_DELETE} 个前缀。')
    if len(set(normalized)) != len(normalized):
        raise ValueError('ids 不能重复。')
    return normalized


def normalize_expected_revisions(expected_revisions, ids) -> dict[str, int]:
    """校验每个所选前缀都带有正整数修订号。"""
    if not isinstance(expected_revisions, dict):
        raise ValueError('expected_revisions 必须覆盖全部所选前缀。')
    revisions: dict[str, int] = {}
    for prefix_id in ids:
        value = expected_revisions.get(prefix_id)
        if value in (None, ''):
            raise ValueError('expected_revisions 必须覆盖全部所选前缀。')
        try:
            revision = int(value)
        except (TypeError, ValueError):
            raise ValueError(
                f'前缀 {prefix_id} 的 expected_revision 必须是整数。'
            ) from None
        if revision < 1:
            raise ValueError(
                f'前缀 {prefix_id} 的 expected_revision 必须是正整数。'
            )
        revisions[prefix_id] = revision
    return revisions


def _delete_message(text) -> str:
    lowered = str(text or '').lower()
    for marker, chinese in _DELETE_ERROR_MESSAGES:
        if marker in lowered:
            return chinese
    return '批量删除前缀失败，请检查前缀状态与依赖后重试。'


def delete_batch(conn, user, ids, expected_revisions=None, audit_context=None) -> dict:
    """按修订号批量删除可见前缀；返回删除计数与规范化后的 ID 列表。"""
    normalized = normalize_batch_ids(ids)
    revisions = normalize_expected_revisions(expected_revisions, normalized)
    visible = resource_scope(conn, user)
    if visible is not None:
        allowed = set(visible)
        if any(prefix_id not in allowed for prefix_id in normalized):
            raise PermissionError('当前账号没有部分所选前缀的删除权限。')
    try:
        result = _service().delete_subnets(
            normalized,
            expected_revisions=revisions,
            audit_context=audit_context,
        )
    except LookupError:
        raise LookupError('部分前缀不存在或不可见。') from None
    except ValueError as exc:
        raise ValueError(_delete_message(exc)) from None
    result = result if isinstance(result, dict) else {}
    return {
        'ok': True,
        'deleted': _as_int(result.get('deleted')),
        'failed': _as_int(result.get('failed')),
        'ids': normalized,
    }
