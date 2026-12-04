"""AI 运维记忆库（适配层）。

对齐上游 ``/assistant/memories``：浏览、创建、强化与删除语义/情景记忆。
引擎 ``ai.services.memory_graph`` 负责密钥与凭据材料拦截、权重衰减与
租户隔离；本层只做参数校验与白名单投影，不接收也不返回租户标识。
"""
from __future__ import annotations

DEFAULT_TENANT = 'tenant-default'
MAX_MEMORY_ID = 64
MAX_TITLE = 140
MAX_CONTENT = 1000
MAX_ENTITY_KEY = 120
MAX_TAG = 32
MAX_TAGS = 10
MAX_RELATION = 40
DEFAULT_LIMIT = 50
MIN_LIMIT = 1
MAX_LIMIT = 200
MEMORY_TYPES = ('semantic', 'episodic')


def _text(value, field: str, max_length: int, required: bool = False) -> str:
    text = str(value or '').strip()
    if required and not text:
        raise ValueError(f'{field} 不能为空。')
    if len(text) > max_length:
        raise ValueError(f'{field} 不能超过 {max_length} 个字符。')
    return text


def _int(value, field: str, default: int, minimum: int, maximum: int) -> int:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if not minimum <= number <= maximum:
        raise ValueError(f'{field} 必须在 {minimum} 到 {maximum} 之间。')
    return number


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'operator')


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def normalize_memory_type(value, required: bool = False) -> str:
    text = _text(value, 'memory_type', 32)
    if not text:
        if required:
            raise ValueError('memory_type 不能为空。')
        return ''
    if text not in MEMORY_TYPES:
        raise ValueError('memory_type 只能是 semantic 或 episodic。')
    return text


def _tags(value) -> list[str]:
    if value in (None, ''):
        return []
    if not isinstance(value, list):
        raise ValueError('tags 必须是数组。')
    if len(value) > MAX_TAGS:
        raise ValueError(f'tags 不能超过 {MAX_TAGS} 项。')
    result = []
    for item in value:
        tag = str(item or '').strip()
        if not tag:
            continue
        if len(tag) > MAX_TAG:
            raise ValueError(f'tags 中每一项不能超过 {MAX_TAG} 个字符。')
        if tag not in result:
            result.append(tag)
    return result


def _project(item) -> dict:
    row = item if isinstance(item, dict) else {}
    tags = row.get('tags')
    return {
        'id': str(row.get('id') or ''),
        'memory_type': str(row.get('memory_type') or ''),
        'entity_key': str(row.get('entity_key') or ''),
        'title': str(row.get('title') or ''),
        'content': str(row.get('content') or ''),
        'tags': [str(tag) for tag in tags] if isinstance(tags, list) else [],
        'weight': round(float(row.get('weight') or 1.0), 3),
        'hit_count': int(row.get('hit_count') or 0),
        'created_by': str(row.get('created_by') or ''),
        'created_at': str(row.get('created_at') or ''),
        'last_activated_at': row.get('last_activated_at') or '',
    }


def list_memories(user, params) -> dict:
    """按租户与类型浏览记忆，权重与更新时间倒序。"""
    query = params if isinstance(params, dict) else {}
    memory_type = normalize_memory_type(query.get('memory_type'))
    limit = _int(query.get('limit'), 'limit', DEFAULT_LIMIT, MIN_LIMIT, MAX_LIMIT)

    from netops.engine.ai.services.memory_graph import list_memory_nodes

    items = list_memory_nodes(
        tenant_id=_tenant_id(user),
        memory_type=memory_type or None,
        limit=limit,
    )
    nodes = [_project(item) for item in (items or [])]
    return {'items': nodes, 'total': len(nodes)}


def create_memory(user, data) -> dict:
    payload = data if isinstance(data, dict) else {}
    title = _text(payload.get('title'), 'title', MAX_TITLE, required=True)
    content = _text(payload.get('content'), 'content', MAX_CONTENT, required=True)
    memory_type = normalize_memory_type(payload.get('memory_type')) or 'semantic'
    entity_key = _text(payload.get('entity_key'), 'entity_key', MAX_ENTITY_KEY) or 'global'
    tags = _tags(payload.get('tags'))
    related_entity = _text(payload.get('related_entity'), 'related_entity', MAX_ENTITY_KEY)
    relation = _text(payload.get('relation'), 'relation', MAX_RELATION) or 'related_to'

    from netops.engine.ai.services.memory_graph import save_memory_node

    related = [(relation, related_entity)] if related_entity else []
    try:
        item = save_memory_node(
            title=title,
            content=content,
            memory_type=memory_type,
            entity_key=entity_key,
            tags=tags,
            tenant_id=_tenant_id(user),
            created_by=_user_id(user),
            related_entities=related,
        )
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    return _project(item)


def _memory_id(value) -> str:
    return _text(value, 'memory_id', MAX_MEMORY_ID, required=True)


def reinforce_memory(user, memory_id) -> dict:
    memory_id = _memory_id(memory_id)

    from netops.engine.ai.services.memory_graph import reinforce_memory_node

    if not reinforce_memory_node(memory_id, tenant_id=_tenant_id(user)):
        raise LookupError('记忆不存在。')
    return {'id': memory_id, 'status': 'reinforced'}


def delete_memory(user, memory_id) -> dict:
    memory_id = _memory_id(memory_id)

    from netops.engine.ai.services.memory_graph import delete_memory_node

    if not delete_memory_node(memory_id, tenant_id=_tenant_id(user)):
        raise LookupError('记忆不存在。')
    return {'id': memory_id, 'status': 'deleted'}
