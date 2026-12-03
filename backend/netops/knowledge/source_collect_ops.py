"""知识来源手动抓取与版本登记。

引擎的 ``knowledge_v1_source_service`` 已提供两条写入口：``collect_source``
按来源登记的策略做一次受控出向抓取（HTTPS、主机白名单、robots、体积与
重定向限制），成功时在同一请求内登记版本；``record_source_version`` 接收
调用方提供的哈希与解析器固定信息登记版本（同哈希幂等重放）。此前仓库只
暴露了只读的版本/观测/健康接口，抓取与登记只能依赖引擎后台任务。

本适配层只做：

- 参数收敛（抓取方法只允许 GET/HEAD；版本登记字段与长度、哈希格式、
  HTTP 状态区间、版本状态枚举、元数据敏感键与体积）；
- 把引擎结构化错误（带 ``code``/``status_code``）翻译成中文说明；
- 抓取结果与版本行做白名单投影，剔除租户标识、解析后的地址、原始正文、
  引擎内部清单与异常栈。
"""
from __future__ import annotations

import json
import re

from .services import _int_value, _text
from .sources import VERSION_FIELDS as SOURCE_VERSION_FIELDS

MAX_SOURCE_ID = 128
MAX_METHOD = 16
MAX_FETCH_URL = 4096
MAX_ETAG = 512
MAX_LAST_MODIFIED = 256
MAX_CONTENT_TYPE = 256
MAX_VERIFICATION_METHOD = 128
MAX_ERROR_CODE = 128
MAX_PARSER_NAME = 128
MAX_PARSER_VERSION = 64
MAX_FETCHED_AT = 128
MAX_RAW_REF = 2048
MAX_RAW_STORAGE = 128
MAX_CONTENT_CHARS = 20_000_000
MAX_BYTE_SIZE = 100_000_000
MAX_METADATA_BYTES = 256 * 1024

FETCH_METHODS = {'GET', 'HEAD'}
VERSION_STATUSES = ('draft', 'fetched', 'verified', 'failed', 'quarantined')
VERSION_STATUS_LABELS = {
    'draft': '草稿',
    'fetched': '已抓取',
    'verified': '已校验',
    'failed': '失败',
    'quarantined': '已隔离',
}
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
SENSITIVE_KEY_PARTS = (
    'password', 'passwd', 'secret', 'token', 'api_key', 'apikey',
    'credential', 'authorization', 'cookie', 'private_key',
)

VERSION_REGISTER_FIELDS = {
    'content', 'content_hash', 'byte_size', 'fetched_at', 'parser_name',
    'parser_version', 'source_etag', 'source_last_modified', 'fetch_url',
    'response_content_type', 'http_status', 'raw_content_ref',
    'raw_content_storage', 'verification_method', 'error_code', 'metadata',
    'status',
}

# 抓取结果投影：保留抓取事实与检测结论，去掉解析地址、请求头与原始正文。
FETCH_FIELDS = (
    'final_url', 'status_code', 'content_type', 'bytes_read', 'elapsed_ms',
    'source_etag', 'source_last_modified', 'not_modified',
)
ROBOTS_FIELDS = (
    'policy', 'outcome', 'allowed', 'error_code', 'status_code',
    'review_required',
)
REFRESH_FIELDS = (
    'outcome', 'collection_outcome', 'content_hash', 'source_version_id',
    'observation_id', 'detection_type', 'replacement_url',
)
CHANGE_APPLICATION_FIELDS = (
    'applied', 'detection_type', 'action_id', 'action_status', 'error_code',
    'documents_quarantined',
)
COLLECT_VERSION_FIELDS = SOURCE_VERSION_FIELDS + (
    'deduplicated', 'refresh_observation_id', 'detection_type',
)

