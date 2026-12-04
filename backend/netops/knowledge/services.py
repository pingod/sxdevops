"""知识库、目录与文档管理。

覆盖目录/文档治理、ZIP 导入、单文件上传、重建索引与导出。
上传与导入复用引擎解析、分块与向量化流程；未配置外部向量模型时
使用引擎内置的本地确定性向量，不会访问外部模型。
"""
from __future__ import annotations

import os

DOCUMENT_SUMMARY_FIELDS = (
    'id', 'knowledge_base_id', 'name', 'source', 'vendor', 'platform',
    'cli_platform', 'document_id', 'document_category', 'product_family',
    'product_series', 'product_model', 'os_family', 'os_generation',
    'software_train', 'software_release', 'feature_domain', 'feature',
    'subfeature', 'risk_level', 'verification_level', 'rag_priority',
    'metadata_parse_status', 'metadata_governance_status', 'metadata_governance_reason',
    'exclude_from_rag', 'status',
    'knowledge_source_type', 'tenant_id', 'acl', 'source_trust_level',
    'created_at', 'chunk_count',
)
DOCUMENT_ACTIONS = {'enable', 'disable', 'delete'}
DOCUMENT_STATUSES = {
    'active', 'draft', 'published', 'quarantined', 'superseded', 'disabled', 'all',
}
DOCUMENT_SORT_FIELDS = {'created_at', 'name', 'vendor', 'platform', 'status', 'chunk_count'}
KNOWLEDGE_SCOPES = {'all', 'official', 'enterprise'}
REINDEX_OPERATIONS = {'reparse', 'rechunk', 'reindex'}
MAX_BATCH_DELETE = 100
MAX_IMPORT_BYTES = 64 * 1024 * 1024
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_OPTION_VENDORS = 300
MAX_OPTION_PLATFORMS = 200
MAX_OPTION_TEXT = 128
UPLOAD_EXTENSIONS = (
    '.md', '.markdown', '.txt', '.text', '.log', '.html', '.htm',
    '.json', '.yaml', '.yml', '.csv', '.xml', '.conf', '.cfg', '.ini',
)
EXPORT_TEXT_FIELDS = (
    ('source_type', 64),
    ('directory_path', 500),
    ('search', 200),
    ('vendor', 128),
    ('product_family', 256),
    ('product_series', 256),
    ('product_model', 256),
    ('os_family', 128),
    ('os_generation', 128),
    ('software_train', 128),
    ('software_release', 128),
    ('cli_platform', 128),
    ('document_category', 128),
    ('feature_domain', 128),
    ('source_trust_level', 32),
    ('metadata_governance_status', 32),
)


def _service():
    from netops.engine.ai.services.knowledge_service import knowledge_service

    return knowledge_service


def _tenant_for(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field} 不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field} 长度不能超过 {limit}')
    return text


def _flag(value):
    if isinstance(value, bool):
        return value
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _int_value(value, field, default, minimum, maximum):
    try:
        number = int(value if value not in (None, '') else default)
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数') from None
    if number < minimum or number > maximum:
        raise ValueError(f'{field} 必须在 {minimum}–{maximum} 之间')
    return number


def list_bases():
    return _service().list_knowledge_bases(tenant_id=None)


def create_base(data, user):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), 'name', 256, required=True)
    description = _text(data.get('description'), 'description', 4000) or None
    acl = data.get('acl')
    if acl is None:
        acl = {}
    if not isinstance(acl, dict):
        raise ValueError('acl 必须是对象')
    return _service().create_knowledge_base(
        name=name,
        description=description,
        created_by=str(user.get('username') or 'admin'),
        tenant_id=_tenant_for(user),
        acl=acl,
    )


def get_stats():
    return _service().get_knowledge_stats(tenant_id=None)


def _option_text(value):
    return str(value or '').strip()[:MAX_OPTION_TEXT]


