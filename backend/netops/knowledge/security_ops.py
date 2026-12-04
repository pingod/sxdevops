"""AI 安全网关审计（适配层）。

暴露引擎 ``ai.security`` 的部署状态、出站安全事件与安全事件工单：
- 事件与工单都按当前账号租户收敛，只做白名单投影，不返回租户标识；
- 只读查询使用引擎 ``list_*`` / ``count_*``，分页上限 200；
- 安全事件工单只允许置为 ``resolved``，事实证据由引擎在写入时裁剪，
  本层不接收、不返回原始提示词、终端输出或附件内容。
"""
from __future__ import annotations

from pathlib import Path

MAX_ID = 128
MAX_SEARCH = 256
DEFAULT_TENANT = 'tenant-default'
DECISIONS = ('ALLOW', 'MINIMIZE', 'TOKENIZE', 'BLOCK')
CLASSIFICATIONS = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'SECRET')
INCIDENT_STATUSES = ('open', 'investigating', 'resolved')
INCIDENT_SEVERITIES = ('low', 'medium', 'high', 'critical')
INCIDENT_TYPES = (
    'policy_violation', 'secret_egress', 'adapter_bypass', 'cross_tenant',
    'provider_compromise', 'attachment', 'prompt_injection', 'diagnostic',
)
MAX_INCIDENT_CATEGORY = 64
MAX_INCIDENT_TASK = 128
MAX_INCIDENT_REQUEST = 256
MAX_INCIDENT_EVIDENCE_KEYS = 64
MAX_INCIDENT_EVIDENCE_ITEMS = 20
MAX_POLICY_TEXT = 64
MAX_POLICY_ITEMS = 50
MAX_POLICY_KEYS = 100
PASSTHROUGH_TEXT_FIELDS = ('expires_at', 'environment', 'mode')
MAX_DRY_RUN_MESSAGES = 1000
MAX_DRY_RUN_TOOLS = 100
MAX_DRY_RUN_SCOPE_KEYS = 64
MAX_MESSAGE_ROLE = 32
MAX_MESSAGE_CONTENT = 200000
MAX_DRY_RUN_PROVIDER = 64
MAX_DRY_RUN_CLASSIFICATION = 32
MAX_DRY_RUN_REGION = 64
MAX_DRY_RUN_SCOPE_TEXT = 128
MAX_DRY_RUN_CATEGORIES = 20
DRY_RUN_DEFAULT_PROVIDER = 'deepseek'
DRY_RUN_DEFAULT_TASK = 'dry-run'
EXPORT_LIMIT = 500
MAX_ATTACHMENT_BYTES = 2_000_000
MAX_ATTACHMENT_FORMAT = 32
MAX_ATTACHMENT_REASONS = 20
ADAPTER_AUDIT_VERSION = 'sec-adapter-audit.v1'
ADAPTER_AUDIT_MARKERS = (
    'httpx.AsyncClient', 'requests.request', 'requests.get(', 'requests.post(',
)
ADAPTER_AUDIT_MAX_PATHS = 100
# 网关边界与已知的受控直连：模型健康巡检需要直接探测提供商端点。
ADAPTER_AUDIT_BOUNDARIES = (
    'gateway/llm_gateway.py',
    'providers/embedding.py',
    'providers/openai_compatible.py',
    'security/security_service.py',
    'services/model_health.py',
)
_ADAPTER_AUDIT_ROOT = Path(__file__).resolve().parents[1] / 'engine' / 'ai'


def _text(value, field: str, limit: int) -> str:
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{field} 不能超过 {limit} 个字符。')
    return text


def _upper_enum(value, field: str, allowed) -> str:
    text = str(value or '').strip().upper()
    if text and text not in allowed:
        raise ValueError(f'{field} 仅支持 {"/".join(allowed)}。')
    return text


def _lower_enum(value, field: str, allowed) -> str:
    text = str(value or '').strip().lower()
    if text and text not in allowed:
        raise ValueError(f'{field} 仅支持 {"/".join(allowed)}。')
    return text


