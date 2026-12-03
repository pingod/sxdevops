"""知识导入作业与企业 SOP / 本地官方文件导入（ING-004/005/017）。

引擎把导入作业保存在进程内管线（contract-only）：作业有阶段、执行状态、
进度计数与错误明细，取消与重试都是显式控制动作，重试会生成子作业而不是
原地复用失败作业。企业 SOP 与本地官方文件是两条不同的导入边界：前者强制
INTERNAL 分类且不接受外部 URL，后者要求来源 URL 命中官方白名单并携带条款
复核与证据 URL。

这里只做参数收敛、错误中文化与字段投影，不复制或改写引擎的作业事实，也不
透出 tenant/owner/fencing/idempotency 等内部字段。
"""
from __future__ import annotations

import json
import os

from .services import _flag, _int_value, _text

# 与上游 ``_read_local_file`` 一致：单文件 20 MB 硬上限，先读再交给引擎校验。
MAX_IMPORT_BYTES = 20_000_000

JOB_SUMMARY_FIELDS = (
    'id', 'job_kind', 'status', 'lifecycle_status', 'execution_state', 'phase',
    'phase_started_at', 'started_at', 'finished_at', 'created_at', 'updated_at',
    'retry_of_job_id', 'total_count', 'processed_count', 'parsed_count',
    'failed_count', 'succeeded_count', 'skipped_count', 'retryable_failed_count',
    'error_count', 'progress_percent', 'retry_count', 'max_retries', 'attempt_no',
    'next_retry_at', 'last_error_code', 'last_error_at', 'cancel_requested_at',
    'cancelled_at', 'lease_held',
)
ERROR_FIELDS = (
    'code', 'safe_message', 'phase', 'item_id', 'source_id', 'attempt_no',
    'retryable', 'occurred_at',
)
SOURCE_FIELDS = (
    'id', 'name', 'canonical_url', 'source_type', 'source_kind', 'status',
    'trust_level', 'validation_status', 'fetch_enabled',
)
VERSION_FIELDS = (
    'id', 'version_no', 'content_hash', 'byte_size', 'status', 'created_at',
)
PROVENANCE_FIELDS = (
    'proof_type', 'content_hash', 'byte_size', 'captured_at', 'filename',
    'content_type', 'classification', 'vendor', 'product_family',
    'terms_review_status',
)
OFFICIAL_FETCH_FIELDS = (
    'final_url', 'status_code', 'content_type', 'bytes_read', 'elapsed_ms',
    'source_etag', 'source_last_modified', 'not_modified',
)
OFFICIAL_DOCUMENT_FIELDS = ('id', 'document_id', 'status', 'lifecycle_status', 'created_at')
OFFICIAL_DOCUMENT_VERSION_FIELDS = (
    'id', 'version_no', 'content_hash', 'byte_size', 'status', 'document_kind',
    'created_at',
)
OFFICIAL_OBSERVATION_FIELDS = ('id', 'outcome', 'detection_type', 'http_status', 'checked_at')
OFFICIAL_PUBLICATION_FIELDS = (
    'published', 'replayed', 'document_id', 'chunk_count', 'content_hash',
    'parser_name', 'parser_version', 'cleaner_name', 'cleaner_version',
)

EXECUTION_STATE_LABELS = {
    'queued': '排队中',
    'running': '执行中',
    'retry_wait': '等待重试',
    'paused': '已暂停',
    'cancel_requested': '等待取消',
    'cancelled': '已取消',
    'succeeded': '已完成',
    'failed': '已失败',
}
PHASE_LABELS = {
    'accepted': '已受理',
    'scoped': '已定范围',
    'fetched': '已获取',
    'parsed': '已解析',
    'normalized': '已归一化',
    'classified': '已分类',
    'chunked': '已分块',
    'embedded': '已向量化',
    'indexed': '已索引',
    'validated': '已校验',
    'committed': '已提交',
    'completed': '已完成',
    'failed': '失败',
    'cancelled': '已取消',
}