def _option_count(value):
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def list_asset_options():
    """资产台账中可用的厂商/平台组合，供文档与来源元数据选择。

    引擎按 `physical_assets` 聚合；这里再做去空、去重与数量上限，
    避免异常数据撑大响应。返回的标签只包含资产台账中的名称。
    """
    payload = _service().list_asset_vendor_platform_options()
    payload = payload if isinstance(payload, dict) else {}
    vendors = []
    vendor_seen = set()
    asset_count = 0
    for entry in payload.get('vendors') or []:
        if len(vendors) >= MAX_OPTION_VENDORS:
            break
        if not isinstance(entry, dict):
            continue
        vendor = _option_text(entry.get('value') or entry.get('label'))
        if not vendor or vendor in vendor_seen:
            continue
        vendor_seen.add(vendor)
        platforms = []
        seen = set()
        for item in entry.get('platforms') or []:
            if len(platforms) >= MAX_OPTION_PLATFORMS:
                break
            if not isinstance(item, dict):
                continue
            platform = _option_text(item.get('value') or item.get('label'))
            if not platform or platform in seen:
                continue
            seen.add(platform)
            count = _option_count(item.get('asset_count'))
            platforms.append(
                {'value': platform, 'label': platform, 'asset_count': count}
            )
            asset_count += count
        vendors.append({'value': vendor, 'label': vendor, 'platforms': platforms})
    return {
        'source': str(payload.get('source') or 'physical_assets'),
        'asset_count': asset_count,
        'vendors': vendors,
    }


def _default_base(user):
    return _service().get_or_create_default_knowledge_base(
        tenant_id=None,
        created_by=str(user.get('username') or 'admin'),
    )


def list_directories(user):
    base = _default_base(user)
    return _service().list_knowledge_directories(
        knowledge_base_id=base['id'],
        tenant_id=None,
        created_by=str(user.get('username') or 'admin'),
    )


def create_directory(data, user):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), 'name', 256, required=True)
    parent_id = _text(data.get('parent_id'), 'parent_id', 256) or None
    base = _default_base(user)
    return _service().create_knowledge_directory(
        knowledge_base_id=base['id'],
        name=name,
        parent_id=parent_id,
        tenant_id=_tenant_for(user),
        created_by=str(user.get('username') or 'admin'),
    )


def rename_directory(directory_id, data, user):
    data = data if isinstance(data, dict) else {}
    name = _text(data.get('name'), 'name', 256, required=True)
    return _service().rename_knowledge_directory(
        directory_id=directory_id,
        name=name,
        tenant_id=None,
    )


def delete_directory(directory_id, user):
    return _service().delete_knowledge_directory(
        directory_id=directory_id,
        tenant_id=None,
    )


def _document_params(params):
    params = params if isinstance(params, dict) else {}
    status = str(params.get('status') or 'active').strip().lower()
    if status not in DOCUMENT_STATUSES:
        status = 'active'
    sort_by = str(params.get('sort_by') or 'created_at').strip().lower()
    if sort_by not in DOCUMENT_SORT_FIELDS:
        sort_by = 'created_at'
    sort_order = 'asc' if str(params.get('sort_order') or 'desc').strip().lower() == 'asc' else 'desc'
    return {
        'knowledge_source_type': _text(params.get('source_type'), 'source_type', 64) or None,
        'directory_path': _text(params.get('directory_path'), 'directory_path', 500) or None,
        'knowledge_scope': _text(params.get('knowledge_scope'), 'knowledge_scope', 32) or None,
        'search': _text(params.get('search'), 'search', 200),
        'vendor': _text(params.get('vendor'), 'vendor', 128),
        'product_family': _text(params.get('product_family'), 'product_family', 256),
        'product_series': _text(params.get('product_series'), 'product_series', 256),
        'product_model': _text(params.get('product_model'), 'product_model', 256),
        'os_family': _text(params.get('os_family'), 'os_family', 128),
        'os_generation': _text(params.get('os_generation'), 'os_generation', 128),
        'software_train': _text(params.get('software_train'), 'software_train', 128),
        'software_release': _text(params.get('software_release'), 'software_release', 128),
        'cli_platform': _text(params.get('cli_platform'), 'cli_platform', 128),
        'document_category': _text(params.get('document_category'), 'document_category', 128),
        'feature_domain': _text(params.get('feature_domain'), 'feature_domain', 128),
        'status': status,
        'source_trust_level': _text(params.get('source_trust_level'), 'source_trust_level', 32),
        'metadata_governance_status': _text(
            params.get('metadata_governance_status'), 'metadata_governance_status', 32
        ),
        'page': _int_value(params.get('page'), 'page', 1, 1, 100000),
        'page_size': _int_value(params.get('page_size'), 'page_size', 20, 1, 100),
        'sort_by': sort_by,
        'sort_order': sort_order,
    }