def _positive_int(value, field: str, default: int, maximum: int) -> int:
    if value in (None, ''):
        return default
    if isinstance(value, bool):
        raise ValueError(f'{field} 必须是整数。')
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f'{field} 必须是整数。') from None
    if number < 1:
        raise ValueError(f'{field} 必须大于 0。')
    return min(number, maximum)


def _paging(params) -> tuple[int, int]:
    query = params if hasattr(params, 'get') else {}
    page = _positive_int(query.get('page'), 'page', 1, 100000)
    page_size = _positive_int(query.get('page_size'), 'page_size', 20, 200)
    return page, page_size


def _tenant_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('tenant_id') or DEFAULT_TENANT)


def _user_id(user) -> str:
    actor = user if isinstance(user, dict) else {}
    return str(actor.get('username') or actor.get('id') or 'operator')


def normalize_event_filters(params) -> dict:
    query = params if hasattr(params, 'get') else {}
    page, page_size = _paging(query)
    return {
        'page': page,
        'page_size': page_size,
        'search': _text(query.get('search') or query.get('q'), 'search', MAX_SEARCH),
        'decision': _upper_enum(query.get('decision'), 'decision', DECISIONS),
        'classification': _upper_enum(
            query.get('classification'), 'classification', CLASSIFICATIONS,
        ),
    }


def normalize_incident_filters(params) -> dict:
    query = params if hasattr(params, 'get') else {}
    page, page_size = _paging(query)
    return {
        'page': page,
        'page_size': page_size,
        'search': _text(query.get('search') or query.get('q'), 'search', MAX_SEARCH),
        'status': _lower_enum(query.get('status'), 'status', INCIDENT_STATUSES),
        'severity': _lower_enum(query.get('severity'), 'severity', INCIDENT_SEVERITIES),
    }


def _project_event(row) -> dict:
    item = row if isinstance(row, dict) else {}
    categories = item.get('finding_categories')
    if not isinstance(categories, (list, tuple)):
        categories = []
    return {
        'id': str(item.get('id') or ''),
        'request_id': str(item.get('request_id') or ''),
        'policy_version': str(item.get('policy_version') or ''),
        'classification': str(item.get('classification') or ''),
        'data_region': str(item.get('data_region') or ''),
        'decision': str(item.get('decision') or ''),
        'disposition': str(item.get('disposition') or ''),
        'provider_id': str(item.get('provider_id') or ''),
        'model_id': str(item.get('model_id') or ''),
        'finding_categories': [str(value) for value in categories[:20]],
        'payload_bytes': int(item.get('payload_bytes') or 0),
        'error_code': str(item.get('error_code') or ''),
        'created_at': str(item.get('created_at') or ''),
    }


def _project_incident(row) -> dict:
    item = row if isinstance(row, dict) else {}
    return {
        'id': str(item.get('id') or ''),
        'task_id': str(item.get('task_id') or ''),
        'request_id': str(item.get('request_id') or ''),
        'incident_type': str(item.get('incident_type') or ''),
        'severity': str(item.get('severity') or ''),
        'category': str(item.get('category') or ''),
        'status': str(item.get('status') or ''),
        'created_at': str(item.get('created_at') or ''),
        'resolved_at': str(item.get('resolved_at') or ''),
        'resolved_by': str(item.get('resolved_by') or ''),
    }


def deployment_status() -> dict:
    """读取部署侧 AI 开关；只返回布尔状态，不触达模型。"""
    from netops.engine.ai.security.gateway import deployment_status as engine_status

    status = engine_status()
    return {
        'ai_enabled': bool(status.get('ai_enabled')),
        'external_ai_enabled': bool(status.get('external_ai_enabled')),
        'kill_switch': bool(status.get('kill_switch')),
        'egress_allowed': bool(status.get('egress_allowed')),
        'network_write_enabled': bool(status.get('network_write_enabled')),
        'production_credentials_allowed': bool(
            status.get('production_credentials_allowed')
        ),
    }


def _policy_text(value) -> str:
    return str(value or '').strip()[:MAX_POLICY_TEXT]


