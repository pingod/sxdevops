"""产品目录版本导入与回滚（CAT-015）。

引擎把目录版本保存在进程内注册表（contract-only）：版本包含一组产品型号与
别名，导入后成为租户当前目录，回滚则切回历史版本。这里只做参数校验、错误
中文化与字段投影，不复制或改写引擎的版本事实，也不透出租户标识。
"""
from __future__ import annotations

from .services import _text

PERSISTENCE_NOTICE = '目录版本当前由引擎的进程内注册表承载，重启后回到官方种子版本。'

VERSION_FIELDS = (
    'version_id', 'version', 'content_hash', 'active', 'is_seed',
    'model_count', 'alias_count', 'created_by', 'created_at',
)
AUDIT_FIELDS = (
    'event_id', 'created_at', 'operation', 'before_version_id',
    'after_version_id', 'total_changes',
)

ERROR_MESSAGES = {
    'BUNDLE_INVALID': '版本包必须是对象。',
    'BUNDLE_MODEL_INVALID': 'models 中的每一项都必须是对象。',
    'BUNDLE_ALIAS_INVALID': 'aliases 中的每一项都必须是对象。',
    'BUNDLE_FIELD_INVALID': '版本包字段为空或超出长度限制。',
    'VERSION_INVALID': 'version 仅支持 1–64 位字母、数字、点、下划线或连字符。',
    'MODEL_COUNT_INVALID': 'models 必须包含 1–5000 条记录。',
    'MODEL_DUPLICATE': '同一版本内 product_model_id 不能重复。',
    'MODEL_STATUS_INVALID': '型号状态不在允许范围内。',
    'ALIAS_SET_REQUIRED': '版本包必须显式包含 aliases（可以为空数组）。',
    'ALIAS_COUNT_INVALID': 'aliases 最多 10000 条。',
    'ALIAS_KIND_INVALID': '别名类型仅支持 exact、canonical、prefix、trigram。',
    'ALIAS_STATUS_INVALID': '别名状态不在允许范围内。',
    'ALIAS_INVALID': '别名归一化失败。',
    'ALIAS_MODEL_NOT_FOUND': '别名引用的型号不在本次导入的型号集合中。',
    'ALIAS_TENANT_MISMATCH': '别名的租户必须与所属型号一致。',
    'ALIAS_DUPLICATE_ACTIVE': '存在歧义的别名必须先保持待复核状态。',
    'SOFTWARE_SCOPE_INVALID': 'software_scope 必须是对象。',
    'PLATFORM_ADVISORY_INVALID': 'platform_binding_advisory 必须是对象。',
    'DRIVER_AUTHORITY_FORBIDDEN': '版本包不能授予驱动或写入权限。',
    'SECRET_FIELD_FORBIDDEN': '版本包不能包含密钥类字段。',
    'SECRET_VALUE_FORBIDDEN': '版本包不能包含授权凭据。',
    'CONTROL_CHARACTER_FORBIDDEN': '版本包不能包含控制字符。',
    'TENANT_SCOPE_DENIED': '目录版本不能跨租户导入。',
    'CATALOG_SEED_UNAVAILABLE': '目录种子数据不可用。',
    'CATALOG_SEED_INVALID': '目录种子数据不合法。',
    'IMPORT_CONFIRMATION_REQUIRED': '导入目录版本必须携带 confirm=true。',
    'ROLLBACK_CONFIRMATION_REQUIRED': '回滚目录版本必须携带 confirm=true。',
    'STALE_ACTIVE_VERSION': '当前目录版本已变化，请刷新后重试。',
    'CATALOG_VERSION_NOOP': '该版本与当前目录一致，无需导入或切换。',
    'CATALOG_VERSION_CONFLICT': '版本标签已被不同内容占用。',
    'CATALOG_VERSION_NOT_FOUND': '目标目录版本不存在。',
    'ROLLBACK_NOOP': '目录已处于该版本。',
}