def list_documents(params):
    options = _document_params(params)
    result = _service().list_documents(tenant_id=None, **options)
    items = [
        {field: item[field] for field in DOCUMENT_SUMMARY_FIELDS if field in item}
        for item in (result.get('items') or [])
        if isinstance(item, dict)
    ]
    return {
        'items': items,
        'total': int(result.get('total') or 0),
        'page': int(result.get('page') or options['page']),
        'page_size': int(result.get('page_size') or options['page_size']),
        'total_pages': int(result.get('total_pages') or 1),
        'sort_by': options['sort_by'],
        'sort_order': options['sort_order'],
    }


def get_document(doc_id):
    document = _service().get_document_detail(doc_id, tenant_id=None)
    if not document:
        raise LookupError('文档不存在或不可见')
    return document


def document_impact(doc_id):
    return _service().get_document_action_impact(doc_id=doc_id, tenant_id=None)


def document_action(doc_id, data, user):
    data = data if isinstance(data, dict) else {}
    action = _text(data.get('action'), 'action', 32, required=True).lower()
    if action not in DOCUMENT_ACTIONS:
        raise ValueError('仅支持 enable / disable / delete 动作')
    return _service().execute_document_action(
        doc_id=doc_id,
        action=action,
        tenant_id=None,
        actor_id=str(user.get('id') or user.get('username') or 'system'),
        actor_username=str(user.get('username') or 'system'),
        confirm=_flag(data.get('confirm')),
        reason=_text(data.get('reason'), 'reason', 1024),
    )


def _export_service():
    from netops.engine.ai.services.knowledge_export_service import (
        knowledge_export_service,
    )

    return knowledge_export_service


def _reindex_service():
    from netops.engine.ai.services.knowledge_reindex_service import (
        knowledge_reindex_service,
    )

    return knowledge_reindex_service


def _bundle_importer():
    from netops.engine.ai.services.knowledge_bundle_import_service import (
        import_knowledge_bundle,
    )

    return import_knowledge_bundle


def _export_params(params):
    params = params if isinstance(params, dict) else {}
    scope = _text(params.get('knowledge_scope'), 'knowledge_scope', 32).lower()
    if scope and scope not in KNOWLEDGE_SCOPES:
        raise ValueError('knowledge_scope 仅支持 all / official / enterprise')
    status = _text(params.get('status'), 'status', 32).lower() or 'active'
    if status not in DOCUMENT_STATUSES:
        raise ValueError('status 不在允许的文档状态范围内')
    options = {}
    for field, limit in EXPORT_TEXT_FIELDS:
        options[field] = _text(params.get(field), field, limit)
    options.update({
        'knowledge_scope': scope or None,
        'status': status,
    })
    return options


def export_documents(params):
    """构建租户范围内的可移植 ZIP；不含向量、ACL 与服务端身份字段。"""
    return _export_service().build_export(
        tenant_id=None, **_export_params(params)
    )


def import_bundle(upload, user, knowledge_base_id=None):
    """导入导出的知识库 ZIP；整包校验通过后在一个事务内写入。"""
    if upload is None:
        raise ValueError('请选择要导入的 ZIP 文件')
    size = int(getattr(upload, 'size', 0) or 0)
    if size <= 0:
        raise ValueError('导入文件不能为空')
    if size > MAX_IMPORT_BYTES:
        raise ValueError(f'导入文件不能超过 {MAX_IMPORT_BYTES // (1024 * 1024)} MB')
    payload = upload.read()
    if not payload:
        raise ValueError('导入文件不能为空')
    base_id = _text(knowledge_base_id, 'knowledge_base_id', 256) or None
    return _bundle_importer()(
        payload,
        tenant_id=_tenant_for(user),
        knowledge_base_id=base_id,
    )