def _policy_list(values) -> list:
    """把策略里的枚举集合投影成有界字符串列表。"""
    if isinstance(values, str) or not isinstance(values, (list, tuple, set, frozenset)):
        return []
    items = []
    for value in values:
        text = _policy_text(value)
        if text and text not in items:
            items.append(text)
        if len(items) >= MAX_POLICY_ITEMS:
            break
    return items


def _policy_switch_map(values) -> dict:
    """提供商/租户熔断开关：只保留有界布尔映射。"""
    if not isinstance(values, dict):
        return {}
    switches = {}
    for key, enabled in values.items():
        text = _policy_text(key)
        if not text or text in switches:
            continue
        switches[text] = bool(enabled)
        if len(switches) >= MAX_POLICY_KEYS:
            break
    return switches


def _policy_scope_rules(values) -> dict:
    """数据范围规则：键与允许值都做长度与条目上限裁剪。"""
    if not isinstance(values, dict):
        return {}
    rules = {}
    for key, allowed in values.items():
        name = _policy_text(key)
        if not name or name in rules:
            continue
        if isinstance(allowed, str):
            allowed = [allowed]
        rules[name] = _policy_list(allowed)
        if len(rules) >= MAX_POLICY_KEYS:
            break
    return rules


def _dev_passthrough(status) -> dict:
    item = status if isinstance(status, dict) else {}
    payload = {
        'supported': bool(item.get('supported')),
        'configured': bool(item.get('configured')),
        'enabled': bool(item.get('enabled')),
        'remaining_seconds': max(int(item.get('remaining_seconds') or 0), 0),
        'max_minutes': max(int(item.get('max_minutes') or 0), 0),
    }
    for field in PASSTHROUGH_TEXT_FIELDS:
        payload[field] = _policy_text(item.get(field))
    return payload


def policy() -> dict:
    """只读投影当前 AI 安全策略；不写库、不修改网关状态、不触达模型。"""
    from netops.engine.ai.security.dev_passthrough import dev_passthrough
    from netops.engine.ai.security.gateway import ai_security_gateway

    stored = ai_security_gateway.policy
    effective = ai_security_gateway.effective_policy()
    return {
        'policy_version': _policy_text(getattr(stored, 'policy_version', '')),
        'external_ai_enabled': bool(getattr(stored, 'external_ai_enabled', False)),
        'kill_switch': bool(getattr(stored, 'kill_switch', False)),
        'max_payload_bytes': max(int(getattr(stored, 'max_payload_bytes', 0) or 0), 0),
        'identifiers_must_be_tokenized': bool(
            getattr(stored, 'identifiers_must_be_tokenized', False)
        ),
        'allow_sensitive_minimization': bool(
            getattr(stored, 'allow_sensitive_minimization', False)
        ),
        'allowed_provider_types': _policy_list(
            getattr(stored, 'allowed_provider_types', ())
        ),
        'allowed_classifications': _policy_list(
            getattr(stored, 'allowed_classifications', ())
        ),
        'allowed_data_regions': _policy_list(
            getattr(stored, 'allowed_data_regions', ())
        ),
        'provider_kill_switches': _policy_switch_map(
            getattr(stored, 'provider_kill_switches', {})
        ),
        'tenant_kill_switches': _policy_switch_map(
            getattr(stored, 'tenant_kill_switches', {})
        ),
        'scope_rules': _policy_scope_rules(getattr(stored, 'scope_rules', {})),
        'dev_passthrough': _dev_passthrough(dev_passthrough.status()),
        'deployment': deployment_status(),
        'effective': {
            'external_ai_enabled': bool(
                getattr(effective, 'external_ai_enabled', False)
            ),
            'kill_switch': bool(getattr(effective, 'kill_switch', False)),
        },
    }


def _required_text(value, field: str, limit: int) -> str:
    text = _text(value, field, limit)
    if not text:
        raise ValueError(f'{field} 不能为空。')
    return text


def _optional_text(value, field: str, limit: int) -> str:
    if value in (None, ''):
        return ''
    return _text(value, field, limit)


