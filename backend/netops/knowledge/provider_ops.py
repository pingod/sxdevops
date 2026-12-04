"""AI 提供商目录（适配层）。

只读浏览引擎 ``ai_provider`` 的启用、健康、数据区域与密钥配置情况，供模型
目录筛选与新增模型时选择提供商。响应不返回地址、代理、密钥（含掩码值）或
审批引用，也不触达提供商。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_SEARCH = 128
MAX_FILTER = 64
MAX_PROVIDER_ID = 128
MAX_PROVIDER_NAME = 128
MAX_DATA_REGION = 64
MAX_TAGS = 32
MAX_TAG_LENGTH = 64
MAX_TIMEOUT = 600
MAX_RETRIES = 10
MAX_RETENTION_DAYS = 3650
DATA_CLASSIFICATIONS = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL')
UPDATE_FIELDS = {
    'name': 'name',
    'enabled': 'enabled',
    'timeout': 'timeout',
    'max_retries': 'max_retries',
    'data_region': 'data_region',
    'allowed_data_classification': 'allowed_data_classification',
    'no_training_confirmed': 'no_training_confirmed',
    'retention_days': 'retention_days',
    'tags': 'tags_json',
}
MAX_KEY_VERSIONS = 50
MAX_KEY_AUDIT = 100
KEY_VERSION_COLUMNS = (
    'key_version', 'status', 'created_by', 'created_at', 'retired_at',
    'invalidated_at', 'ciphertext_retained',
)
KEY_AUDIT_COLUMNS = (
    'key_version', 'action', 'actor', 'reason_code', 'created_at',
)
PROVIDER_COLUMNS = (
    'id', 'name', 'provider_type', 'enabled', 'timeout', 'max_retries',
    'health_status', 'last_health_check_at', 'last_success_at',
    'last_error_code', 'data_region', 'allowed_data_classification',
    'no_training_confirmed', 'retention_days', 'tags_json',
    'api_key_masked', 'created_by', 'created_at', 'updated_at',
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
        'search': _text(query.get('search') or query.get('q'), 'search', MAX_SEARCH),
        'provider_type': _text(query.get('provider_type'), 'provider_type', MAX_FILTER).lower(),
        'data_region': _text(query.get('data_region'), 'data_region', MAX_FILTER).lower(),
        'health_status': _text(query.get('health_status'), 'health_status', MAX_FILTER).lower(),
        'enabled': _bool(query.get('enabled'), 'enabled'),
    }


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


def _tags(value) -> list[str]:
    if isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        try:
            raw = json.loads(str(value or '[]'))
        except (TypeError, ValueError):
            raw = []
    if not isinstance(raw, list):
        return []
    return [item.strip() for item in raw if isinstance(item, str) and item.strip()]


def _int_or_none(value):
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _required_bool(value, field: str) -> bool:
    parsed = _bool(value, field)
    if parsed is None:
        raise ValueError(f'{field} 必须是布尔值。')
    return parsed


def _bounded_int(value, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是整数。')
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if parsed < minimum or parsed > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间。')
    return parsed


def _update_tags(value) -> list[str]:
    if isinstance(value, (list, tuple)):
        raw = list(value)
    elif isinstance(value, str):
        raw = value.replace('，', ',').split(',')
    else:
        raise ValueError('tags 必须是字符串数组。')
    tags = []
    for item in raw:
        if not isinstance(item, str):
            raise ValueError('tags 必须是字符串数组。')
        text = item.strip()
        if not text:
            continue
        if len(text) > MAX_TAG_LENGTH:
            raise ValueError(f'单个标签不能超过 {MAX_TAG_LENGTH} 个字符。')
        if text not in tags:
            tags.append(text)
    if len(tags) > MAX_TAGS:
        raise ValueError(f'tags 不能超过 {MAX_TAGS} 个。')
    return tags


def _update_values(data) -> dict:
    payload = data if hasattr(data, 'get') else {}
    if not payload:
        raise ValueError('没有可更新的字段。')
    unknown = sorted(set(payload) - set(UPDATE_FIELDS))
    if unknown:
        raise ValueError(f"不支持更新字段：{', '.join(unknown)}。")
    updates = {}
    if 'name' in payload:
        name = _text(payload.get('name'), 'name', MAX_PROVIDER_NAME)
        if not name:
            raise ValueError('name 不能为空。')
        updates['name'] = name
    if 'enabled' in payload:
        updates['enabled'] = 1 if _required_bool(payload.get('enabled'), 'enabled') else 0
    if 'timeout' in payload:
        updates['timeout'] = _bounded_int(
            payload.get('timeout'), 'timeout', 1, MAX_TIMEOUT,
        )
    if 'max_retries' in payload:
        updates['max_retries'] = _bounded_int(
            payload.get('max_retries'), 'max_retries', 0, MAX_RETRIES,
        )
    if 'data_region' in payload:
        updates['data_region'] = (
            _text(payload.get('data_region'), 'data_region', MAX_DATA_REGION)
            or 'unknown'
        )
    if 'allowed_data_classification' in payload:
        classification = str(
            payload.get('allowed_data_classification') or '',
        ).strip().upper()
        if classification not in DATA_CLASSIFICATIONS:
            raise ValueError(
                'allowed_data_classification 只能是 PUBLIC、INTERNAL 或 CONFIDENTIAL。'
            )
        updates['allowed_data_classification'] = classification
    if 'no_training_confirmed' in payload:
        updates['no_training_confirmed'] = (
            1 if _required_bool(
                payload.get('no_training_confirmed'), 'no_training_confirmed',
            ) else 0
        )
    if 'retention_days' in payload:
        value = payload.get('retention_days')
        updates['retention_days'] = (
            None if value in (None, '')
            else _bounded_int(
                value, 'retention_days', 0, MAX_RETENTION_DAYS,
            )
        )
    if 'tags' in payload:
        updates['tags_json'] = json.dumps(
            _update_tags(payload.get('tags')), ensure_ascii=False,
        )
    return updates


def update_provider(conn, provider_id, data) -> dict:
    """更新提供商的非敏感运行配置。

    仅允许名称、启停、超时/重试、数据区域、数据分级、禁止训练确认、
    保留天数与标签；地址、代理、密钥与审批字段必须走专用流程，避免通过
    通用更新接口写入凭据或真实地址。
    """
    key = _text(provider_id, 'provider_id', MAX_PROVIDER_ID)
    if not key:
        raise ValueError('provider_id 不能为空。')
    updates = _update_values(data)
    if not conn.execute(
        'SELECT id FROM ai_provider WHERE id = ?', (key,),
    ).fetchone():
        raise LookupError('提供商不存在。')
    now = datetime.now(timezone.utc).isoformat()
    columns = list(updates)
    assignments = ', '.join(f'{column} = ?' for column in columns)
    conn.execute(
        f'UPDATE ai_provider SET {assignments}, updated_at = ? WHERE id = ?',
        tuple(updates.values()) + (now, key),
    )
    row = conn.execute(
        f"SELECT {', '.join(PROVIDER_COLUMNS)} FROM ai_provider WHERE id = ?",
        (key,),
    ).fetchone()
    if row is None:
        raise LookupError('提供商不存在。')
    result = _project(row)
    result['updated_fields'] = sorted(
        field for field, column in UPDATE_FIELDS.items() if column in updates
    )
    return result


def _project(row) -> dict:
    item = _row_dict(row, PROVIDER_COLUMNS)
    return {
        'id': str(item.get('id') or ''),
        'name': str(item.get('name') or ''),
        'provider_type': str(item.get('provider_type') or ''),
        'enabled': _bool_value(item.get('enabled')),
        'timeout': int(item.get('timeout') or 0),
        'max_retries': int(item.get('max_retries') or 0),
        'health_status': str(item.get('health_status') or 'unknown'),
        'last_health_check_at': str(item.get('last_health_check_at') or ''),
        'last_success_at': str(item.get('last_success_at') or ''),
        'last_error_code': str(item.get('last_error_code') or ''),
        'data_region': str(item.get('data_region') or 'unknown'),
        'allowed_data_classification': str(
            item.get('allowed_data_classification') or 'PUBLIC',
        ),
        'no_training_confirmed': _bool_value(item.get('no_training_confirmed')),
        'retention_days': _int_or_none(item.get('retention_days')),
        'tags': _tags(item.get('tags_json')),
        'has_api_key': bool(item.get('api_key_masked')),
        'created_by': str(item.get('created_by') or ''),
        'created_at': str(item.get('created_at') or ''),
        'updated_at': str(item.get('updated_at') or ''),
    }


def _count(row) -> int:
    if row is None:
        return 0
    return int(_row_dict(row, ('total',)).get('total') or 0)


def key_history(conn, provider_id) -> dict:
    """读取密钥版本与审计轨迹，不返回密钥明文、密文或掩码值。"""
    key = _text(provider_id, 'provider_id', MAX_PROVIDER_ID)
    if not key:
        raise ValueError('provider_id 不能为空。')
    provider = conn.execute(
        'SELECT id, name FROM ai_provider WHERE id = ?', (key,),
    ).fetchone()
    if not provider:
        raise LookupError('提供商不存在。')
    info = _row_dict(provider, ('id', 'name'))
    version_rows = conn.execute(
        'SELECT key_version, status, created_by, created_at, retired_at, '
        'invalidated_at, api_key_encrypted IS NOT NULL AS ciphertext_retained '
        'FROM ai_provider_key_rotation WHERE provider_id = ? '
        'ORDER BY key_version DESC LIMIT ?',
        (key, MAX_KEY_VERSIONS),
    ).fetchall()
    audit_rows = conn.execute(
        'SELECT key_version, action, actor_id, reason_code, created_at '
        'FROM ai_provider_key_audit WHERE provider_id = ? '
        'ORDER BY created_at DESC LIMIT ?',
        (key, MAX_KEY_AUDIT),
    ).fetchall()
    versions = []
    for row in version_rows or []:
        item = _row_dict(row, KEY_VERSION_COLUMNS)
        versions.append({
            'key_version': _int_or_none(item.get('key_version')),
            'status': str(item.get('status') or ''),
            'created_by': str(item.get('created_by') or ''),
            'created_at': str(item.get('created_at') or ''),
            'retired_at': str(item.get('retired_at') or ''),
            'invalidated_at': str(item.get('invalidated_at') or ''),
            'ciphertext_retained': _bool_value(item.get('ciphertext_retained')),
        })
    audit = []
    for row in audit_rows or []:
        item = _row_dict(row, KEY_AUDIT_COLUMNS)
        audit.append({
            'key_version': _int_or_none(item.get('key_version')),
            'action': str(item.get('action') or ''),
            'actor': str(item.get('actor') or ''),
            'reason_code': str(item.get('reason_code') or ''),
            'created_at': str(item.get('created_at') or ''),
        })
    return {
        'provider_id': str(info.get('id') or key),
        'provider_name': str(info.get('name') or ''),
        'versions': versions,
        'audit': audit,
    }


def get_provider(conn, provider_id) -> dict:
    """读取单个提供商的白名单投影。"""
    key = _text(provider_id, 'provider_id', MAX_PROVIDER_ID)
    if not key:
        raise ValueError('provider_id 不能为空。')
    row = conn.execute(
        f"SELECT {', '.join(PROVIDER_COLUMNS)} FROM ai_provider WHERE id = ?",
        (key,),
    ).fetchone()
    if row is None:
        raise LookupError('提供商不存在。')
    return _project(row)


def provider_health(conn, provider_id) -> dict:
    """读取提供商最近巡检状态，不返回地址或密钥。"""
    key = _text(provider_id, 'provider_id', MAX_PROVIDER_ID)
    if not key:
        raise ValueError('provider_id 不能为空。')
    row = conn.execute(
        'SELECT id, name, health_status, last_health_check_at, last_success_at, '
        'last_error_code, last_error_at FROM ai_provider WHERE id = ?',
        (key,),
    ).fetchone()
    if row is None:
        raise LookupError('提供商不存在。')
    item = _row_dict(row, (
        'id', 'name', 'health_status', 'last_health_check_at',
        'last_success_at', 'last_error_code', 'last_error_at',
    ))
    return {
        'provider_id': str(item.get('id') or key),
        'provider_name': str(item.get('name') or ''),
        'health_status': str(item.get('health_status') or 'unknown'),
        'last_health_check_at': str(item.get('last_health_check_at') or ''),
        'last_success_at': str(item.get('last_success_at') or ''),
        'last_error_code': str(item.get('last_error_code') or ''),
        'last_error_at': str(item.get('last_error_at') or ''),
    }


def delete_preview(conn, provider_id) -> dict:
    """列出阻止提供商删除的模型与场景路由引用。"""
    key = _text(provider_id, 'provider_id', MAX_PROVIDER_ID)
    if not key:
        raise ValueError('provider_id 不能为空。')
    provider = conn.execute(
        'SELECT id, name, enabled FROM ai_provider WHERE id = ?', (key,),
    ).fetchone()
    if provider is None:
        raise LookupError('提供商不存在。')
    info = _row_dict(provider, ('id', 'name', 'enabled'))
    model_rows = conn.execute(
        'SELECT id, name, enabled FROM ai_model WHERE provider_id = ? '
        'ORDER BY priority DESC, id ASC',
        (key,),
    ).fetchall()
    route_rows = conn.execute(
        'SELECT scene, model_id, fallback_model_id FROM ai_model_route '
        'WHERE model_id IN (SELECT id FROM ai_model WHERE provider_id = ?) '
        'OR fallback_model_id IN (SELECT id FROM ai_model WHERE provider_id = ?) '
        'ORDER BY scene ASC',
        (key, key),
    ).fetchall()
    models = []
    for row in model_rows or []:
        item = _row_dict(row, ('id', 'name', 'enabled'))
        models.append({
            'id': str(item.get('id') or ''),
            'name': str(item.get('name') or ''),
            'enabled': _bool_value(item.get('enabled')),
        })
    routes = []
    for row in route_rows or []:
        item = _row_dict(row, ('scene', 'model_id', 'fallback_model_id'))
        routes.append({
            'scene': str(item.get('scene') or ''),
            'model_id': str(item.get('model_id') or ''),
            'fallback_model_id': str(item.get('fallback_model_id') or ''),
        })
    return {
        'provider_id': str(info.get('id') or key),
        'provider_name': str(info.get('name') or ''),
        'enabled': _bool_value(info.get('enabled')),
        'model_count': len(models),
        'models': models,
        'route_count': len(routes),
        'routes': routes,
        'can_delete': not models and not routes,
    }


def list_providers(conn, params) -> dict:
    """分页浏览提供商目录，不返回地址、代理或密钥。"""
    filters = normalize_filters(params)
    conditions = []
    args = []
    if filters['search']:
        needle = f"%{filters['search'].casefold()}%"
        conditions.append(
            "(LOWER(COALESCE(name, '')) LIKE ? OR "
            "LOWER(COALESCE(provider_type, '')) LIKE ? OR "
            "LOWER(COALESCE(data_region, '')) LIKE ? OR "
            "LOWER(COALESCE(tags_json, '')) LIKE ?)"
        )
        args.extend([needle] * 4)
    if filters['provider_type']:
        conditions.append("LOWER(COALESCE(provider_type, '')) = ?")
        args.append(filters['provider_type'])
    if filters['data_region']:
        conditions.append("LOWER(COALESCE(data_region, 'unknown')) = ?")
        args.append(filters['data_region'])
    if filters['health_status']:
        conditions.append("LOWER(COALESCE(health_status, 'unknown')) = ?")
        args.append(filters['health_status'])
    if filters['enabled'] is not None:
        conditions.append('enabled = ?')
        args.append(1 if filters['enabled'] else 0)
    where = f" WHERE {' AND '.join(conditions)}" if conditions else ''
    total = _count(conn.execute(
        f'SELECT COUNT(*) AS total FROM ai_provider{where}', tuple(args),
    ).fetchone())
    offset = (filters['page'] - 1) * filters['page_size']
    rows = conn.execute(
        f"SELECT {', '.join(PROVIDER_COLUMNS)} FROM ai_provider{where} "
        'ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
        tuple(args) + (filters['page_size'], offset),
    ).fetchall()
    return {
        'items': [_project(row) for row in rows or []],
        'total': total,
        'page': filters['page'],
        'page_size': filters['page_size'],
    }