def upload_document(upload, data, user):
    """把单个 UTF-8 文本类文档解析、分块并写入知识库。"""
    data = data if isinstance(data, dict) else {}
    if upload is None:
        raise ValueError('请选择要上传的文档')
    filename = os.path.basename(str(getattr(upload, 'name', '') or '')).strip()
    if not filename:
        raise ValueError('上传文件缺少文件名')
    if len(filename) > 256:
        raise ValueError('文件名不能超过 256 个字符')
    extension = os.path.splitext(filename)[1].lower()
    if extension not in UPLOAD_EXTENSIONS:
        raise ValueError('仅支持 ' + ' / '.join(UPLOAD_EXTENSIONS) + ' 文件')
    size = int(getattr(upload, 'size', 0) or 0)
    if size <= 0:
        raise ValueError('上传文件不能为空')
    if size > MAX_UPLOAD_BYTES:
        raise ValueError(f'上传文件不能超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB')
    payload = upload.read()
    if not payload:
        raise ValueError('上传文件不能为空')
    try:
        content = payload.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('文档必须为 UTF-8 编码') from exc
    if not content.strip():
        raise ValueError('文档内容不能为空')

    tenant_id = _tenant_for(user)
    service = _service()
    base_id = _text(data.get('knowledge_base_id'), 'knowledge_base_id', 256)
    if base_id:
        bases = service.list_knowledge_bases(tenant_id=tenant_id)
        if not any(str(item.get('id')) == base_id for item in bases):
            raise ValueError('知识库不存在或不属于当前租户')
    else:
        created_by = str(user.get('id') or user.get('username') or 'system')
        base = service.get_or_create_default_knowledge_base(
            tenant_id=tenant_id, created_by=created_by
        )
        base_id = str(base.get('id') or '')
        if not base_id:
            raise ValueError('默认知识库不可用')
    vendor = _text(data.get('vendor'), 'vendor', 128) or 'all'
    platform = _text(data.get('platform'), 'platform', 128)
    directory_path = _text(data.get('directory_path'), 'directory_path', 500)
    metadata = {'source_relative_path': directory_path} if directory_path else {}
    result = service.add_document_and_chunk(
        knowledge_base_id=base_id,
        name=filename,
        content=content,
        vendor=vendor,
        platform=platform or None,
        knowledge_source_type='user_document',
        tenant_id=tenant_id,
        source_trust_level='internal',
        metadata=metadata,
        source=f'upload:{filename}',
    )
    payload = dict(result) if isinstance(result, dict) else {}
    payload['knowledge_base_id'] = base_id
    return payload


def create_reindex_job(doc_id, data, user):
    data = data if isinstance(data, dict) else {}
    operation = _text(data.get('operation'), 'operation', 32, required=True).lower()
    if operation not in REINDEX_OPERATIONS:
        raise ValueError('operation 仅支持 reparse / rechunk / reindex')
    return _reindex_service().create_job(
        tenant_id=_tenant_for(user),
        scope={'document_id': doc_id},
        dry_run=_flag(data.get('dry_run')),
        run_async=True,
        operation=operation,
    )


def get_reindex_job(job_id):
    job = _reindex_service().get_status(job_id)
    if not job:
        raise LookupError('重建任务不存在')
    return job


def batch_delete(data, user):
    data = data if isinstance(data, dict) else {}
    doc_ids = data.get('doc_ids')
    if not isinstance(doc_ids, list):
        raise ValueError('doc_ids 必须是数组')
    normalized = []
    for item in doc_ids:
        text = _text(item, 'doc_ids', 256)
        if text and text not in normalized:
            normalized.append(text)
    if not normalized:
        raise ValueError('doc_ids 不能为空')
    if len(normalized) > MAX_BATCH_DELETE:
        raise ValueError(f'单次最多删除 {MAX_BATCH_DELETE} 个文档')
    if not _flag(data.get('confirm')):
        raise ValueError('批量删除需要 confirm=true')
    reason = _text(data.get('reason'), 'reason', 1024) or 'confirmed batch delete'
    actions = []
    for doc_id in normalized:
        try:
            actions.append(document_action(doc_id, {
                'action': 'delete',
                'confirm': True,
                'reason': reason,
            }, user))
        except Exception as exc:  # noqa: BLE001 - 不存在的文档按已删除跳过
            if getattr(exc, 'code', '') == 'KNOWLEDGE_DOCUMENT_NOT_FOUND' or isinstance(exc, LookupError):
                continue
            raise
    return {'deleted_count': len(actions), 'requested': len(normalized), 'actions': actions}