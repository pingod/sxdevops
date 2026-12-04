"""AI 提供商目录（适配层）。

只读浏览引擎 ``ai_provider`` 的启用、健康、数据区域与密钥配置情况，供模型
目录筛选与新增模型时选择提供商。响应不返回地址、代理、密钥（含掩码值）或
审批引用，也不触达提供商。
"""
from __future__ import annotations

import json

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_SEARCH = 128
MAX_FILTER = 64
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
