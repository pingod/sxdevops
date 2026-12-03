"""知识文档版本历史与生命周期（治理）。

引擎 ``document_version_service`` 与 ``document_lifecycle_service`` 把文档修订记录
在 ``ai_document_revision``（``record_type`` 为 ``document_revision`` 与
``lifecycle_event``），提供版本列表、两版对比、生命周期状态机、发布、取代与回滚。
本适配层只做：

- 原样调用引擎函数，不重新实现状态机或权限判定；
- 把引擎结构化错误（带 ``code``/``status_code``）翻译成中文 DRF 异常；
- 版本发布/取代/回滚要求 ``confirm=true``，避免误操作；
- 只透传引擎返回的文档、版本、事件与对比字段。
"""
from __future__ import annotations

MAX_ID = 256
MAX_REASON = 2000
MAX_REQUEST_ID = 256

LIFECYCLE_STATUS_LABELS = {
    'draft': '草稿',
    'published': '已发布',
    'quarantined': '已隔离',
    'superseded': '已被取代',
    'disabled': '已停用',
    'active': '生效',
    'archived': '已归档',
    'deleted': '已删除',
    'purged': '已清除',
    'failed': '失败',
}

ERROR_MESSAGES = {
    'DOCUMENT_LIFECYCLE_PERMISSION_DENIED': '没有执行该知识文档操作的权限。',
    'DOCUMENT_PERMISSION_DENIED': '没有读取该知识文档版本的权限。',
    'DOCUMENT_NOT_FOUND': '知识文档不存在。',
    'DOCUMENT_VERSION_NOT_FOUND': '文档版本不存在。',
    'DOCUMENT_LIFECYCLE_STATUS_INVALID': '目标生命周期状态不在允许范围内。',
    'DOCUMENT_LIFECYCLE_TRANSITION_INVALID': '不允许的生命周期状态流转。',
    'DOCUMENT_LIFECYCLE_STALE': '文档已被其他请求修改，请刷新后重试。',
    'DOCUMENT_LIFECYCLE_NOOP': '当前状态无需执行该流转。',
    'DOCUMENT_REPLACEMENT_REQUIRED': '取代版本必须指定替代版本。',
    'DOCUMENT_REPLACEMENT_INVALID': '替代版本无效或尚未发布。',
    'DOCUMENT_ROLLBACK_TARGET_INVALID': '回滚目标版本不可发布。',
    'DOCUMENT_COMPARE_INPUT_INVALID': '版本对比需要两个有效的版本 ID。',
    'DOCUMENT_COMPARE_SAME_VERSION': '请选择两个不同的版本进行对比。',
    'DOCUMENT_ID_REQUIRED': 'document_id 不能为空。',
}