ERROR_MESSAGES = {
    # 作业控制
    'JOB_NOT_FOUND': '导入作业不存在。',
    'INVALID_PIPELINE_INPUT': '导入作业查询参数不合法。',
    'INVALID_SCOPE': '导入范围不合法。',
    'CANCEL_NOT_ALLOWED': '当前状态的导入作业不能取消。',
    'CANCELLED_WITHOUT_REQUEST': '取消作业前必须先提交取消请求。',
    'CANCEL_NOT_REQUESTED': '该作业没有待确认的取消请求。',
    'RETRY_NOT_ALLOWED': '仅失败的导入作业可以重试。',
    'RETRY_ALREADY_SCHEDULED': '该作业已安排重试，请勿重复提交。',
    'RETRY_BUDGET_EXHAUSTED': '该作业的重试次数已用尽。',
    'IDEMPOTENCY_KEY_CONFLICT': '相同幂等键对应了不同的导入内容。',
    'FAILED_WITHOUT_ERROR': '失败作业缺少错误信息，无法重试。',
    'INVALID_RETRY_BACKOFF': '重试退避参数不合法。',
    'STALE_LEASE': '作业租约已失效，请刷新后重试。',
    'INVALID_EXECUTION_TRANSITION': '作业执行状态流转不合法。',
    'INVALID_PHASE_TRANSITION': '作业阶段流转不合法。',
    'PROGRESS_INVARIANT_VIOLATION': '作业进度计数不满足约束。',
    # 导入参数
    'IMPORT_INPUT_INVALID': '导入参数不合法。',
    'IMPORT_RETRY_INVALID': 'max_retries 必须是 0–5 的整数。',
    'IMPORT_VERSION_SCOPE_INVALID': 'version_scope 必须包含 primary 与 compatibility。',
    'IMPORT_SOURCE_KIND_INVALID': 'source_kind 不是受支持的官方来源类型。',
    'SOP_EXTERNAL_SOURCE_FORBIDDEN': '企业 SOP 导入不接受外部来源 URL。',
    'SOP_CLASSIFICATION_FORBIDDEN': '企业 SOP 导入固定为 INTERNAL 分类。',
    'IMPORT_TERMS_REVIEW_REQUIRED': '请先完成官方来源的条款复核。',
    'PROVENANCE_EVIDENCE_URL_MISMATCH': '证据 URL 必须与复核后的官方来源一致。',
    # 本地文件边界
    'LOCAL_FILE_CONTENT_INVALID': '未收到可用的文件内容。',
    'LOCAL_FILE_EMPTY': '导入文件不能为空。',
    'LOCAL_FILE_TOO_LARGE': '导入文件不能超过 20 MB。',
    'LOCAL_FILE_NAME_INVALID': '文件名不合法。',
    'LOCAL_FILE_TYPE_FORBIDDEN': '不支持该文件类型。',
    'LOCAL_FILE_CONTENT_TYPE_MISMATCH': '文件类型与扩展名不一致。',
    'LOCAL_FILE_MAGIC_MISMATCH': '文件内容与声明的格式不符。',
    'LOCAL_FILE_BINARY_FORBIDDEN': '文本文件包含二进制内容。',
    'LOCAL_FILE_ENCODING_INVALID': '文本文件必须为 UTF-8 编码。',
    # 来源登记
    'SOURCE_PERMISSION_DENIED': '没有登记知识来源的权限。',
    'SOURCE_NOT_FOUND': '知识来源不存在。',
    'SOURCE_NOT_COLLECTABLE': '知识来源当前状态不可导入。',
    'SOURCE_VALIDATION_FAILED': '知识来源未通过校验。',
    'SOURCE_URL_CONFLICT': '该来源 URL 已存在。',
    'TENANT_SCOPE_DENIED': '来源不在当前租户范围内。',
    'ALLOWLIST_UNAVAILABLE': '官方来源白名单不可用，暂时无法导入本地官方文件。',
    'OFFICIAL_SOURCE_NOT_ALLOWLISTED': '该来源不在官方来源白名单内。',
    'OFFICIAL_URL_NOT_ALLOWLISTED': '该官方 URL 不在官方来源白名单内。',
    'SECRET_FIELD_FORBIDDEN': '来源元数据不能包含密钥类字段。',
    'SECRET_VALUE_FORBIDDEN': '来源元数据不能包含授权信息。',
    'PUBLISH_CONTENT_EMPTY': '官方页面没有可入库的正文内容。',
    'PUBLISH_SOURCE_INVALID': '官方来源 URL 不合法，无法发布。',
    'PUBLISH_METADATA_INVALID': '官方来源缺少厂商或产品系列，无法发布。',
    'UNKNOWN_SOURCE_KIND': '来源类型不在官方来源分类内。',
    'INVALID_URL': '来源 URL 不合法。',
    'URL_SCHEME_FORBIDDEN': '官方来源仅支持 HTTPS。',
    'URL_QUERY_FORBIDDEN': '来源 URL 不能包含查询参数。',
    'URL_FRAGMENT_FORBIDDEN': '来源 URL 不能包含锚点。',
    'URL_USERINFO_FORBIDDEN': '来源 URL 不能包含用户信息。',
}
DEFAULT_ERROR = '导入作业操作失败。'


