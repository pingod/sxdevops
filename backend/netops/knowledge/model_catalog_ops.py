"""AI 模型目录（适配层）。

浏览与维护引擎 ``ai_model`` 中已配置的模型，并复刻上游的 ACL 可见性：
- 调用者租户下没有任何 ACL 记录时模型对全部账号可见；
- 存在 ACL 记录时，只有显式允许且匹配角色、用户或租户的模型可见；
- 目录与导出只投影模型能力、成本与健康摘要，更新只写白名单字段；
- 响应不返回提供商地址、密钥或租户标识。
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone

from netops.engine.ai.security.tokenization import opaque_user_id

DEFAULT_TENANT = 'tenant-default'
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
MAX_SEARCH = 128
MAX_PROVIDER_ID = 128
MAX_MODEL_TYPE = 32
MAX_MODEL_ID = 128
MAX_SUBJECT_ID = 128
ACL_SUBJECT_TYPES = ('role', 'user', 'tenant')
EXPORT_FIELDS = (
    'model_id', 'name', 'model_code', 'provider_id', 'model_type',
    'capabilities', 'context_length', 'max_output_tokens', 'priority',
    'enabled', 'is_default', 'cost_input_per_1k', 'cost_output_per_1k',
    'health_status', 'last_latency_ms', 'last_success_at',
    'last_error_code', 'updated_at',
)
CAPABILITY_LABELS = (
    ('thinking_supported', 'thinking'),
    ('tool_call_supported', 'tools'),
    ('json_supported', 'json'),
    ('stream_supported', 'stream'),
)
MODEL_COLUMNS = (
    'id', 'provider_id', 'name', 'display_name', 'model_code', 'model_type',
    'thinking_supported', 'tool_call_supported', 'json_supported',
    'stream_supported', 'context_length', 'max_output_tokens',
    'default_temperature', 'default_max_tokens', 'enabled', 'is_default',
    'priority', 'cost_input_per_1k', 'cost_output_per_1k', 'health_status',
    'last_latency_ms', 'last_success_at', 'last_error_code',
    'created_at', 'updated_at',
)
BOOL_FIELDS = (
    'thinking_supported', 'tool_call_supported', 'json_supported',
    'stream_supported', 'enabled', 'is_default',
)
FLOAT_FIELDS = ('default_temperature', 'cost_input_per_1k', 'cost_output_per_1k')
MODEL_TYPES = ('chat', 'reasoning', 'embedding', 'rerank')
UPDATE_TEXT_FIELDS = {'name': 128, 'display_name': 128, 'model_code': 256}
UPDATE_INT_FIELDS = {
    'context_length': 1024,
    'max_output_tokens': 128,
    'default_max_tokens': 1,
    'priority': 1,
}
UPDATE_FLOAT_FIELDS = {
    'default_temperature': (0.0, 2.0),
    'cost_input_per_1k': (0.0, None),
    'cost_output_per_1k': (0.0, None),
}
UPDATE_FIELDS = (
    'name', 'display_name', 'model_code', 'model_type',
    'thinking_supported', 'tool_call_supported', 'json_supported',
    'stream_supported', 'context_length', 'max_output_tokens',
    'default_max_tokens', 'default_temperature', 'priority',
    'enabled', 'is_default', 'cost_input_per_1k', 'cost_output_per_1k',
)


def _text(value, field: str, limit: int) -> str:
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{field} 不能超过 {limit} 个字符。')
    return text


def _bool(value, field: str):
    if value in (None, ''):
        return None
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off'):
        return False
    raise ValueError(f'{field} 必须是布尔值。')


def _paging(params) -> tuple[int, int]:
    try:
        page = int(params.get('page') or 1)
    except (TypeError, ValueError):
        raise ValueError('page 必须是整数。') from None
    try:
        page_size = int(params.get('page_size') or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        raise ValueError('page_size 必须是整数。') from None
    if page < 1:
        raise ValueError('page 必须大于 0。')
    if page_size < 1 or page_size > MAX_PAGE_SIZE:
        raise ValueError(f'page_size 必须在 1–{MAX_PAGE_SIZE} 之间。')
    return page, page_size


def normalize_filters(params) -> dict:
    query = params if hasattr(params, 'get') else {}
    page, page_size = _paging(query)
    return {
        'page': page,
        'page_size': page_size,
        'provider_id': _text(query.get('provider_id'), 'provider_id', MAX_PROVIDER_ID),
        'model_type': _text(
            query.get('model_type'), 'model_type', MAX_MODEL_TYPE,
        ).lower(),
        'search': _text(query.get('search') or query.get('q'), 'search', MAX_SEARCH),
        'enabled': _bool(query.get('enabled'), 'enabled'),
    }


def _actor(user) -> tuple[str, str, set[str]]:
    actor = user if isinstance(user, dict) else {}
    tenant_id = str(actor.get('tenant_id') or DEFAULT_TENANT)
    user_id = str(actor.get('username') or actor.get('id') or '')
    role = str(actor.get('role') or '')
    return tenant_id, user_id, {role} if role else set()


def _row_dict(row, columns) -> dict:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        data = {key: row[key] for key in row.keys()}
    else:
        data = dict(zip(columns, row))
    return {key: data.get(key) for key in columns if key in data}


def _bool_value(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(value)


def _project(row) -> dict:
    item = _row_dict(row, MODEL_COLUMNS)
    payload = {
        'id': str(item.get('id') or ''),
        'provider_id': str(item.get('provider_id') or ''),
        'name': str(item.get('name') or ''),
        'display_name': str(item.get('display_name') or ''),
        'model_code': str(item.get('model_code') or ''),
        'model_type': str(item.get('model_type') or 'chat'),
        'context_length': int(item.get('context_length') or 0),
        'max_output_tokens': int(item.get('max_output_tokens') or 0),
        'default_max_tokens': int(item.get('default_max_tokens') or 0),
        'priority': int(item.get('priority') or 0),
        'health_status': str(item.get('health_status') or 'unknown'),
        'last_latency_ms': (
            int(item.get('last_latency_ms'))
            if item.get('last_latency_ms') is not None else None
        ),
        'last_success_at': str(item.get('last_success_at') or ''),
        'last_error_code': str(item.get('last_error_code') or ''),
        'created_at': str(item.get('created_at') or ''),
        'updated_at': str(item.get('updated_at') or ''),
    }
    for field in BOOL_FIELDS:
        payload[field] = _bool_value(item.get(field))
    for field in FLOAT_FIELDS:
        try:
            payload[field] = float(item.get(field) or 0)
        except (TypeError, ValueError):
            payload[field] = 0.0
    return payload


def _acl_map(conn, tenant_id: str) -> dict:
    rows = conn.execute(
        'SELECT model_id, subject_type, subject_id, allow_access '
        'FROM ai_model_acl WHERE tenant_id = ?',
        (tenant_id,),
    ).fetchall()
    acl = {}
    for row in rows or []:
        values = _row_dict(
            row,
            ('model_id', 'subject_type', 'subject_id', 'allow_access'),
        )
        model_id = str(values.get('model_id') or '')
        if not model_id:
            continue
        acl.setdefault(model_id, []).append((
            str(values.get('subject_type') or ''),
            str(values.get('subject_id') or ''),
            _bool_value(values.get('allow_access')),
        ))
    return acl


def _visible(acl_rows, tenant_id: str, user_id: str, roles: set[str]) -> bool:
    if not acl_rows:
        return True
    return any(
        allowed and (
            (subject_type == 'role' and subject_id in roles)
            or (subject_type == 'user' and subject_id == user_id)
            or (subject_type == 'tenant' and subject_id == tenant_id)
        )
        for subject_type, subject_id, allowed in acl_rows
    )


def list_models(conn, user, params) -> dict:
    """按租户 ACL 分页浏览已配置的 AI 模型。"""
    filters = normalize_filters(params)
    conditions = []
    args = []
    if filters['provider_id']:
        conditions.append('provider_id = ?')
        args.append(filters['provider_id'])
    if filters['model_type']:
        conditions.append("LOWER(COALESCE(model_type, '')) = ?")
        args.append(filters['model_type'])
    if filters['enabled'] is not None:
        conditions.append('enabled = ?')
        args.append(1 if filters['enabled'] else 0)
    if filters['search']:
        needle = f"%{filters['search'].casefold()}%"
        conditions.append(
            "(LOWER(COALESCE(name, '')) LIKE ? OR "
            "LOWER(COALESCE(model_code, '')) LIKE ? OR "
            "LOWER(COALESCE(id, '')) LIKE ?)"
        )
        args.extend([needle, needle, needle])
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ''
    rows = conn.execute(
        f"SELECT {', '.join(MODEL_COLUMNS)} FROM ai_model{where} "
        'ORDER BY priority DESC, created_at DESC, id',
        tuple(args),
    ).fetchall()
    tenant_id, user_id, roles = _actor(user)
    acl = _acl_map(conn, tenant_id)
    visible = [
        _project(row) for row in rows or []
        if _visible(acl.get(str(_row_dict(row, MODEL_COLUMNS).get('id') or '')), tenant_id, user_id, roles)
    ]
    offset = (filters['page'] - 1) * filters['page_size']
    return {
        'items': visible[offset:offset + filters['page_size']],
        'total': len(visible),
        'page': filters['page'],
        'page_size': filters['page_size'],
    }


def _count(row) -> int:
    if row is None:
        return 0
    values = _row_dict(row, ('total',))
    return int(values.get('total') or 0)


def delete_preview(conn, model_id) -> dict:
    """只读汇总删除模型前需要了解的依赖，供页面在删除前确认。"""
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    model = conn.execute(
        'SELECT id, name, model_code FROM ai_model WHERE id = ?', (key,),
    ).fetchone()
    if not model:
        raise LookupError('模型不存在。')
    info = _row_dict(model, ('id', 'name', 'model_code'))
    route_rows = conn.execute(
        'SELECT scene, model_id, fallback_model_id FROM ai_model_route '
        'WHERE model_id = ? OR fallback_model_id = ? ORDER BY scene',
        (key, key),
    ).fetchall()
    routes = []
    for row in route_rows or []:
        item = _row_dict(row, ('scene', 'model_id', 'fallback_model_id'))
        routes.append({
            'scene': str(item.get('scene') or ''),
            'model_id': str(item.get('model_id') or ''),
            'fallback_model_id': str(item.get('fallback_model_id') or ''),
        })
    message_count = _count(conn.execute(
        'SELECT COUNT(*) AS total FROM ai_messages '
        'WHERE requested_model_id = ? OR actual_model_id = ?',
        (key, key),
    ).fetchone())
    return {
        'model_id': str(info.get('id') or key),
        'model_name': str(info.get('name') or ''),
        'model_code': str(info.get('model_code') or ''),
        'route_count': len(routes),
        'routes': routes,
        'message_count': message_count,
        'can_delete': not routes and not message_count,
    }


def _int_value(value, field: str, minimum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if number < minimum:
        raise ValueError(f'{field} 不能小于 {minimum}。')
    return number


def _float_value(value, field: str, minimum: float, maximum) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是数字。') from None
    if number < minimum or (maximum is not None and number > maximum):
        if maximum is None:
            raise ValueError(f'{field} 不能小于 {minimum}。')
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间。')
    return number


def _update_value(field: str, value):
    if field in UPDATE_TEXT_FIELDS:
        text = _text(value, field, UPDATE_TEXT_FIELDS[field])
        if field in ('name', 'model_code') and not text:
            raise ValueError(f'{field} 不能为空。')
        return text
    if field == 'model_type':
        model_type = _text(value, field, MAX_MODEL_TYPE).lower()
        if model_type not in MODEL_TYPES:
            raise ValueError(f"model_type 仅支持 {', '.join(MODEL_TYPES)}。")
        return model_type
    if field in BOOL_FIELDS:
        parsed = _bool(value, field)
        if parsed is None:
            raise ValueError(f'{field} 必须是布尔值。')
        return parsed
    if field in UPDATE_INT_FIELDS:
        return _int_value(value, field, UPDATE_INT_FIELDS[field])
    minimum, maximum = UPDATE_FLOAT_FIELDS[field]
    return _float_value(value, field, minimum, maximum)


def update_model(conn, user, model_id, data) -> dict:
    """按白名单更新单个模型参数并返回目录结构的最新条目。"""
    del user  # 更新范围由权限码收敛，不按租户裁剪
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    payload = data if hasattr(data, 'get') else {}
    changes = {}
    for field in UPDATE_FIELDS:
        if field in payload:
            value = payload.get(field)
            if value is None:
                continue
            changes[field] = _update_value(field, value)
    if not changes:
        raise ValueError('至少需要提供一个可修改字段。')
    current = conn.execute(
        'SELECT id, provider_id FROM ai_model WHERE id = ?', (key,),
    ).fetchone()
    if not current:
        raise LookupError('模型不存在。')
    provider_id = str(
        _row_dict(current, ('id', 'provider_id')).get('provider_id') or '',
    )
    if 'model_code' in changes:
        duplicate = conn.execute(
            'SELECT id FROM ai_model WHERE provider_id = ? '
            'AND model_code = ? AND id <> ?',
            (provider_id, changes['model_code'], key),
        ).fetchone()
        if duplicate:
            raise FileExistsError('该提供商下已存在相同的模型编码。')
    if changes.get('is_default'):
        conn.execute('UPDATE ai_model SET is_default = 0 WHERE id <> ?', (key,))
    values = tuple(
        int(value) if field in BOOL_FIELDS else value
        for field, value in changes.items()
    )
    assignments = ', '.join(f'{field} = ?' for field in changes)
    conn.execute(
        f'UPDATE ai_model SET {assignments}, updated_at = ? WHERE id = ?',
        values + (datetime.now(timezone.utc).isoformat(), key),
    )
    row = conn.execute(
        f"SELECT {', '.join(MODEL_COLUMNS)} FROM ai_model WHERE id = ?", (key,),
    ).fetchone()
    if not row:
        raise LookupError('模型不存在。')
    result = _project(row)
    result['updated_fields'] = list(changes)
    return result


CREATE_DEFAULTS = {
    'display_name': None,
    'model_type': 'chat',
    'thinking_supported': False,
    'tool_call_supported': True,
    'json_supported': True,
    'stream_supported': True,
    'context_length': 131072,
    'max_output_tokens': 16384,
    'default_max_tokens': 4096,
    'default_temperature': 0.7,
    'priority': 10,
    'enabled': True,
    'is_default': False,
    'cost_input_per_1k': 0,
    'cost_output_per_1k': 0,
}
INSERT_COLUMNS = (
    'id', 'provider_id', 'name', 'display_name', 'model_code', 'model_type',
    'thinking_supported', 'tool_call_supported', 'json_supported',
    'stream_supported', 'context_length', 'max_output_tokens',
    'default_temperature', 'default_max_tokens', 'enabled', 'is_default',
    'priority', 'cost_input_per_1k', 'cost_output_per_1k',
    'created_at', 'updated_at',
)


def create_model(conn, user, data) -> dict:
    """新增模型；提供商需存在且启用，同提供商编码唯一。"""
    del user  # 创建范围由权限码收敛
    payload = data if hasattr(data, 'get') else {}
    provider_id = _text(
        payload.get('provider_id'), 'provider_id', MAX_PROVIDER_ID,
    )
    if not provider_id:
        raise ValueError('provider_id 不能为空。')
    name = _update_value('name', payload.get('name'))
    model_code = _update_value('model_code', payload.get('model_code'))
    changes = {'name': name, 'model_code': model_code}
    for field, default in CREATE_DEFAULTS.items():
        value = payload.get(field)
        if field in payload and value is not None:
            changes[field] = _update_value(field, value)
        elif field == 'display_name':
            changes[field] = name
        else:
            changes[field] = default
    provider = conn.execute(
        'SELECT provider_type, enabled FROM ai_provider WHERE id = ?',
        (provider_id,),
    ).fetchone()
    if not provider:
        raise LookupError('提供商不存在。')
    provider_info = _row_dict(provider, ('provider_type', 'enabled'))
    if not _bool_value(provider_info.get('enabled')):
        raise FileExistsError('提供商已停用，不能添加模型。')
    duplicate = conn.execute(
        'SELECT id FROM ai_model WHERE provider_id = ? AND model_code = ?',
        (provider_id, model_code),
    ).fetchone()
    if duplicate:
        raise FileExistsError('该提供商下已存在相同的模型编码。')
    if changes.get('is_default'):
        conn.execute('UPDATE ai_model SET is_default = 0')
    model_id = f'model_{uuid.uuid4().hex[:12]}'
    now = datetime.now(timezone.utc).isoformat()
    row_values = {'id': model_id, 'provider_id': provider_id,
                  'created_at': now, 'updated_at': now, **changes}
    conn.execute(
        f"INSERT INTO ai_model ({', '.join(INSERT_COLUMNS)}) "
        f"VALUES ({', '.join('?' for _ in INSERT_COLUMNS)})",
        tuple(
            int(row_values[column])
            if column in BOOL_FIELDS else row_values[column]
            for column in INSERT_COLUMNS
        ),
    )
    row = conn.execute(
        f"SELECT {', '.join(MODEL_COLUMNS)} FROM ai_model WHERE id = ?",
        (model_id,),
    ).fetchone()
    if not row:
        raise LookupError('模型不存在。')
    result = _project(row)
    result['created'] = True
    return result


def delete_model(conn, model_id) -> dict:
    """物理删除无引用的模型；路由或历史消息存在时拒绝并提示改为停用。"""
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    model = conn.execute(
        'SELECT id, name, model_code FROM ai_model WHERE id = ?', (key,),
    ).fetchone()
    if not model:
        raise LookupError('模型不存在。')
    info = _row_dict(model, ('id', 'name', 'model_code'))
    route_count = _count(conn.execute(
        'SELECT COUNT(*) AS total FROM ai_model_route '
        'WHERE model_id = ? OR fallback_model_id = ?',
        (key, key),
    ).fetchone())
    if route_count:
        raise FileExistsError(
            '该模型仍被业务场景路由使用，暂时不能删除。'
            '请先修改或移除这些路由；如果只是暂时不用，可以直接禁用模型。'
        )
    message_count = _count(conn.execute(
        'SELECT COUNT(*) AS total FROM ai_messages '
        'WHERE requested_model_id = ? OR actual_model_id = ?',
        (key, key),
    ).fetchone())
    if message_count:
        raise FileExistsError(
            '该模型已被历史对话引用，不能物理删除。'
            '为保留历史溯源，请直接禁用模型。'
        )
    conn.execute('DELETE FROM ai_model WHERE id = ?', (key,))
    return {
        'model_id': str(info.get('id') or key),
        'model_code': str(info.get('model_code') or ''),
        'deleted': True,
    }


def _tenant_user(user) -> tuple[str, str]:
    actor = user if isinstance(user, dict) else {}
    tenant_id = str(actor.get('tenant_id') or DEFAULT_TENANT)
    user_id = str(actor.get('username') or actor.get('id') or '')
    return tenant_id, user_id


def list_model_acl(conn, user, model_id) -> dict:
    """列出当前租户下该模型的访问控制条目。"""
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    if not conn.execute(
        'SELECT id FROM ai_model WHERE id = ?', (key,),
    ).fetchone():
        raise LookupError('模型不存在。')
    tenant_id, _ = _tenant_user(user)
    rows = conn.execute(
        'SELECT subject_type, subject_id, allow_access, created_by, created_at '
        'FROM ai_model_acl WHERE model_id = ? AND tenant_id = ? '
        'ORDER BY subject_type, subject_id',
        (key, tenant_id),
    ).fetchall()
    entries = []
    for row in rows or []:
        item = _row_dict(
            row,
            ('subject_type', 'subject_id', 'allow_access', 'created_by', 'created_at'),
        )
        entries.append({
            'subject_type': str(item.get('subject_type') or ''),
            'subject_id': str(item.get('subject_id') or ''),
            'allow_access': _bool_value(item.get('allow_access')),
            'created_by': str(item.get('created_by') or ''),
            'created_at': str(item.get('created_at') or ''),
        })
    return {
        'model_id': key,
        'entries': entries,
        'open_to_all': not entries,
    }


def _allow_value(value) -> bool:
    if value in (None, ''):
        return True
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off'):
        return False
    raise ValueError('allow_access 必须是布尔值。')


def _acl_subject(data) -> tuple[str, str]:
    payload = data if hasattr(data, 'get') else {}
    subject_type = str(payload.get('subject_type') or '').strip().lower()
    if subject_type not in ACL_SUBJECT_TYPES:
        raise ValueError('subject_type 必须是 role、user 或 tenant。')
    subject_id = _text(payload.get('subject_id'), 'subject_id', MAX_SUBJECT_ID)
    if not subject_id:
        raise ValueError('subject_id 不能为空。')
    return subject_type, subject_id


def set_model_acl(conn, user, model_id, data) -> dict:
    """在调用方租户内新增或更新一条模型访问控制条目。"""
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    payload = data if hasattr(data, 'get') else {}
    subject_type, subject_id = _acl_subject(payload)
    allow_access = _allow_value(payload.get('allow_access'))
    if not conn.execute('SELECT id FROM ai_model WHERE id = ?', (key,)).fetchone():
        raise LookupError('模型不存在。')
    tenant_id, user_id = _tenant_user(user)
    existing = conn.execute(
        'SELECT id FROM ai_model_acl WHERE model_id = ? AND tenant_id = ? '
        'AND subject_type = ? AND subject_id = ?',
        (key, tenant_id, subject_type, subject_id),
    ).fetchone()
    now = datetime.now(timezone.utc).isoformat()
    if existing:
        row = _row_dict(existing, ('id',))
        conn.execute(
            'UPDATE ai_model_acl SET allow_access = ?, created_by = ?, created_at = ? '
            'WHERE id = ?',
            (1 if allow_access else 0, user_id, now, str(row.get('id') or '')),
        )
    else:
        conn.execute(
            'INSERT INTO ai_model_acl '
            '(id, model_id, tenant_id, subject_type, subject_id, allow_access, '
            'created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (
                f"acl_{uuid.uuid4().hex[:12]}", key, tenant_id, subject_type,
                subject_id, 1 if allow_access else 0, user_id, now,
            ),
        )
    return {
        'model_id': key,
        'subject_type': subject_type,
        'subject_id': subject_id,
        'allow_access': allow_access,
        'created': existing is None,
    }


def _preference_key(user) -> tuple[str, str, str]:
    tenant_id, user_id = _tenant_user(user)
    if not user_id:
        raise ValueError('缺少用户标识。')
    opaque = opaque_user_id(user_id, tenant_id=tenant_id, task_id='model-preference')
    return tenant_id, user_id, opaque


def get_model_preference(conn, user) -> dict:
    """读取当前账号的个人默认模型。"""
    tenant_id, _, opaque = _preference_key(user)
    row = conn.execute(
        'SELECT p.model_id, m.name, m.model_code, p.enabled, '
        'm.enabled AS model_enabled, p.updated_at '
        'FROM ai_user_model_preference p JOIN ai_model m ON m.id = p.model_id '
        'WHERE p.tenant_id = ? AND p.user_id_opaque = ? '
        'ORDER BY p.updated_at DESC LIMIT 1',
        (tenant_id, opaque),
    ).fetchone()
    item = _row_dict(
        row,
        ('model_id', 'name', 'model_code', 'enabled', 'model_enabled', 'updated_at'),
    )
    return {
        'model_id': str(item.get('model_id') or ''),
        'model_name': str(item.get('name') or ''),
        'model_code': str(item.get('model_code') or ''),
        'enabled': _bool_value(item.get('enabled')),
        'model_enabled': _bool_value(item.get('model_enabled')),
        'updated_at': str(item.get('updated_at') or ''),
    }


def set_model_preference(conn, user, data) -> dict:
    """为当前账号设置个人默认模型；模型需启用且对当前账号可见。"""
    key = _text(
        (data if hasattr(data, 'get') else {}).get('model_id'),
        'model_id', MAX_MODEL_ID,
    )
    if not key:
        raise ValueError('model_id 不能为空。')
    tenant_id, user_id, opaque = _preference_key(user)
    model = conn.execute(
        'SELECT m.id, m.name, m.model_code FROM ai_model m '
        'JOIN ai_provider p ON p.id = m.provider_id '
        'WHERE m.id = ? AND m.enabled = 1 AND p.enabled = 1',
        (key,),
    ).fetchone()
    if not model:
        raise LookupError('模型不存在或已停用。')
    info = _row_dict(model, ('id', 'name', 'model_code'))
    _, _, roles = _actor(user)
    if not _visible(_acl_map(conn, tenant_id).get(key), tenant_id, user_id, roles):
        raise PermissionError('该模型未授权给当前账号。')
    existing = conn.execute(
        'SELECT id FROM ai_user_model_preference '
        'WHERE tenant_id = ? AND user_id_opaque = ?',
        (tenant_id, opaque),
    ).fetchone()
    now = datetime.now(timezone.utc).isoformat()
    if existing:
        row = _row_dict(existing, ('id',))
        conn.execute(
            'UPDATE ai_user_model_preference SET model_id = ?, enabled = 1, '
            'updated_at = ? WHERE id = ?',
            (key, now, str(row.get('id') or '')),
        )
    else:
        conn.execute(
            'INSERT INTO ai_user_model_preference '
            '(id, tenant_id, user_id_opaque, model_id, enabled, updated_at) '
            'VALUES (?, ?, ?, ?, 1, ?)',
            (f"pref_{uuid.uuid4().hex[:12]}", tenant_id, opaque, key, now),
        )
    return {
        'model_id': key,
        'model_name': str(info.get('name') or ''),
        'model_code': str(info.get('model_code') or ''),
        'created': existing is None,
        'updated_at': now,
    }


def delete_model_acl(conn, user, model_id, params) -> dict:
    """移除当前租户下的一条模型访问控制条目。"""
    key = _text(model_id, 'model_id', MAX_MODEL_ID)
    if not key:
        raise ValueError('model_id 不能为空。')
    subject_type, subject_id = _acl_subject(params)
    if not conn.execute('SELECT id FROM ai_model WHERE id = ?', (key,)).fetchone():
        raise LookupError('模型不存在。')
    tenant_id, _ = _tenant_user(user)
    existing = conn.execute(
        'SELECT id FROM ai_model_acl WHERE model_id = ? AND tenant_id = ? '
        'AND subject_type = ? AND subject_id = ?',
        (key, tenant_id, subject_type, subject_id),
    ).fetchone()
    if not existing:
        raise LookupError('访问控制条目不存在。')
    row = _row_dict(existing, ('id',))
    conn.execute(
        'DELETE FROM ai_model_acl WHERE id = ?', (str(row.get('id') or ''),),
    )
    remaining = conn.execute(
        'SELECT COUNT(*) AS total FROM ai_model_acl '
        'WHERE model_id = ? AND tenant_id = ?',
        (key, tenant_id),
    ).fetchone()
    return {
        'model_id': key,
        'subject_type': subject_type,
        'subject_id': subject_id,
        'removed': True,
        'open_to_all': _count(remaining) == 0,
    }


def clear_model_preference(conn, user) -> dict:
    """清除当前账号的个人默认模型，回到系统路由。"""
    tenant_id, _, opaque = _preference_key(user)
    row = conn.execute(
        'SELECT id, model_id FROM ai_user_model_preference '
        'WHERE tenant_id = ? AND user_id_opaque = ?',
        (tenant_id, opaque),
    ).fetchone()
    if not row:
        return {'model_id': '', 'cleared': False}
    item = _row_dict(row, ('id', 'model_id'))
    conn.execute(
        'DELETE FROM ai_user_model_preference WHERE id = ?',
        (str(item.get('id') or ''),),
    )
    return {'model_id': str(item.get('model_id') or ''), 'cleared': True}


def export_models(conn, user, params) -> str:
    """导出当前筛选与 ACL 可见范围内的模型目录 CSV。"""
    query = {}
    if hasattr(params, 'get'):
        for field in ('provider_id', 'model_type', 'enabled', 'search', 'q'):
            value = params.get(field)
            if value not in (None, ''):
                query[field] = value
    query['page'] = 1
    query['page_size'] = MAX_PAGE_SIZE
    items = list_models(conn, user, query)['items']
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer, fieldnames=EXPORT_FIELDS, lineterminator='\n',
    )
    writer.writeheader()
    for item in items:
        writer.writerow({
            'model_id': item['id'],
            'name': item['name'],
            'model_code': item['model_code'],
            'provider_id': item['provider_id'],
            'model_type': item['model_type'],
            'capabilities': '|'.join(
                label for key, label in CAPABILITY_LABELS if item[key]
            ),
            'context_length': item['context_length'],
            'max_output_tokens': item['max_output_tokens'],
            'priority': item['priority'],
            'enabled': 'true' if item['enabled'] else 'false',
            'is_default': 'true' if item['is_default'] else 'false',
            'cost_input_per_1k': item['cost_input_per_1k'],
            'cost_output_per_1k': item['cost_output_per_1k'],
            'health_status': item['health_status'],
            'last_latency_ms': (
                '' if item['last_latency_ms'] is None else item['last_latency_ms']
            ),
            'last_success_at': item['last_success_at'],
            'last_error_code': item['last_error_code'],
            'updated_at': item['updated_at'],
        })
    return buffer.getvalue()