class DocumentGovernanceFailure(ValueError):
    """已翻译的中文错误，保留 HTTP 状态语义供视图统一映射。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _lifecycle_service():
    from netops.engine.services import document_lifecycle_service

    return document_lifecycle_service


def _version_service():
    from netops.engine.services import document_version_service

    return document_version_service


def _clean_id(value, field='document_id'):
    text = str(value or '').strip()
    if not text:
        raise DocumentGovernanceFailure(f'{field} 不能为空。', status_code=400, code=f'{field.upper()}_REQUIRED')
    if len(text) > MAX_ID:
        raise DocumentGovernanceFailure(f'{field} 长度不能超过 {MAX_ID} 个字符。')
    return text


def _clean_text(value, limit, field):
    text = str(value or '').strip()
    if len(text) > limit:
        raise DocumentGovernanceFailure(f'{field} 最多 {limit} 个字符。')
    return text


def _translate(exc):
    """把引擎结构化错误转换成中文失败；非结构化异常原样抛出。"""
    status_code = getattr(exc, 'status_code', None)
    code = str(getattr(exc, 'code', '') or '')
    if not code or not status_code:
        return exc
    message = ERROR_MESSAGES.get(code) or '知识文档治理操作失败，请稍后重试。'
    return DocumentGovernanceFailure(message, status_code=int(status_code), code=code)


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 只翻译带错误码的引擎异常
        translated = _translate(exc)
        if translated is exc:
            raise
        raise translated from exc


def _with_labels(payload):
    if not isinstance(payload, dict):
        return payload
    result = dict(payload)
    document = result.get('document')
    document_status = ''
    if isinstance(document, dict):
        document_status = str(document.get('lifecycle_status') or '')
        result['document'] = {
            **document,
            'lifecycle_status_label': LIFECYCLE_STATUS_LABELS.get(document_status, document_status),
        }
    lifecycle_status = result.get('lifecycle_status') or document_status
    if lifecycle_status:
        result['lifecycle_status_label'] = LIFECYCLE_STATUS_LABELS.get(
            str(lifecycle_status), str(lifecycle_status),
        )
    return result


def get_lifecycle(document_id, user):
    document_id = _clean_id(document_id)
    return _with_labels(_call(_lifecycle_service().get_document_lifecycle, document_id, user))


def transition(document_id, data, user):
    document_id = _clean_id(document_id)
    data = data if isinstance(data, dict) else {}
    target_status = _clean_text(data.get('target_status'), 32, 'target_status').lower()
    if not target_status:
        raise DocumentGovernanceFailure('target_status 不能为空。')
    options = {}
    for key in (
        'document_version_id', 'replacement_version_id',
        'expected_status', 'expected_updated_at',
    ):
        value = str(data.get(key) or '').strip()
        if value:
            options[key] = _clean_text(value, MAX_ID, key)
    request_id = str(data.get('request_id') or '').strip()
    if request_id:
        options['request_id'] = _clean_text(request_id, MAX_REQUEST_ID, 'request_id')
    options['reason'] = _clean_text(data.get('reason'), MAX_REASON, 'reason')
    payload = _call(
        _lifecycle_service().transition_document_lifecycle,
        document_id, target_status, user, **options,
    )
    return _with_labels(payload)


def list_versions(document_id, user):
    document_id = _clean_id(document_id)
    rows = _call(_version_service().list_document_versions, document_id, user)
    items = []
    for row in rows or []:
        if isinstance(row, dict):
            items.append(_with_labels(row))
    return {'document_id': document_id, 'items': items, 'total': len(items)}


def compare(document_id, params, user):
    document_id = _clean_id(document_id)
    params = params if isinstance(params, dict) else {}
    left = _clean_text(params.get('left_version_id'), MAX_ID, 'left_version_id')
    right = _clean_text(params.get('right_version_id'), MAX_ID, 'right_version_id')
    if not left or not right:
        raise DocumentGovernanceFailure('版本对比需要 left_version_id 与 right_version_id。')
    if left == right:
        raise DocumentGovernanceFailure('请选择两个不同的版本进行对比。')
    return _call(_version_service().compare_document_versions, document_id, left, right, user)


def _require_confirm(data):
    data = data if isinstance(data, dict) else {}
    if data.get('confirm') is not True:
        raise DocumentGovernanceFailure('请明确确认该版本操作（confirm=true）。')
    return data


def _action_options(data):
    options = {}
    request_id = str(data.get('request_id') or '').strip()
    if request_id:
        options['request_id'] = _clean_text(request_id, MAX_REQUEST_ID, 'request_id')
    options['reason'] = _clean_text(data.get('reason'), MAX_REASON, 'reason')
    return options


def publish(document_id, version_id, data, user):
    document_id = _clean_id(document_id)
    version_id = _clean_id(version_id, 'version_id')
    data = _require_confirm(data)
    payload = _call(
        _lifecycle_service().transition_document_lifecycle,
        document_id, 'published', user,
        document_version_id=version_id,
        **_action_options(data),
    )
    return _with_labels(payload)


def supersede(document_id, version_id, data, user):
    document_id = _clean_id(document_id)
    version_id = _clean_id(version_id, 'version_id')
    data = _require_confirm(data)
    replacement = _clean_text(data.get('replacement_version_id'), MAX_ID, 'replacement_version_id')
    if not replacement:
        raise DocumentGovernanceFailure('取代版本必须指定替代版本。')
    payload = _call(
        _lifecycle_service().transition_document_lifecycle,
        document_id, 'superseded', user,
        document_version_id=version_id,
        replacement_version_id=replacement,
        **_action_options(data),
    )
    return _with_labels(payload)


def rollback(document_id, version_id, data, user):
    document_id = _clean_id(document_id)
    version_id = _clean_id(version_id, 'version_id')
    data = _require_confirm(data)
    payload = _call(
        _lifecycle_service().rollback_document_version,
        document_id, version_id, user,
        **_action_options(data),
    )
    return _with_labels(payload)