class IngestionError(ValueError):
    """带状态码的中文导入错误。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _pipeline_engine():
    from netops.engine.services import ingestion_pipeline_service

    return ingestion_pipeline_service


def _sop_engine():
    from netops.engine.services import enterprise_sop_import_service

    return enterprise_sop_import_service


def _official_engine():
    from netops.engine.services import local_official_file_import_service

    return local_official_file_import_service


def _official_url_engine():
    from netops.engine.services import official_url_import_service

    return official_url_import_service


def _source_engine():
    from netops.engine.services import knowledge_v1_source_service

    return knowledge_v1_source_service


def _status_code(exc, default=400):
    try:
        return int(getattr(exc, 'status_code', default) or default)
    except (TypeError, ValueError):
        return default


def _translate(exc, *, code=''):
    code = str(code or getattr(exc, 'code', '') or '')
    message = ERROR_MESSAGES.get(code, DEFAULT_ERROR)
    raise IngestionError(message, status_code=_status_code(exc), code=code) from exc


def _call_pipeline(function, *args, **kwargs):
    engine = _pipeline_engine()
    try:
        return function(engine.ingestion_pipeline, *args, **kwargs)
    except engine.IngestionPipelineError as exc:
        _translate(exc)


def _actor(user):
    user = user if isinstance(user, dict) else {}
    return _text(
        user.get('id') or user.get('username') or 'system', 'actor', 256, required=True
    )


def _tenant(user):
    from netops.engine.core.tenant_policy import (
        tenant_scope_for_user,
        tenant_scope_is_enabled,
    )

    tenant = tenant_scope_for_user(user)
    if tenant is not None:
        return tenant
    return 'tenant-default' if tenant_scope_is_enabled() else None


def _owner_scope(user):
    """能管理全部导入作业的账号不按 owner 收窄，其余只看到自己创建或系统作业。"""
    from netops.engine.core.rbac import authorize_resource

    try:
        if authorize_resource(user, 'knowledge_import', 'manage', tenant_id=None):
            return None
    except Exception:  # noqa: BLE001 - 权限探测失败时按最窄范围处理
        pass
    return _actor(user)


def _project_error(row):
    row = row if isinstance(row, dict) else {}
    item = {field: row.get(field) for field in ERROR_FIELDS}
    item['code_label'] = ERROR_MESSAGES.get(str(item.get('code') or ''), '导入失败')
    return item


def _project_job(snapshot, *, detail=False):
    row = snapshot if isinstance(snapshot, dict) else {}
    item = {field: row.get(field) for field in JOB_SUMMARY_FIELDS}
    item['execution_state_label'] = EXECUTION_STATE_LABELS.get(
        str(item.get('execution_state') or ''), item.get('execution_state')
    )
    item['phase_label'] = PHASE_LABELS.get(str(item.get('phase') or ''), item.get('phase'))
    try:
        item['progress_percent'] = float(row.get('progress_percent') or 0)
    except (TypeError, ValueError):
        item['progress_percent'] = 0.0
    if not detail:
        return item
    item['cancellation_reason'] = str(row.get('cancellation_reason') or '')
    item['errors'] = [_project_error(entry) for entry in row.get('errors') or []]
    item['phase_history'] = [
        {
            'before': entry.get('before'),
            'after': entry.get('after'),
            'after_label': PHASE_LABELS.get(str(entry.get('after') or ''), entry.get('after')),
            'created_at': entry.get('created_at'),
        }
        for entry in row.get('phase_history') or []
        if isinstance(entry, dict)
    ]
    item['audit_events'] = [
        {
            'event_type': entry.get('event_type'),
            'attempt_no': entry.get('attempt_no'),
            'created_at': entry.get('created_at'),
        }
        for entry in row.get('audit_events') or []
        if isinstance(entry, dict)
    ]
    return item


def _project_source(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in SOURCE_FIELDS}


def _project_version(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in VERSION_FIELDS}


def _project_provenance(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in PROVENANCE_FIELDS}


def _project_official_fetch(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in OFFICIAL_FETCH_FIELDS}


def _project_document(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in OFFICIAL_DOCUMENT_FIELDS}


def _project_document_version(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in OFFICIAL_DOCUMENT_VERSION_FIELDS}


def _project_observation(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    return {field: row.get(field) for field in OFFICIAL_OBSERVATION_FIELDS}


def _project_publication(row):
    row = row if isinstance(row, dict) else {}
    if not row:
        return None
    item = {field: row.get(field) for field in OFFICIAL_PUBLICATION_FIELDS}
    item['published'] = bool(row.get('published'))
    item['replayed'] = bool(row.get('replayed'))
    item['chunk_count'] = int(row.get('chunk_count') or 0)
    return item


def _job_snapshot(job):
    if hasattr(job, 'to_public_dict'):
        return job.to_public_dict()
    return job if isinstance(job, dict) else {}


def _public_import_result(result):
    result = result if isinstance(result, dict) else {}
    return {
        'success': bool(result.get('success')),
        'replayed': bool(result.get('replayed')),
        'continuation_required': bool(result.get('continuation_required')),
        'classification': result.get('classification'),
        'job': _project_job(_job_snapshot(result.get('job')), detail=True),
        'source': _project_source(result.get('source')),
        'version': _project_version(result.get('version')),
        'provenance': _project_provenance(result.get('provenance')),
        'error': _project_error(result.get('error')) if result.get('error') else None,
    }


def _public_official_url_result(result):
    result = result if isinstance(result, dict) else {}
    return {
        'success': bool(result.get('success')),
        'replayed': bool(result.get('replayed')),
        'continuation_required': bool(result.get('continuation_required')),
        'published': bool(result.get('published')),
        'merged': bool(result.get('merged')),
        'job': _project_job(_job_snapshot(result.get('job')), detail=True),
        'source': _project_source(result.get('source')),
        'fetch': _project_official_fetch(result.get('fetch')),
        'version': _project_version(result.get('version')),
        'document': _project_document(result.get('document')),
        'document_version': _project_document_version(result.get('document_version')),
        'document_version_decision': str(result.get('document_version_decision') or ''),
        'publication': _project_publication(result.get('publication')),
        'source_observation': _project_observation(result.get('source_observation')),
        'error': _project_error(result.get('error')) if result.get('error') else None,
    }


def _params(params):
    return params if isinstance(params, dict) else {}


def list_jobs(params, user):
    """返回当前账号可见的导入作业分页摘要。"""
    params = _params(params)
    page = _int_value(params.get('page'), 'page', 1, 1, 1_000_000)
    page_size = _int_value(params.get('page_size'), 'page_size', 20, 1, 100)
    rows, total = _call_pipeline(
        lambda pipeline: pipeline.list_jobs_page(
            tenant_id=_tenant(user),
            owner_id=_owner_scope(user),
            execution_state=_text(params.get('execution_state'), 'execution_state', 32).lower(),
            phase=_text(params.get('phase'), 'phase', 32).lower(),
            job_kind=_text(params.get('job_kind'), 'job_kind', 64).lower(),
            search=_text(params.get('search'), 'search', 128),
            page=page,
            page_size=page_size,
        )
    )
    return {
        'items': [_project_job(row) for row in rows or []],
        'total': int(total or 0),
        'page': page,
        'page_size': page_size,
    }


def _get_job(job_id, user):
    job = _call_pipeline(
        lambda pipeline: pipeline.get_job(
            job_id, tenant_id=_tenant(user), owner_id=_owner_scope(user)
        )
    )
    if job is None:
        raise IngestionError(ERROR_MESSAGES['JOB_NOT_FOUND'], status_code=404, code='JOB_NOT_FOUND')
    return job


def get_job(job_id, user):
    return _project_job(_job_snapshot(_get_job(job_id, user)), detail=True)


def list_errors(job_id, user):
    job = _get_job(job_id, user)
    snapshot = _job_snapshot(job)
    return {
        'job_id': snapshot.get('id') or job_id,
        'phase': snapshot.get('phase'),
        'phase_label': PHASE_LABELS.get(str(snapshot.get('phase') or ''), snapshot.get('phase')),
        'execution_state': snapshot.get('execution_state'),
        'execution_state_label': EXECUTION_STATE_LABELS.get(
            str(snapshot.get('execution_state') or ''), snapshot.get('execution_state')
        ),
        'last_error_code': snapshot.get('last_error_code'),
        'last_error_at': snapshot.get('last_error_at'),
        'error_count': int(snapshot.get('error_count') or 0),
        'errors': [_project_error(entry) for entry in snapshot.get('errors') or []],
    }


def cancel_job(job_id, data, user):
    data = data if isinstance(data, dict) else {}
    if not _flag(data.get('confirm')):
        raise ValueError('取消导入作业必须携带 confirm=true')
    job = _call_pipeline(
        lambda pipeline: pipeline.request_cancel(
            job_id,
            tenant_id=_tenant(user),
            owner_id=_owner_scope(user),
            actor=_actor(user),
            reason=_text(data.get('reason'), 'reason', 1024),
            request_id=_text(data.get('request_id'), 'request_id', 256),
        )
    )
    return _project_job(_job_snapshot(job), detail=True)


def retry_job(job_id, data, user):
    data = data if isinstance(data, dict) else {}
    from netops.engine.core.tenant_policy import tenant_id_for_write

    job = _call_pipeline(
        lambda pipeline: pipeline.retry_job(
            job_id,
            tenant_id=_tenant(user),
            owner_id=_owner_scope(user),
            write_tenant_id=tenant_id_for_write(user=user),
            actor=_actor(user),
            request_id=_text(data.get('request_id'), 'request_id', 256),
        )
    )
    return _project_job(_job_snapshot(job), detail=True)


def _read_upload(upload, *, label='导入文件'):
    if upload is None:
        raise IngestionError(f'请选择要导入的{label}。')
    size = int(getattr(upload, 'size', 0) or 0)
    if size > MAX_IMPORT_BYTES:
        raise IngestionError(ERROR_MESSAGES['LOCAL_FILE_TOO_LARGE'], status_code=413, code='LOCAL_FILE_TOO_LARGE')
    try:
        content = upload.read(MAX_IMPORT_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise IngestionError('读取上传文件失败，请重试。') from exc
    if not content:
        raise IngestionError(ERROR_MESSAGES['LOCAL_FILE_EMPTY'], code='LOCAL_FILE_EMPTY')
    if len(content) > MAX_IMPORT_BYTES:
        raise IngestionError(ERROR_MESSAGES['LOCAL_FILE_TOO_LARGE'], status_code=413, code='LOCAL_FILE_TOO_LARGE')
    filename = os.path.basename(str(getattr(upload, 'name', '') or '')).strip()
    if not filename:
        raise IngestionError('上传文件缺少文件名')
    return content, filename, str(getattr(upload, 'content_type', '') or '')


def _max_retries(data):
    return _int_value(data.get('max_retries'), 'max_retries', 1, 0, 5)


def import_enterprise_sop(upload, data, user):
    """导入单个企业 SOP；分类由引擎强制为 INTERNAL。"""
    data = data if isinstance(data, dict) else {}
    content, filename, content_type = _read_upload(upload, label='企业 SOP 文件')
    payload = {
        'title': _text(data.get('title'), 'title', 256),
        'description': _text(data.get('description'), 'description', 4000),
        'owner': _text(data.get('owner'), 'owner', 256),
        'department': _text(data.get('department'), 'department', 256),
        'classification': _text(data.get('classification'), 'classification', 32) or 'INTERNAL',
        'idempotency_key': _text(data.get('idempotency_key'), 'idempotency_key', 256),
        'request_id': _text(data.get('request_id'), 'request_id', 256),
        'max_retries': _max_retries(data),
    }
    engine = _sop_engine()
    try:
        result = engine.import_enterprise_sop_file(
            user, payload, content=content, filename=filename, content_type=content_type
        )
    except engine.EnterpriseSopImportError as exc:
        _translate(exc)
    except (ValueError, TypeError, KeyError) as exc:
        raise IngestionError(str(exc) or DEFAULT_ERROR) from exc
    return _public_import_result(result)


def _version_scope(data):
    raw = data.get('version_scope')
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError) as exc:
            raise IngestionError(ERROR_MESSAGES['IMPORT_VERSION_SCOPE_INVALID'], code='IMPORT_VERSION_SCOPE_INVALID') from exc
    if isinstance(raw, dict):
        scope = {
            'primary': _text(raw.get('primary'), 'version_scope.primary', 128),
            'compatibility': _text(raw.get('compatibility'), 'version_scope.compatibility', 128),
        }
    else:
        scope = {
            'primary': _text(data.get('version_scope_primary'), 'version_scope.primary', 128),
            'compatibility': _text(data.get('version_scope_compatibility'), 'version_scope.compatibility', 128),
        }
    if not scope['primary'] or not scope['compatibility']:
        raise IngestionError(ERROR_MESSAGES['IMPORT_VERSION_SCOPE_INVALID'], code='IMPORT_VERSION_SCOPE_INVALID')
    return scope


def _check_official_source(source_url, source_kind):
    """预检官方来源白名单，未命中时给出明确中文拒绝，而不是让导入静默继续。"""
    engine = _source_engine()
    try:
        preflight = engine.validate_official_url_input(source_url, source_kind=source_kind)
    except engine.SourceRegistryError as exc:
        _translate(exc)
    except (ValueError, TypeError, KeyError) as exc:
        raise IngestionError(str(exc) or DEFAULT_ERROR) from exc
    if not preflight.get('valid'):
        raise IngestionError(
            ERROR_MESSAGES['OFFICIAL_SOURCE_NOT_ALLOWLISTED'],
            status_code=403,
            code='OFFICIAL_SOURCE_NOT_ALLOWLISTED',
        )


def import_official_file(upload, data, user):
    """导入单个本地官方文件；要求来源 URL 命中白名单并携带条款复核。"""
    data = data if isinstance(data, dict) else {}
    content, filename, content_type = _read_upload(upload, label='官方文件')
    source_url = _text(data.get('source_url'), 'source_url', 4096, required=True)
    source_kind = _text(data.get('source_kind'), 'source_kind', 64).lower() or 'product_page'
    _check_official_source(source_url, source_kind)
    payload = {
        'source_url': source_url,
        'source_kind': source_kind,
        'vendor': _text(data.get('vendor'), 'vendor', 128, required=True),
        'product_family': _text(data.get('product_family'), 'product_family', 256, required=True),
        'version_scope': _version_scope(data),
        'terms_review_status': _text(data.get('terms_review_status'), 'terms_review_status', 32).lower(),
        'reviewer': _text(data.get('reviewer'), 'reviewer', 256),
        'reviewed_at': _text(data.get('reviewed_at'), 'reviewed_at', 128),
        'evidence_url': _text(data.get('evidence_url'), 'evidence_url', 4096),
        'name': _text(data.get('name'), 'name', 256),
        'description': _text(data.get('description'), 'description', 4000),
        'idempotency_key': _text(data.get('idempotency_key'), 'idempotency_key', 256),
        'request_id': _text(data.get('request_id'), 'request_id', 256),
        'max_retries': _max_retries(data),
    }
    engine = _official_engine()
    try:
        result = engine.import_local_official_file(
            user, payload, content=content, filename=filename, content_type=content_type
        )
    except engine.LocalOfficialFileImportError as exc:
        _translate(exc)
    except (ValueError, TypeError, KeyError) as exc:
        raise IngestionError(str(exc) or DEFAULT_ERROR) from exc
    return _public_import_result(result)


def import_official_url(data, user):
    """导入单条官方 URL：白名单预检后抓取并登记版本，可选同步发布到知识库。"""
    data = data if isinstance(data, dict) else {}
    payload = {
        'url': _text(data.get('url'), 'url', 4096, required=True),
        'source_kind': _text(data.get('source_kind'), 'source_kind', 64).lower()
        or 'product_page',
        'vendor': _text(data.get('vendor'), 'vendor', 128, required=True),
        'product_family': _text(
            data.get('product_family'), 'product_family', 256, required=True
        ),
        'version_scope': _version_scope(data),
        'terms_review_status': _text(
            data.get('terms_review_status'), 'terms_review_status', 32, required=True
        ).lower(),
        'reviewer': _text(data.get('reviewer'), 'reviewer', 256),
        'reviewed_at': _text(data.get('reviewed_at'), 'reviewed_at', 128),
        'name': _text(data.get('name'), 'name', 256),
        'description': _text(data.get('description'), 'description', 4000),
        'feature': _text(data.get('feature'), 'feature', 128),
        'feature_domain': _text(data.get('feature_domain'), 'feature_domain', 128),
        'idempotency_key': _text(data.get('idempotency_key'), 'idempotency_key', 256),
        'request_id': _text(data.get('request_id'), 'request_id', 256),
        'max_retries': _max_retries(data),
        'publish_to_knowledge_base': _flag(data.get('publish_to_knowledge_base')),
    }
    engine = _official_url_engine()
    try:
        result = engine.import_single_official_url(
            user, payload, operational_policy=True
        )
    except engine.OfficialUrlImportError as exc:
        _translate(exc)
    except (ValueError, TypeError, KeyError) as exc:
        raise IngestionError(str(exc) or DEFAULT_ERROR) from exc
    return _public_official_url_result(result)