class CatalogVersionError(ValueError):
    """带状态码的中文目录版本错误。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _engine():
    from netops.engine.services import catalog_version_service

    return catalog_version_service


def _call(function, *args, **kwargs):
    engine = _engine()
    try:
        return function(engine, *args, **kwargs)
    except engine.CatalogVersionError as exc:
        code = str(getattr(exc, 'code', '') or '')
        message = ERROR_MESSAGES.get(code, '目录版本操作失败。')
        status_code = getattr(exc, 'status_code', 400)
        try:
            status_code = int(status_code)
        except (TypeError, ValueError):
            status_code = 400
        raise CatalogVersionError(message, status_code=status_code, code=code) from exc


def _version_meta(row):
    row = row if isinstance(row, dict) else {}
    return {field: row.get(field) for field in VERSION_FIELDS}


def _audit_events(events):
    items = []
    for event in list(events or [])[-5:]:
        event = event if isinstance(event, dict) else {}
        items.append({field: event.get(field) for field in AUDIT_FIELDS})
    return items


def _diff_item(item):
    item = item if isinstance(item, dict) else {}
    entity = str(item.get('entity') or '')
    row = item.get('after') or item.get('before') or {}
    row = row if isinstance(row, dict) else {}
    if entity == 'model':
        label = row.get('product_model_id')
    else:
        label = row.get('alias') or row.get('normalized_alias')
    return {
        'entity': entity,
        'action': item.get('action'),
        'label': str(label or ''),
    }


def _diff(payload):
    payload = payload if isinstance(payload, dict) else {}
    items = [_diff_item(item) for item in payload.get('items') or []]
    return {
        'counts': payload.get('counts') or {},
        'total_changes': int(payload.get('total_changes') or 0),
        'truncated': bool(payload.get('truncated')),
        'items': items,
    }


def list_versions(user):
    payload = _call(lambda engine: engine.list_catalog_versions(user))
    payload = payload if isinstance(payload, dict) else {}
    return {
        'persistence_status': payload.get('persistence_status'),
        'persistence_notice': PERSISTENCE_NOTICE,
        'active_version_id': payload.get('active_version_id'),
        'rollback_supported': bool(payload.get('rollback_supported')),
        'versions': [_version_meta(row) for row in payload.get('versions') or []],
        'audit_events': _audit_events(payload.get('audit_events')),
    }


def _bundle(data):
    data = data if isinstance(data, dict) else {}
    models = data.get('models')
    if models is not None and not isinstance(models, list):
        raise ValueError('models 必须是数组。')
    aliases = data.get('aliases')
    if aliases is not None and not isinstance(aliases, list):
        raise ValueError('aliases 必须是数组。')
    return {
        'version': _text(data.get('version'), 'version', 64, required=True),
        'models': models or [],
        'aliases': aliases or [],
    }


def preview_version(data, user):
    bundle = _bundle(data)
    payload = _call(lambda engine: engine.preview_catalog_version(user, bundle))
    payload = payload if isinstance(payload, dict) else {}
    validation = payload.get('validation') or {}
    errors = []
    for error in validation.get('errors') or []:
        error = error if isinstance(error, dict) else {}
        code = str(error.get('code') or '')
        errors.append({
            'code': code,
            'message': ERROR_MESSAGES.get(code, '版本包校验未通过。'),
        })
    return {
        'persistence_status': payload.get('persistence_status'),
        'persistence_notice': PERSISTENCE_NOTICE,
        'dry_run': True,
        'valid': bool(payload.get('valid')),
        'can_import': bool(payload.get('can_import')),
        'validation': {'errors': errors},
        'baseline': _version_meta(payload.get('baseline')),
        'candidate': _version_meta(payload.get('candidate')),
        'diff': _diff(payload.get('diff')),
        'rollback_target_version_id': payload.get('rollback_target_version_id'),
    }


def _confirmed(data, action):
    value = data.get('confirm') if isinstance(data, dict) else None
    if value not in (True, 'true', 'True', 1, '1'):
        raise ValueError(f'{action}目录版本必须携带 confirm=true。')


def _writer(audit_writer):
    return audit_writer if callable(audit_writer) else None


def import_version(data, user, *, audit_writer=None):
    data = data if isinstance(data, dict) else {}
    _confirmed(data, '导入')
    bundle = _bundle(data)
    expected = _text(data.get('expected_active_version_id'), 'expected_active_version_id', 128)
    payload = _call(
        lambda engine: engine.import_catalog_version(
            user,
            bundle,
            expected_active_version_id=expected,
            confirm=True,
            audit_writer=_writer(audit_writer),
        )
    )
    payload = payload if isinstance(payload, dict) else {}
    return {
        'persistence_status': payload.get('persistence_status'),
        'imported': bool(payload.get('imported')),
        'active_version_id': payload.get('active_version_id'),
        'rollback_target_version_id': payload.get('rollback_target_version_id'),
        'diff': _diff(payload.get('diff')),
        'audit_event_id': payload.get('audit_event_id'),
    }


def rollback_version(version_id, data, user, *, audit_writer=None):
    data = data if isinstance(data, dict) else {}
    _confirmed(data, '回滚')
    target = _text(version_id, 'version_id', 128, required=True)
    expected = _text(data.get('expected_active_version_id'), 'expected_active_version_id', 128)
    payload = _call(
        lambda engine: engine.rollback_catalog_version(
            user,
            target,
            expected_active_version_id=expected,
            confirm=True,
            audit_writer=_writer(audit_writer),
        )
    )
    payload = payload if isinstance(payload, dict) else {}
    return {
        'persistence_status': payload.get('persistence_status'),
        'rolled_back': bool(payload.get('rolled_back')),
        'active_version_id': payload.get('active_version_id'),
        'previous_active_version_id': payload.get('previous_active_version_id'),
        'diff': _diff(payload.get('diff')),
        'audit_event_id': payload.get('audit_event_id'),
    }