def normalize_test_payload(data) -> dict:
    """校验试运行请求；租户不接受客户端传入，由调用方补齐。"""
    payload = data if isinstance(data, dict) else {}
    messages = payload.get('messages')
    if not isinstance(messages, list) or not messages:
        raise ValueError('messages 至少需要 1 条消息。')
    if len(messages) > MAX_DRY_RUN_MESSAGES:
        raise ValueError(f'messages 不能超过 {MAX_DRY_RUN_MESSAGES} 条。')
    projected = []
    for index, item in enumerate(messages, 1):
        if not isinstance(item, dict):
            raise ValueError(f'messages[{index}] 必须是对象。')
        projected.append({
            'role': _required_text(
                item.get('role'), f'messages[{index}].role', MAX_MESSAGE_ROLE,
            ),
            'content': _required_text(
                item.get('content'), f'messages[{index}].content',
                MAX_MESSAGE_CONTENT,
            ),
        })

    tools = payload.get('tools')
    if tools is not None:
        if not isinstance(tools, list):
            raise ValueError('tools 必须是数组。')
        if len(tools) > MAX_DRY_RUN_TOOLS:
            raise ValueError(f'tools 不能超过 {MAX_DRY_RUN_TOOLS} 项。')
        if any(not isinstance(item, dict) for item in tools):
            raise ValueError('tools 的每一项都必须是对象。')

    document_scope = payload.get('document_scope')
    if document_scope is not None:
        if not isinstance(document_scope, dict):
            raise ValueError('document_scope 必须是对象。')
        if len(document_scope) > MAX_DRY_RUN_SCOPE_KEYS:
            raise ValueError(
                f'document_scope 不能超过 {MAX_DRY_RUN_SCOPE_KEYS} 个键。'
            )

    return {
        'messages': projected,
        'task_id': _optional_text(
            payload.get('task_id'), 'task_id', MAX_ID,
        ) or DRY_RUN_DEFAULT_TASK,
        'tools': tools,
        'provider_type': _optional_text(
            payload.get('provider_type'), 'provider_type', MAX_DRY_RUN_PROVIDER,
        ) or DRY_RUN_DEFAULT_PROVIDER,
        'data_classification': _optional_text(
            payload.get('data_classification'), 'data_classification',
            MAX_DRY_RUN_CLASSIFICATION,
        ) or None,
        'data_region': _optional_text(
            payload.get('data_region'), 'data_region', MAX_DRY_RUN_REGION,
        ) or None,
        'workspace_id': _optional_text(
            payload.get('workspace_id'), 'workspace_id', MAX_DRY_RUN_SCOPE_TEXT,
        ) or None,
        'site_id': _optional_text(
            payload.get('site_id'), 'site_id', MAX_DRY_RUN_SCOPE_TEXT,
        ) or None,
        'document_scope': document_scope,
    }


def _blocked_payload(error) -> dict:
    findings = list(getattr(error, 'findings', None) or [])
    levels = []
    categories = set()
    for item in findings:
        try:
            levels.append(int(getattr(item, 'level')))
        except (TypeError, ValueError):
            pass
        category = str(getattr(item, 'category', '') or '').strip()
        if category:
            categories.add(category[:MAX_POLICY_TEXT])
    user_message = str(getattr(error, 'user_message', '') or '')
    return {
        'decision': 'BLOCK',
        'max_data_level': f'L{max(levels)}' if levels else 'unknown',
        'finding_categories': sorted(categories)[:MAX_DRY_RUN_CATEGORIES],
        'reason': user_message,
        'reason_code': str(getattr(error, 'reason_code', '') or ''),
        'user_message': user_message,
        'external_call_made': False,
    }


