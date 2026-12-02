"""知识来源（V1 source registry）。

只做来源登记与生命周期：创建、更新、校验、启用/停用与停用删除，以及只读的
版本、刷新观测与刷新健康摘要。抓取、变更检测与官方目录同步仍由引擎现有任务
负责，页面不直接访问外网。
"""
from __future__ import annotations

from .services import _int_value, _text

DEFAULT_PAGE_SIZE = 20
MAX_VERSION_PAGE_SIZE = 100
MAX_PAGE = 100000
DEFAULT_OBSERVATION_LIMIT = 50
MAX_OBSERVATION_LIMIT = 200

VERSION_SORT_FIELDS = ('fetched_at', 'created_at', 'status', 'byte_size', 'id')
OBSERVATION_SORT_FIELDS = (
    'checked_at', 'created_at', 'outcome', 'detection_type', 'http_status',
)
NUMERIC_SORT_FIELDS = {'byte_size', 'http_status'}

# 与引擎 ``SOURCE_VERSION_SUMMARY_FIELDS`` 对齐，但去掉租户标识，
# 并且不透出原始内容与解析后的正文。
VERSION_FIELDS = (
    'id', 'source_registry_id', 'version_no', 'fetched_at', 'content_hash',
    'byte_size', 'parser_name', 'parser_version', 'source_etag',
    'source_last_modified', 'fetch_url', 'response_content_type',
    'http_status', 'verification_method', 'error_code', 'status', 'created_at',
)

OBSERVATION_FIELDS = (
    'id', 'source_registry_id', 'source_version_id', 'checked_at',
    'request_method', 'http_status', 'outcome', 'content_hash', 'byte_size',
    'source_etag', 'source_last_modified', 'fetch_url',
    'response_content_type', 'error_code', 'detection_type',
    'replacement_url', 'version_signal', 'observation_count', 'created_at',
)

REFRESH_STATUS_FIELDS = (
    'source_id', 'registry_status', 'validation_status', 'fetch_enabled',
    'freshness_status', 'last_checked_at', 'last_outcome', 'last_detection_type',
    'last_error_code', 'last_content_hash', 'last_source_version_id',
    'last_http_status', 'observation_count', 'counts', 'latest_version',
)


def _engine():
    from netops.engine.services import knowledge_v1_source_service

    return knowledge_v1_source_service


def _params(params):
    return params if isinstance(params, dict) else {}


def _sort(params, allowed, default):
    params = _params(params)
    sort_by = _text(params.get('sort_by'), 'sort_by', 64) or default
    if sort_by not in allowed:
        raise ValueError('sort_by 仅支持：' + '、'.join(allowed) + '。')
    order = (_text(params.get('sort_order'), 'sort_order', 8) or 'desc').lower()
    if order not in {'asc', 'desc'}:
        raise ValueError('sort_order 仅支持 asc 或 desc。')
    return sort_by, order


def _sorted(rows, sort_by, order):
    """稳定排序：空值恒排在末尾，不因升降序翻转。"""
    present = [row for row in rows if row.get(sort_by) not in (None, '')]
    missing = [row for row in rows if row.get(sort_by) in (None, '')]
    numeric = sort_by in NUMERIC_SORT_FIELDS

    def key(row):
        value = row.get(sort_by)
        if numeric:
            try:
                return int(value)
            except (TypeError, ValueError):
                return 0
        return str(value)

    present.sort(key=key, reverse=(order == 'desc'))
    return present + missing


def _project(rows, fields):
    items = []
    for row in rows:
        row = row if isinstance(row, dict) else {}
        items.append({field: row.get(field) for field in fields})
    return items


def _envelope(rows, page, page_size):
    total = len(rows)
    offset = (page - 1) * page_size
    return {
        'items': rows[offset:offset + page_size],
        'total': total,
        'page': page,
        'page_size': page_size,
        'limit': page_size,
        'offset': offset,
    }


def list_sources(params, user):
    params = _params(params)
    status = _text(params.get('status'), 'status', 32) or 'all'
    return _engine().list_sources(user, status=status)


def get_source(source_id, user):
    return _engine().get_source(source_id, user)


def create_source(data, user):
    return _engine().create_source(data if isinstance(data, dict) else {}, user)


def update_source(source_id, data, user):
    return _engine().update_source(
        source_id, data if isinstance(data, dict) else {}, user
    )


def validate_source(source_id, user):
    return _engine().validate_source(source_id, user)


def enable_source(source_id, user):
    return _engine().enable_source(source_id, user)


def disable_source(source_id, data, user):
    data = data if isinstance(data, dict) else {}
    return _engine().disable_source(
        source_id, user, reason=_text(data.get('reason'), 'reason', 1024)
    )


def delete_source(source_id, user):
    return _engine().disable_source(source_id, user, reason='deleted')


def list_versions(source_id, params, user):
    params = _params(params)
    page = _int_value(params.get('page'), 'page', 1, 1, MAX_PAGE)
    page_size = _int_value(
        params.get('page_size'), 'page_size', DEFAULT_PAGE_SIZE,
        1, MAX_VERSION_PAGE_SIZE,
    )
    sort_by, order = _sort(params, VERSION_SORT_FIELDS, 'fetched_at')
    rows = _engine().list_source_versions(source_id, user)
    projected = _project(rows, VERSION_FIELDS)
    return _envelope(_sorted(projected, sort_by, order), page, page_size)


def list_refresh_observations(source_id, params, user):
    params = _params(params)
    limit = _int_value(
        params.get('limit'), 'limit', DEFAULT_OBSERVATION_LIMIT,
        1, MAX_OBSERVATION_LIMIT,
    )
    page = _int_value(params.get('page'), 'page', 1, 1, MAX_PAGE)
    page_size = _int_value(
        params.get('page_size'), 'page_size', limit, 1, MAX_OBSERVATION_LIMIT,
    )
    sort_by, order = _sort(params, OBSERVATION_SORT_FIELDS, 'checked_at')
    rows = _engine().list_source_refresh_observations(source_id, user, limit=limit)
    projected = _project(rows, OBSERVATION_FIELDS)
    # 与上游一致：单页条数不超过本次取回的观测条数上限。
    return _envelope(
        _sorted(projected, sort_by, order), page, min(page_size, limit)
    )


def refresh_status(source_id, user):
    payload = _engine().get_source_refresh_status(source_id, user)
    payload = payload if isinstance(payload, dict) else {}
    return {field: payload.get(field) for field in REFRESH_STATUS_FIELDS}
