"""知识目录自定义集合（CAT-018）。

官方产品目录始终只读；自定义集合只保存对目录型号的不透明引用，并按租户
隔离。引擎当前把集合元数据保存在进程内注册表（contract-only），这里只做
参数校验、错误中文化与字段投影，不复制或改写官方目录事实。
"""
from __future__ import annotations

from .services import _text

PERSISTENCE_NOTICE = (
    '自定义集合当前由引擎的进程内注册表承载，重启后需要重新登记。'
)

STATUSES = ('all', 'draft', 'active', 'disabled', 'archived')
COLLECTION_FIELDS = (
    'id', 'code', 'name', 'description', 'collection_kind', 'status', 'acl',
    'catalog_model_refs', 'official', 'read_only', 'mutable_fields',
    'created_at', 'updated_at', 'created_by', 'updated_by', 'audit_events',
)
AUDIT_FIELDS = (
    'event_id', 'created_at', 'operation', 'before_status', 'after_status',
)
MUTABLE_FIELDS = ('name', 'description', 'acl', 'catalog_model_refs', 'status')

ERROR_MESSAGES = {
    'COLLECTION_PERMISSION_DENIED': '没有管理该知识目录集合的权限。',
    'COLLECTION_FIELD_INVALID': '集合字段不合法。',
    'COLLECTION_ACL_INVALID': 'acl 必须是受限的字符串列表。',
    'COLLECTION_ACL_FIELD_FORBIDDEN': 'acl 包含不支持的字段。',
    'COLLECTION_MODEL_REFS_INVALID': 'catalog_model_refs 必须是最多 500 项的数组。',
    'COLLECTION_STATUS_INVALID': 'status 仅支持 draft、active、disabled、archived。',
    'COLLECTION_PAYLOAD_INVALID': '请求体必须是对象。',
    'COLLECTION_KIND_SERVER_AUTHORITY': '集合类型由服务端控制，不能手工指定。',
    'COLLECTION_FIELD_FORBIDDEN': '包含不可写的字段。',
    'COLLECTION_CODE_INVALID': (
        'code 必须是 3–64 位小写字母、数字、下划线或连字符，且以字母或数字开头。'
    ),
    'COLLECTION_CODE_CONFLICT': '相同 code 的自定义集合已存在。',
    'COLLECTION_OFFICIAL_READ_ONLY': '官方目录只读，不能修改。',
    'COLLECTION_IDENTITY_IMMUTABLE': '集合标识与租户字段不可修改。',
    'COLLECTION_NOT_FOUND': '自定义集合不存在。',
    'COLLECTION_ARCHIVED': '已归档的集合不能再修改。',
    'COLLECTION_STALE': '集合已被其他操作修改，请刷新后重试。',
}


class CollectionError(ValueError):
    """带状态码的中文集合错误。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _engine():
    from netops.engine.services import catalog_collection_service

    return catalog_collection_service


def _call(function, *args, **kwargs):
    engine = _engine()
    try:
        return function(engine, *args, **kwargs)
    except engine.CatalogCollectionError as exc:
        code = str(getattr(exc, 'code', '') or '')
        message = ERROR_MESSAGES.get(code, '自定义集合操作失败。')
        status_code = getattr(exc, 'status_code', 400)
        try:
            status_code = int(status_code)
        except (TypeError, ValueError):
            status_code = 400
        raise CollectionError(message, status_code=status_code, code=code) from exc


def _audit_events(events):
    items = []
    for event in list(events or [])[-5:]:
        event = event if isinstance(event, dict) else {}
        items.append({field: event.get(field) for field in AUDIT_FIELDS})
    return items


def _project(row):
    row = row if isinstance(row, dict) else {}
    item = {field: row.get(field) for field in COLLECTION_FIELDS if field != 'audit_events'}
    item['audit_events'] = _audit_events(row.get('audit_events'))
    return item


def _writer(audit_writer):
    if not callable(audit_writer):
        return None
    return audit_writer


def boundary():
    payload = _call(lambda engine: engine.collection_boundary())
    payload = payload if isinstance(payload, dict) else {}
    return {
        'persistence_status': payload.get('persistence_status'),
        'persistence_notice': PERSISTENCE_NOTICE,
        'official_catalog': payload.get('official_catalog') or {},
        'custom_collection': payload.get('custom_collection') or {},
    }


def list_collections(params, user):
    params = params if isinstance(params, dict) else {}
    status = (_text(params.get('status'), 'status', 32) or 'all').lower()
    if status not in STATUSES:
        raise ValueError('status 仅支持：' + '、'.join(STATUSES) + '。')
    payload = _call(lambda engine: engine.list_custom_collections(user, status=status))
    payload = payload if isinstance(payload, dict) else {}
    items = [_project(row) for row in payload.get('items') or []]
    return {
        'items': items,
        'total': len(items),
        'status': status,
        'persistence_status': payload.get('persistence_status'),
        'persistence_notice': PERSISTENCE_NOTICE,
        'collection_kind': payload.get('collection_kind'),
        'read_only': bool(payload.get('read_only')),
        'boundary': payload.get('boundary') or {},
    }


def _create_payload(data):
    data = data if isinstance(data, dict) else {}
    payload = {}
    for field, limit, required in (
        ('code', 64, True), ('name', 128, True), ('description', 1024, False),
    ):
        value = _text(data.get(field), field, limit, required=required)
        if value or field in data:
            payload[field] = value
    for field in ('acl', 'catalog_model_refs'):
        if field in data and data.get(field) is not None:
            payload[field] = data.get(field)
    if not payload.get('code'):
        raise ValueError('code 不能为空')
    if not payload.get('name'):
        raise ValueError('name 不能为空')
    return payload


def create_collection(data, user, *, audit_writer=None):
    payload = _create_payload(data)
    row = _call(
        lambda engine: engine.create_custom_collection(
            user, payload, audit_writer=_writer(audit_writer)
        )
    )
    return _project(row)


def _update_payload(data):
    data = data if isinstance(data, dict) else {}
    payload = {}
    for field, limit in (
        ('name', 128), ('description', 1024), ('status', 32),
    ):
        if field in data and data.get(field) is not None:
            payload[field] = _text(data.get(field), field, limit, required=field != 'description')
    for field in ('acl', 'catalog_model_refs'):
        if field in data and data.get(field) is not None:
            payload[field] = data.get(field)
    if not payload:
        raise ValueError('没有可更新的字段')
    return payload


def update_collection(collection_id, data, user, *, audit_writer=None):
    data = data if isinstance(data, dict) else {}
    payload = _update_payload(data)
    expected = _text(data.get('expected_updated_at'), 'expected_updated_at', 64)
    row = _call(
        lambda engine: engine.update_custom_collection(
            user,
            collection_id,
            payload,
            expected_updated_at=expected,
            audit_writer=_writer(audit_writer),
        )
    )
    return _project(row)


def archive_collection(collection_id, data, user, *, audit_writer=None):
    data = data if isinstance(data, dict) else {}
    confirm = data.get('confirm')
    if confirm not in (True, 'true', 'True', 1, '1'):
        raise ValueError('归档自定义集合必须携带 confirm=true。')
    expected = _text(data.get('expected_updated_at'), 'expected_updated_at', 64)
    row = _call(
        lambda engine: engine.archive_custom_collection(
            user,
            collection_id,
            expected_updated_at=expected,
            audit_writer=_writer(audit_writer),
        )
    )
    return _project(row)