ERROR_MESSAGES = {
    # 来源与权限
    'SOURCE_NOT_FOUND': '知识来源不存在或已被删除。',
    'SOURCE_NOT_ACTIVE': '只有已启用的知识来源可以抓取或登记版本。',
    'SOURCE_NOT_VALIDATED': '知识来源尚未通过校验，不能抓取或登记版本。',
    'SOURCE_PERMISSION_DENIED': '没有操作该知识来源的权限。',
    'TENANT_SCOPE_DENIED': '知识来源不属于当前账号的租户范围。',
    'SECRET_FIELD_FORBIDDEN': '元数据不能包含密钥类字段。',
    'SECRET_VALUE_FORBIDDEN': '元数据不能包含授权信息。',
    # 版本登记
    'INVALID_CONTENT_HASH': 'content_hash 必须是 64 位小写 SHA-256 摘要。',
    'CONTENT_HASH_MISMATCH': 'content_hash 与提交的正文不一致。',
    'INVALID_BYTE_SIZE': 'byte_size 必须是 0–100000000 之间的整数。',
    'CONTENT_SIZE_MISMATCH': 'byte_size 与提交正文的字节数不一致。',
    'PARSER_PIN_REQUIRED': '必须同时提供 parser_name 与 parser_version。',
    'MANIFEST_FIELD_INVALID': '版本清单字段不合法。',
    'MANIFEST_CAPTURE_TIME_INVALID': 'fetched_at 必须是合法的 ISO 时间。',
    'MANIFEST_SOURCE_URL_INVALID': 'fetch_url 必须是合法的 HTTPS 地址。',
    'MANIFEST_HASH_INVALID': 'content_hash 必须是 64 位小写 SHA-256 摘要。',
    'MANIFEST_BYTE_SIZE_INVALID': 'byte_size 必须是非负整数。',
    'MANIFEST_HTTP_STATUS_INVALID': 'http_status 必须在 100–599 之间。',
    'MANIFEST_RAW_REFERENCE_FORBIDDEN': 'raw_content_ref 不能是文件系统路径。',
    'MANIFEST_STATUS_INVALID': '版本状态只能是草稿、已抓取、已校验、失败或已隔离。',
    # 出向抓取
    'OUTBOUND_URL_INVALID': '来源 URL 不合法。',
    'OUTBOUND_PROTOCOL_FORBIDDEN': '来源抓取只允许 HTTPS。',
    'OUTBOUND_QUERY_CREDENTIAL_FORBIDDEN': '来源 URL 不能携带凭据。',
    'OUTBOUND_METHOD_FORBIDDEN': '抓取方法只能是 GET 或 HEAD。',
    'OUTBOUND_HOST_FORBIDDEN': '来源主机不在登记的白名单内。',
    'OUTBOUND_POLICY_INVALID': '来源采集策略不合法或超出安全边界。',
    'OUTBOUND_POLICY_MISSING': '来源缺少采集策略，无法抓取。',
    'OUTBOUND_SOURCE_NOT_ACTIVE': '只有已启用且允许抓取的来源可以抓取。',
    'OUTBOUND_SOURCE_NOT_VALIDATED': '来源尚未通过校验，不能抓取。',
    'OUTBOUND_REDIRECT_FORBIDDEN': '来源返回的跳转不被允许。',
    'OUTBOUND_REDIRECT_HOST_FORBIDDEN': '跳转目标不在登记的主机白名单内。',
    'OUTBOUND_REDIRECT_PROTOCOL_FORBIDDEN': '跳转目标必须保持 HTTPS 443 端口。',
    'OUTBOUND_REDIRECT_PATH_FORBIDDEN': '跳转目标超出登记的路径范围。',
    'OUTBOUND_REDIRECT_LIMIT': '来源跳转次数超过限制。',
    'OUTBOUND_REDIRECT_MISSING_LOCATION': '来源跳转缺少目标地址。',
    'OUTBOUND_HTTP_4XX': '来源返回了客户端错误，请检查 URL 是否仍然有效。',
    'OUTBOUND_HTTP_5XX': '来源返回了服务端错误，请稍后重试。',
    'OUTBOUND_HTTP_SOURCE_NOT_FOUND': '来源返回 404，页面可能已被移除。',
    'OUTBOUND_CONTENT_TYPE_FORBIDDEN': '来源响应的内容类型不在允许范围内。',
    'OUTBOUND_CONTENT_LENGTH_INVALID': '来源响应声明的长度不合法。',
    'OUTBOUND_RESPONSE_TOO_LARGE': '来源响应超过允许的体积上限。',
    'OUTBOUND_TIMEOUT': '来源抓取超时，请稍后重试。',
    'OUTBOUND_TRANSPORT_FAILED': '来源抓取连接失败。',
    'OUTBOUND_EMPTY_RESPONSE': '来源没有返回任何响应。',
    'OUTBOUND_DNS_RESOLUTION_FAILED': '来源域名解析失败。',
    'OUTBOUND_DNS_EMPTY': '来源域名没有解析到可用地址。',
    'OUTBOUND_DNS_PRIVATE_ADDRESS': '来源域名解析到非公网地址，已拒绝抓取。',
    'OUTBOUND_DNS_FORBIDDEN': '来源域名解析结果被安全策略拒绝。',
    'OUTBOUND_BACKOFF_INVALID': '重试退避参数不合法。',
    # robots
    'ROBOTS_DISALLOWED': '来源站点的 robots 策略禁止抓取该页面。',
    'ROBOTS_POLICY_INVALID': '来源的 robots 策略配置不合法。',
    'ROBOTS_HOST_INVALID': '来源主机不合法，无法检查 robots 策略。',
    'ROBOTS_UNAVAILABLE': '无法获取来源站点的 robots 文件，已拒绝抓取。',
    'ROBOTS_PARSE_INVALID': '来源站点的 robots 文件无法解析，已拒绝抓取。',
    'ROBOTS_POLICY_DENIED': '来源站点的 robots 策略禁止抓取该页面。',
}
DEFAULT_ERROR = '知识来源抓取或版本登记失败。'


