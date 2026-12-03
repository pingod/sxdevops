"""官方来源建议复核、批量 Seed 采集与站点告警（知识来源补齐）。

引擎在检索未命中时会把白名单官方来源建议写入 ``official_source_suggestion``，
管理员复核通过后由 ``import_single_official_url`` 完成导入与回检；已复核的 URL
还可以按租户与主机的固定间隔限速批量采集，失败站点归并成 ``site_alert`` 告警
读模型。本适配层只做：

- 参数收敛（状态、关键词、分页、复核字段、批量限速/并发/退避）；
- 把引擎结构化错误（带 ``code``/``status_code``）翻译成中文 DRF 异常；
- 建议、批量结果与告警做白名单投影，剔除租户、请求标识与查询哈希等内部字段。
"""
from __future__ import annotations

MAX_SUGGESTION_ID = 256
MAX_SEARCH = 128
MAX_URL = 4096
MAX_SEED_ITEMS = 20
MAX_RATE_LIMIT_PER_MINUTE = 30
MAX_CONCURRENCY = 4
MAX_BACKOFF_SECONDS = 5.0
MAX_REQUEST_ID = 256
MAX_ALERT_LIMIT = 200

SUGGESTION_STATUSES = {
    'all', 'pending', 'approved', 'rejected', 'failed', 'imported', 'collecting',
}
SUGGESTION_STATUS_LABELS = {
    'pending': '待复核',
    'approved': '已通过',
    'rejected': '已驳回',
    'failed': '导入失败',
    'imported': '已导入',
    'collecting': '采集中',
}
SUGGESTION_FIELDS = (
    'id', 'trace_id', 'vendor', 'product_model', 'software_release', 'feature',
    'label', 'suggested_url', 'reviewed_url', 'source_kind', 'status',
    'reviewer_id', 'reviewed_at', 'source_registry_id', 'ingestion_job_id',
    'document_id', 'recheck_trace_id', 'recheck_status', 'error_code',
    'created_at', 'updated_at',
)
SEED_ITEM_FIELDS = (
    'index', 'url', 'success', 'replayed', 'continuation_required', 'job',
    'source_id', 'source_version_id', 'policy', 'error',
)
ALERT_FIELDS = (
    'id', 'host', 'alert_code', 'severity', 'title', 'status',
    'observed_count', 'failure_count', 'first_seen_at', 'last_seen_at',
    'source_ids', 'resolved_at',
)
SEVERITY_LABELS = {'major': '严重', 'warning': '警告'}

ERROR_MESSAGES = {
    # 建议复核
    'OFFICIAL_SUGGESTION_NOT_FOUND': '官方来源建议不存在。',
    'OFFICIAL_SUGGESTION_ALREADY_REVIEWED': '该官方来源建议已完成复核，不能重复处理。',
    'OFFICIAL_SUGGESTION_DECISION_INVALID': '复核结论只能是通过或驳回。',
    'OFFICIAL_SUGGESTION_SCOPE_INCOMPLETE': '通过复核前必须补齐厂商、型号、软件版本、特性与官方 URL。',
    # 批量 Seed
    'SEED_ITEMS_INVALID': '批量 Seed 条目必须是数组。',
    'SEED_BATCH_SIZE_INVALID': '批量 Seed 条目数必须在 1–20 之间。',
    'SEED_ITEM_INVALID': '批量 Seed 的每个条目必须是对象。',
    'SEED_DUPLICATE_URL': '批量 Seed 的官方 URL 规范化后不能重复。',
    'SEED_RATE_LIMIT_INVALID': '限速必须是 1–30 的整数。',
    'SEED_CONCURRENCY_INVALID': '并发数必须是 1–4 的整数。',
    'SEED_BACKOFF_INVALID': '退避基数必须是 0–5 之间的数字。',
    'SEED_PREFLIGHT_FAILED': '有官方 URL 未通过白名单预检。',
    # 站点告警
    'SITE_ALERT_LIMIT_INVALID': 'limit 必须是 1–200 的整数。',
    'SITE_ALERT_STATUS_INVALID': '告警状态只能是 open 或 resolved。',
}
DEFAULT_ERROR = '官方来源操作失败。'