def _test_payload_response(result) -> dict:
    metadata = getattr(result, 'metadata', None) or {}
    action = getattr(result, 'action', '')
    categories = metadata.get('finding_categories')
    if not isinstance(categories, (list, tuple, set, frozenset)):
        categories = []
    unique = []
    for value in categories:
        text = str(value or '').strip()[:MAX_POLICY_TEXT]
        if text and text not in unique:
            unique.append(text)
    serialized = result.as_provider_json()
    return {
        'decision': str(getattr(action, 'value', action) or ''),
        'max_data_level': f'L{int(result.level)}',
        'finding_categories': unique[:MAX_DRY_RUN_CATEGORIES],
        'payload_bytes': len(serialized.encode('utf-8')),
        'external_call_made': False,
        'policy_version': str(metadata.get('policy_version') or ''),
        'classification': str(metadata.get('classification') or ''),
        'security_mode': str(metadata.get('security_mode') or ''),
    }


def test_payload(user, data) -> dict:
    """执行安全管线试运行：只做分类/最小化/令牌化/DLP，不调用外部模型。"""
    request = normalize_test_payload(data)
    from netops.engine.ai.security.gateway import SecurityBlocked, ai_security_gateway

    try:
        result = ai_security_gateway.protect(
            request['messages'],
            tenant_id=_tenant_id(user),
            task_id=request['task_id'],
            user_id=_user_id(user),
            tools=request['tools'],
            provider_type=request['provider_type'],
            data_classification=request['data_classification'],
            data_region=request['data_region'],
            workspace_id=request['workspace_id'],
            site_id=request['site_id'],
            document_scope=request['document_scope'],
        )
    except SecurityBlocked as error:
        return _blocked_payload(error)
    return _test_payload_response(result)


EXPORT_FIELDS = (
    'id', 'request_id', 'policy_version', 'classification', 'data_region',
    'decision', 'disposition', 'provider_id', 'model_id', 'finding_categories',
    'payload_bytes', 'error_code', 'created_at',
)
INCIDENT_EXPORT_FIELDS = (
    'id', 'incident_type', 'severity', 'category', 'status', 'task_id',
    'request_id', 'created_at', 'resolved_at',
)


def _csv_export(fields, rows, json_fields=()) -> str:
    import csv
    import io
    import json

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(fields))
    writer.writeheader()
    for row in rows or []:
        item = row if isinstance(row, dict) else {}
        record = {}
        for field in fields:
            value = item.get(field)
            if field in json_fields:
                record[field] = json.dumps(value or [], ensure_ascii=False)
            elif value is None:
                record[field] = ''
            else:
                record[field] = value
        writer.writerow(record)
    return output.getvalue()


def export_events(user, params=None) -> str:
    """按页面筛选导出当前租户最近 500 条安全事件的脱敏 CSV。"""
    filters = normalize_event_filters(params or {})
    from netops.engine.ai.security.security_service import list_security_events

    rows = list_security_events(
        tenant_id=_tenant_id(user),
        search=filters['search'],
        decision=filters['decision'],
        classification=filters['classification'],
        limit=EXPORT_LIMIT,
        offset=0,
    )
    content = _csv_export(EXPORT_FIELDS, rows, json_fields=('finding_categories',))
    if not content.strip():
        raise ValueError('没有可导出的 AI 安全事件。')
    return content


def export_incidents(user, params=None) -> str:
    """按页面筛选导出当前租户最近 500 条安全事件工单的脱敏 CSV。"""
    filters = normalize_incident_filters(params or {})
    from netops.engine.ai.security.security_service import list_security_incidents

    rows = list_security_incidents(
        tenant_id=_tenant_id(user),
        status=filters['status'] or None,
        severity=filters['severity'],
        search=filters['search'],
        limit=EXPORT_LIMIT,
        offset=0,
    )
    return _csv_export(INCIDENT_EXPORT_FIELDS, rows)


def _incident_type(value) -> str:
    text = str(value or 'policy_violation').strip().lower()
    if text not in INCIDENT_TYPES:
        raise ValueError(f'incident_type 仅支持 {"/".join(INCIDENT_TYPES)}。')
    return text