class SourceCollectFailure(ValueError):
    """已翻译的中文错误，保留 HTTP 状态语义供视图统一映射。"""

    def __init__(self, message, *, status_code=400, code=''):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def _engine():
    from netops.engine.services import knowledge_v1_source_service

    return knowledge_v1_source_service


def _status_code(exc, default=400):
    try:
        return int(getattr(exc, 'status_code', default) or default)
    except (TypeError, ValueError):
        return default


def _translate(exc):
    code = str(getattr(exc, 'code', '') or '')
    message = ERROR_MESSAGES.get(code, DEFAULT_ERROR)
    raise SourceCollectFailure(
        message, status_code=_status_code(exc), code=code
    ) from exc


def _source_id(value):
    return _required_text(value, '来源标识', MAX_SOURCE_ID)


def _required_text(value, field, limit):
    text = _text(value, field, limit)
    if not text:
        raise SourceCollectFailure(f'{field} 不能为空。')
    return text


def _project_version(row):
    row = row if isinstance(row, dict) else {}
    item = {field: row.get(field) for field in COLLECT_VERSION_FIELDS}
    item['deduplicated'] = bool(row.get('deduplicated'))
    idempotency = row.get('idempotency') if isinstance(row.get('idempotency'), dict) else {}
    item['idempotency_decision'] = str(idempotency.get('decision') or '')
    item['status_label'] = VERSION_STATUS_LABELS.get(
        str(item.get('status') or ''), item.get('status')
    )
    return item


def _project_change_application(value):
    if not isinstance(value, dict):
        return None
    item = {field: value.get(field) for field in CHANGE_APPLICATION_FIELDS}
    item['applied'] = bool(value.get('applied'))
    item['documents_quarantined'] = int(value.get('documents_quarantined') or 0)
    return item


def _project_collect(payload):
    payload = payload if isinstance(payload, dict) else {}
    fetch = payload.get('fetch') if isinstance(payload.get('fetch'), dict) else {}
    policy = payload.get('policy') if isinstance(payload.get('policy'), dict) else {}
    robots = policy.get('robots') if isinstance(policy.get('robots'), dict) else {}
    refresh = payload.get('refresh') if isinstance(payload.get('refresh'), dict) else {}
    version = payload.get('version')
    return {
        'source_id': payload.get('source_id') or '',
        'fetch': {field: fetch.get(field) for field in FETCH_FIELDS},
        'robots': {field: robots.get(field) for field in ROBOTS_FIELDS},
        'refresh': {
            **{field: refresh.get(field) for field in REFRESH_FIELDS},
            'change_application': _project_change_application(
                refresh.get('change_application')
            ),
        },
        'version': _project_version(version) if isinstance(version, dict) else None,
    }


def collect_source(source_id, data, user):
    """按来源登记的策略执行一次 GET/HEAD 抓取，成功时登记版本。"""
    source_id = _source_id(source_id)
    data = data if isinstance(data, dict) else {}
    method = (_text(data.get('method'), 'method', MAX_METHOD) or 'GET').upper()
    if method not in FETCH_METHODS:
        raise SourceCollectFailure(ERROR_MESSAGES['OUTBOUND_METHOD_FORBIDDEN'])
    try:
        payload = _engine().collect_source(
            source_id,
            {'method': method},
            user if isinstance(user, dict) else {},
            operational_policy=True,
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, SourceCollectFailure):
            raise
        _translate(exc)
    return _project_collect(payload)


def _reject_sensitive(value, path=''):
    """元数据不能携带密钥类字段或授权文本（与引擎来源元数据规则一致）。"""
    if isinstance(value, dict):
        for key, item in value.items():
            key_text = str(key).lower()
            if any(part in key_text for part in SENSITIVE_KEY_PARTS):
                raise SourceCollectFailure(
                    f'元数据不能包含密钥类字段：{path + "." if path else ""}{key}。'
                )
            _reject_sensitive(item, f'{path}.{key}' if path else str(key))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_sensitive(item, f'{path}[{index}]')
    elif isinstance(value, str):
        lowered = value.lower()
        if 'bearer ' in lowered or 'basic ' in lowered:
            raise SourceCollectFailure('元数据不能包含授权信息。')