class OfficialSourceFailure(ValueError):
    """已翻译的中文错误，保留 HTTP 状态语义供视图统一映射。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _supplement_service():
    from netops.engine.services import official_source_supplement_service

    return official_source_supplement_service


def _seed_service():
    from netops.engine.services import official_seed_batch_service

    return official_seed_batch_service


def _status_code(exc, default=400):
    try:
        return int(getattr(exc, 'status_code', default) or default)
    except (TypeError, ValueError):
        return default


def _translate(exc):
    code = str(getattr(exc, 'code', '') or '')
    message = ERROR_MESSAGES.get(code, DEFAULT_ERROR)
    raise OfficialSourceFailure(message, status_code=_status_code(exc), code=code) from exc


def _tenant(user):
    from netops.engine.core.tenant_policy import (
        tenant_scope_for_user,
        tenant_scope_is_enabled,
    )

    tenant = tenant_scope_for_user(user if isinstance(user, dict) else {})
    if tenant is not None:
        return tenant
    return 'tenant-default' if tenant_scope_is_enabled() else None


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise OfficialSourceFailure(f'{field} 不能为空。')
        return ''
    if len(text) > limit:
        raise OfficialSourceFailure(f'{field} 长度不能超过 {limit} 个字符。')
    return text


def _int_value(value, field, default, minimum, maximum):
    try:
        number = int(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise OfficialSourceFailure(f'{field} 必须是整数。') from None
    if number < minimum or number > maximum:
        raise OfficialSourceFailure(f'{field} 必须在 {minimum}–{maximum} 之间。')
    return number


def _float_value(value, field, default, minimum, maximum):
    try:
        number = float(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise OfficialSourceFailure(f'{field} 必须是数字。') from None
    if number < minimum or number > maximum:
        raise OfficialSourceFailure(f'{field} 必须在 {minimum:g}–{maximum:g} 之间。')
    return number


def _project_suggestion(row):
    row = row if isinstance(row, dict) else {}
    item = {field: row.get(field) for field in SUGGESTION_FIELDS}
    item['status_label'] = SUGGESTION_STATUS_LABELS.get(
        str(item.get('status') or ''), item.get('status')
    )
    return item


def _project_seed_item(item):
    item = item if isinstance(item, dict) else {}
    job = item.get('job') if isinstance(item.get('job'), dict) else {}
    policy = item.get('policy') if isinstance(item.get('policy'), dict) else {}
    terms = policy.get('terms_review') if isinstance(policy.get('terms_review'), dict) else {}
    robots = policy.get('robots') if isinstance(policy.get('robots'), dict) else {}
    error = item.get('error') if isinstance(item.get('error'), dict) else None
    return {
        'index': item.get('index'),
        'url': item.get('url'),
        'success': bool(item.get('success')),
        'replayed': bool(item.get('replayed')),
        'continuation_required': bool(item.get('continuation_required')),
        'job': {
            'id': job.get('id') or '',
            'execution_state': job.get('execution_state') or '',
            'phase': job.get('phase') or '',
            'progress_percent': job.get('progress_percent') or 0,
        },
        'source_id': item.get('source_id') or '',
        'source_version_id': item.get('source_version_id') or '',
        'policy': {
            'operational_enforced': bool(policy.get('operational_enforced')),
            'terms_review': {
                'required': bool(terms.get('required')),
                'status': terms.get('status') or 'pending',
            },
            'robots': {
                'policy': robots.get('policy') or 'not_checked',
                'outcome': robots.get('outcome') or 'not_checked',
                'allowed': bool(robots.get('allowed')),
                'error_code': robots.get('error_code') or '',
            },
        },
        'error': None if not error else {
            'code': error.get('code') or '',
            'retryable': bool(error.get('retryable')),
        },
    }


def _project_alert(row):
    row = row if isinstance(row, dict) else {}
    item = {field: row.get(field) for field in ALERT_FIELDS}
    item['source_ids'] = list(item.get('source_ids') or [])
    item['severity_label'] = SEVERITY_LABELS.get(
        str(item.get('severity') or ''), item.get('severity')
    )
    return item


def list_suggestions(params, user):
    """按状态、关键词与分页列出官方来源建议。"""
    params = params if isinstance(params, dict) else {}
    status = str(params.get('status') or 'pending').strip().lower() or 'pending'
    if status not in SUGGESTION_STATUSES:
        raise OfficialSourceFailure('status 不是受支持的官方来源建议状态。')
    search = _text(params.get('search'), 'search', MAX_SEARCH)
    page = _int_value(params.get('page'), 'page', 1, 1, 100000)
    page_size = _int_value(params.get('page_size'), 'page_size', 20, 1, 100)
    trace_id = _text(params.get('trace_id'), 'trace_id', MAX_SUGGESTION_ID)
    engine = _supplement_service()
    try:
        payload = engine.list_official_source_suggestions(
            tenant_id=_tenant(user),
            status=status,
            search=search,
            trace_id=trace_id,
            page=page,
            page_size=page_size,
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, OfficialSourceFailure):
            raise
        _translate(exc)
    payload = payload if isinstance(payload, dict) else {}
    return {
        'items': [_project_suggestion(row) for row in payload.get('items') or []],
        'total': int(payload.get('total') or 0),
        'page': int(payload.get('page') or page),
        'page_size': int(payload.get('page_size') or page_size),
        'total_pages': int(payload.get('total_pages') or 1),
    }


def _review_fields(data):
    data = data if isinstance(data, dict) else {}
    return {
        'vendor': _text(data.get('vendor'), 'vendor', 128),
        'product_model': _text(data.get('product_model'), 'product_model', 256),
        'software_release': _text(data.get('software_release'), 'software_release', 128),
        'feature': _text(data.get('feature'), 'feature', 128),
        'url': _text(data.get('url'), 'url', MAX_URL),
        'source_kind': _text(data.get('source_kind'), 'source_kind', 64),
    }


def review_suggestion(suggestion_id, data, user):
    """复核一条官方来源建议：通过会触发官方 URL 导入与回检。"""
    suggestion_id = _text(suggestion_id, 'suggestion_id', MAX_SUGGESTION_ID, required=True)
    data = data if isinstance(data, dict) else {}
    decision = str(data.get('decision') or '').strip().lower()
    if decision not in {'approve', 'reject'}:
        raise OfficialSourceFailure(ERROR_MESSAGES['OFFICIAL_SUGGESTION_DECISION_INVALID'])
    fields = _review_fields(data)
    engine = _supplement_service()
    try:
        row = engine.review_official_source_suggestion(
            suggestion_id,
            tenant_id=_tenant(user),
            user=user if isinstance(user, dict) else {},
            decision=decision,
            fields=fields,
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, OfficialSourceFailure):
            raise
        _translate(exc)
    return _project_suggestion(row)


def _seed_items(items):
    if not isinstance(items, (list, tuple)):
        raise OfficialSourceFailure(ERROR_MESSAGES['SEED_ITEMS_INVALID'])
    if not 1 <= len(items) <= MAX_SEED_ITEMS:
        raise OfficialSourceFailure(ERROR_MESSAGES['SEED_BATCH_SIZE_INVALID'])
    cleaned = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise OfficialSourceFailure(ERROR_MESSAGES['SEED_ITEM_INVALID'])
        prefix = f'第 {index + 1} 条 Seed 的 '
        terms = _text(item.get('terms_review_status'), 'terms_review_status', 32).lower()
        if terms not in {'approved', 'waived', 'not_required'}:
            raise OfficialSourceFailure(
                f'{prefix}terms_review_status 只能是 approved、waived 或 not_required。'
            )
        version_scope = item.get('version_scope')
        if not isinstance(version_scope, dict):
            raise OfficialSourceFailure(f'{prefix}version_scope 必须是对象。')
        primary = _text(version_scope.get('primary'), 'version_scope.primary', 128, required=True)
        compatibility = _text(
            version_scope.get('compatibility'), 'version_scope.compatibility', 128, required=True
        )
        entry = {
            'url': _text(item.get('url'), 'url', MAX_URL, required=True),
            'source_kind': _text(item.get('source_kind'), 'source_kind', 64) or 'product_page',
            'vendor': _text(item.get('vendor'), 'vendor', 128, required=True),
            'product_family': _text(item.get('product_family'), 'product_family', 256, required=True),
            'version_scope': {'primary': primary, 'compatibility': compatibility},
            'terms_review_status': terms,
            'reviewer': _text(item.get('reviewer'), 'reviewer', 256),
            'reviewed_at': _text(item.get('reviewed_at'), 'reviewed_at', 128),
            'feature': _text(item.get('feature'), 'feature', 128),
            'name': _text(item.get('name'), 'name', 256),
            'description': _text(item.get('description'), 'description', 4000),
            'request_id': _text(item.get('request_id'), 'request_id', MAX_REQUEST_ID),
            'max_retries': _int_value(item.get('max_retries'), 'max_retries', 1, 0, 5),
        }
        cleaned.append({key: value for key, value in entry.items() if value != ''})
    return cleaned


def submit_seed_batch(data, user):
    """批量采集已复核的官方 URL：限速、并发与退避由引擎执行。"""
    data = data if isinstance(data, dict) else {}
    items = _seed_items(data.get('items'))
    rate = _int_value(
        data.get('rate_limit_per_minute'), 'rate_limit_per_minute', 6, 1, MAX_RATE_LIMIT_PER_MINUTE
    )
    concurrency = _int_value(
        data.get('concurrency'), 'concurrency', 2, 1, MAX_CONCURRENCY
    )
    backoff = _float_value(
        data.get('backoff_base_seconds'), 'backoff_base_seconds', 0.25, 0.0, MAX_BACKOFF_SECONDS
    )
    request_id = _text(data.get('request_id'), 'request_id', MAX_REQUEST_ID)
    engine = _seed_service()
    try:
        payload = engine.collect_official_seed_batch(
            user if isinstance(user, dict) else {},
            items,
            rate_limit_per_minute=rate,
            concurrency=concurrency,
            backoff_base_seconds=backoff,
            request_id=request_id,
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, OfficialSourceFailure):
            raise
        _translate(exc)
    payload = payload if isinstance(payload, dict) else {}
    items = [_project_seed_item(item) for item in payload.get('items') or []]
    alerts = [_project_alert(alert) for alert in payload.get('alerts') or []]
    return {
        'batch_id': payload.get('batch_id') or '',
        'item_count': int(payload.get('item_count') or len(items)),
        'succeeded_count': int(payload.get('succeeded_count') or 0),
        'failed_count': int(payload.get('failed_count') or 0),
        'rate_limit_per_minute': int(payload.get('rate_limit_per_minute') or rate),
        'concurrency': int(payload.get('concurrency') or concurrency),
        'backoff_base_seconds': float(payload.get('backoff_base_seconds') or backoff),
        'elapsed_ms': int(payload.get('elapsed_ms') or 0),
        'items': items,
        'alerts': alerts,
    }


def list_site_alerts(params, user):
    """列出官方来源站点的失败告警（只读，不含站点明细）。"""
    params = params if isinstance(params, dict) else {}
    host = _text(params.get('host'), 'host', 255)
    status = _text(params.get('status'), 'status', 16).lower()
    if status and status not in {'open', 'resolved'}:
        raise OfficialSourceFailure(ERROR_MESSAGES['SITE_ALERT_STATUS_INVALID'])
    limit = _int_value(params.get('limit'), 'limit', 50, 1, MAX_ALERT_LIMIT)
    engine = _seed_service()
    try:
        rows = engine.list_site_anomaly_alerts(
            user if isinstance(user, dict) else {}, host=host, status=status, limit=limit
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, OfficialSourceFailure):
            raise
        _translate(exc)
    items = [_project_alert(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


__all__ = [
    'ALERT_FIELDS',
    'ERROR_MESSAGES',
    'OfficialSourceFailure',
    'SEED_ITEM_FIELDS',
    'SUGGESTION_FIELDS',
    'SUGGESTION_STATUSES',
    'list_site_alerts',
    'list_suggestions',
    'review_suggestion',
    'submit_seed_batch',
]