def create_incident(user, data) -> dict:
    """按当前租户手动登记安全事件工单；证据由引擎按白名单裁剪。"""
    payload = data if isinstance(data, dict) else {}
    incident_type = _incident_type(payload.get('incident_type'))
    severity = _lower_enum(
        payload.get('severity') or 'high', 'severity', INCIDENT_SEVERITIES,
    )
    category = _text(
        payload.get('category') or 'policy', 'category', MAX_INCIDENT_CATEGORY,
    ) or 'policy'
    task_id = _optional_text(payload.get('task_id'), 'task_id', MAX_INCIDENT_TASK)
    request_id = _optional_text(
        payload.get('request_id'), 'request_id', MAX_INCIDENT_REQUEST,
    )
    evidence = payload.get('evidence')
    if evidence is None:
        evidence = {}
    if not isinstance(evidence, dict):
        raise ValueError('evidence 必须是对象。')
    if len(evidence) > MAX_INCIDENT_EVIDENCE_KEYS:
        raise ValueError(
            f'evidence 不能超过 {MAX_INCIDENT_EVIDENCE_KEYS} 个键。'
        )

    from netops.engine.ai.security.security_service import create_security_incident

    created = create_security_incident(
        tenant_id=_tenant_id(user),
        incident_type=incident_type,
        severity=severity,
        category=category,
        task_id=task_id or None,
        request_id=request_id or None,
        evidence=evidence,
    )
    item = created if isinstance(created, dict) else {}
    keys = item.get('evidence_keys')
    if not isinstance(keys, (list, tuple, set, frozenset)):
        keys = []
    return {
        'id': str(item.get('id') or ''),
        'incident_type': str(item.get('incident_type') or incident_type),
        'severity': str(item.get('severity') or severity),
        'category': str(item.get('category') or category),
        'status': str(item.get('status') or 'open'),
        'evidence_keys': [
            str(value)[:MAX_POLICY_TEXT]
            for value in list(keys)[:MAX_INCIDENT_EVIDENCE_KEYS]
        ],
        'created_at': str(item.get('created_at') or ''),
    }


def scan_attachment(data) -> dict:
    """附件进入 AI 上下文前的只读安全预检；不调用模型或外部服务。"""
    payload = data if isinstance(data, dict) else {}
    text = payload.get('text', '')
    if not isinstance(text, str):
        raise ValueError('text 必须是字符串。')
    if len(text.encode('utf-8')) > MAX_ATTACHMENT_BYTES:
        return {
            'decision': 'BLOCK',
            'reason_code': 'ATTACHMENT_TOO_LARGE',
            'user_message': '附件超过安全大小限制。',
        }
    attachment_format = str(payload.get('format') or 'txt').strip().lower()
    if not attachment_format or len(attachment_format) > MAX_ATTACHMENT_FORMAT:
        raise ValueError(
            f'format 必须为 1–{MAX_ATTACHMENT_FORMAT} 个字符。'
        )

    from netops.engine.services.document_parser_adapters import (
        ParsedBlock,
        ParsedDocument,
    )
    from netops.engine.services.document_security_scan import scan_document_security

    document = ParsedDocument(
        format=attachment_format,
        text=text,
        blocks=(ParsedBlock(text=text),),
        metadata={},
        parser_name='netops-attachment-preview',
        parser_version='1',
    )
    try:
        result = scan_document_security(document)
    except Exception:  # noqa: BLE001 - 扫描失败一律阻断，不透出内部错误
        return {
            'decision': 'BLOCK',
            'classification': 'SECRET',
            'reason_codes': ['ATTACHMENT_SCAN_FAILED'],
            'user_message': '附件未通过安全预检，已阻止进入 AI 上下文。',
        }

    reasons = []
    raw_reasons = getattr(result, 'reason_codes', ()) or ()
    if isinstance(raw_reasons, (list, tuple, set, frozenset)):
        for value in raw_reasons:
            code = str(value or '').strip()[:MAX_POLICY_TEXT]
            if code and code not in reasons:
                reasons.append(code)
            if len(reasons) >= MAX_ATTACHMENT_REASONS:
                break
    if bool(getattr(result, 'quarantined', False)):
        decision = 'BLOCK'
        classification = 'SECRET'
        user_message = '附件包含不可外发内容，已阻止进入 AI 上下文。'
    elif reasons:
        decision = 'MINIMIZE'
        classification = 'INTERNAL'
        user_message = '附件包含敏感内容，进入 AI 上下文前会被最小化处理。'
    else:
        decision = 'ALLOW'
        classification = 'INTERNAL'
        user_message = '附件已通过安全检查。'
    return {
        'decision': decision,
        'classification': classification,
        'reason_codes': reasons,
        'user_message': user_message,
    }