def _metadata(value):
    if value is None:
        return None
    if not isinstance(value, dict):
        raise SourceCollectFailure('metadata 必须是对象。')
    _reject_sensitive(value)
    try:
        size = len(json.dumps(value, ensure_ascii=False).encode('utf-8'))
    except (TypeError, ValueError):
        raise SourceCollectFailure('metadata 必须是可序列化的对象。') from None
    if size > MAX_METADATA_BYTES:
        raise SourceCollectFailure('metadata 不能超过 256 KiB。')
    return value


def _version_status(value):
    status = (_text(value, 'status', 32) or 'fetched').lower()
    if status not in VERSION_STATUSES:
        raise SourceCollectFailure(ERROR_MESSAGES['MANIFEST_STATUS_INVALID'])
    return status


def _content_hash(value):
    digest = (_text(value, 'content_hash', 64) or '').lower()
    if digest and not SHA256_RE.fullmatch(digest):
        raise SourceCollectFailure(ERROR_MESSAGES['INVALID_CONTENT_HASH'])
    return digest


def _content(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise SourceCollectFailure('content 必须是字符串。')
    if len(value) > MAX_CONTENT_CHARS:
        raise SourceCollectFailure('content 不能超过 20000000 个字符。')
    return value


def _register_payload(data):
    data = data if isinstance(data, dict) else {}
    unknown = sorted(set(data) - VERSION_REGISTER_FIELDS)
    if unknown:
        raise SourceCollectFailure('不支持的字段：' + '、'.join(unknown) + '。')
    content = _content(data.get('content'))
    content_hash = _content_hash(data.get('content_hash'))
    if not content_hash and content is None:
        raise SourceCollectFailure('必须提供 content_hash 或 content。')
    parser_name = _required_text(data.get('parser_name'), 'parser_name', MAX_PARSER_NAME)
    parser_version = _required_text(
        data.get('parser_version'), 'parser_version', MAX_PARSER_VERSION
    )
    payload = {
        'content_hash': content_hash,
        'parser_name': parser_name,
        'parser_version': parser_version,
        'byte_size': _int_value(
            data.get('byte_size'), 'byte_size', 0, 0, MAX_BYTE_SIZE
        ) if data.get('byte_size') not in (None, '') else None,
        'fetched_at': _text(data.get('fetched_at'), 'fetched_at', MAX_FETCHED_AT),
        'source_etag': _text(data.get('source_etag'), 'source_etag', MAX_ETAG),
        'source_last_modified': _text(
            data.get('source_last_modified'), 'source_last_modified', MAX_LAST_MODIFIED
        ),
        'fetch_url': _text(data.get('fetch_url'), 'fetch_url', MAX_FETCH_URL),
        'response_content_type': _text(
            data.get('response_content_type'), 'response_content_type', MAX_CONTENT_TYPE
        ),
        'raw_content_ref': _text(data.get('raw_content_ref'), 'raw_content_ref', MAX_RAW_REF),
        'raw_content_storage': _text(
            data.get('raw_content_storage'), 'raw_content_storage', MAX_RAW_STORAGE
        ),
        'verification_method': _text(
            data.get('verification_method'), 'verification_method', MAX_VERIFICATION_METHOD
        ),
        'error_code': _text(data.get('error_code'), 'error_code', MAX_ERROR_CODE),
        'status': _version_status(data.get('status')),
        'metadata': _metadata(data.get('metadata')),
    }
    if data.get('http_status') not in (None, ''):
        payload['http_status'] = _int_value(
            data.get('http_status'), 'http_status', 200, 100, 599
        )
    if content is not None:
        payload['content'] = content
    return {
        key: value for key, value in payload.items()
        if value is not None and value != ''
    }


def register_version(source_id, data, user):
    """登记一个来源版本：内容哈希或正文 + 解析器固定信息。"""
    source_id = _source_id(source_id)
    payload = _register_payload(data)
    try:
        row = _engine().record_source_version(
            source_id, payload, user if isinstance(user, dict) else {}
        )
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, SourceCollectFailure):
            raise
        _translate(exc)
    return _project_version(row)


__all__ = [
    'COLLECT_VERSION_FIELDS',
    'ERROR_MESSAGES',
    'SourceCollectFailure',
    'VERSION_STATUSES',
    'VERSION_STATUS_LABELS',
    'collect_source',
    'register_version',
]