def list_events(user, params) -> dict:
    filters = normalize_event_filters(params)
    tenant_id = _tenant_id(user)
    from netops.engine.ai.security.security_service import (
        count_security_events,
        list_security_events,
    )

    common = {
        'tenant_id': tenant_id,
        'search': filters['search'],
        'decision': filters['decision'],
        'classification': filters['classification'],
    }
    total = count_security_events(**common)
    rows = list_security_events(
        **common,
        limit=filters['page_size'],
        offset=(filters['page'] - 1) * filters['page_size'],
    )
    return {
        'items': [_project_event(row) for row in (rows or [])],
        'total': int(total or 0),
        'page': filters['page'],
        'page_size': filters['page_size'],
    }


def list_incidents(user, params) -> dict:
    filters = normalize_incident_filters(params)
    tenant_id = _tenant_id(user)
    from netops.engine.ai.security.security_service import (
        count_security_incidents,
        list_security_incidents,
    )

    common = {
        'tenant_id': tenant_id,
        'search': filters['search'],
        'severity': filters['severity'],
    }
    status = filters['status'] or None
    total = count_security_incidents(status=status, **common)
    rows = list_security_incidents(
        status=status,
        **common,
        limit=filters['page_size'],
        offset=(filters['page'] - 1) * filters['page_size'],
    )
    return {
        'items': [_project_incident(row) for row in (rows or [])],
        'total': int(total or 0),
        'page': filters['page'],
        'page_size': filters['page_size'],
    }


def resolve_incident(user, incident_id) -> dict:
    incident_id = _text(incident_id, 'incident_id', MAX_ID)
    if not incident_id:
        raise ValueError('incident_id 不能为空。')
    from netops.engine.ai.security.security_service import resolve_security_incident

    result = resolve_security_incident(
        tenant_id=_tenant_id(user),
        incident_id=incident_id,
        resolved_by=_user_id(user),
    )
    item = result if isinstance(result, dict) else {}
    return {
        'id': str(item.get('id') or incident_id),
        'status': str(item.get('status') or 'resolved'),
        'resolved_at': str(item.get('resolved_at') or ''),
    }


def adapter_audit(root=None) -> dict:
    """只读扫描 AI 适配器目录，报告绕开安全网关的直接外呼。

    只返回相对路径与计数，不返回源码或文件内容；``root`` 仅用于测试注入。
    """
    from datetime import datetime, timezone

    base = Path(root) if root is not None else _ADAPTER_AUDIT_ROOT
    if not base.is_dir():
        raise LookupError('AI 适配器目录不存在。')
    allowed = {(base / item).resolve() for item in ADAPTER_AUDIT_BOUNDARIES}
    bypass_paths = []
    bypass_count = 0
    for path in sorted(base.rglob('*.py')):
        resolved = path.resolve()
        if resolved in allowed or 'tests' in path.parts:
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        if not any(marker in text for marker in ADAPTER_AUDIT_MARKERS):
            continue
        bypass_count += 1
        if len(bypass_paths) < ADAPTER_AUDIT_MAX_PATHS:
            bypass_paths.append(path.relative_to(base).as_posix())
    return {
        'audit_version': ADAPTER_AUDIT_VERSION,
        'checked_root': 'engine/ai',
        'bypass_count': bypass_count,
        'bypass_paths': bypass_paths,
        'gateway_boundaries': list(ADAPTER_AUDIT_BOUNDARIES),
        'decision': 'PASS' if not bypass_count else 'REVIEW',
        'generated_at': datetime.now(timezone.utc).isoformat(),
    }
