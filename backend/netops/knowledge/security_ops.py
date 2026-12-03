"""AI 安全网关审计（适配层）。

暴露引擎 ``ai.security`` 的部署状态、出站安全事件与安全事件工单：
- 事件与工单都按当前账号租户收敛，只做白名单投影，不返回租户标识；
- 只读查询使用引擎 ``list_*`` / ``count_*``，分页上限 200；
- 安全事件工单只允许置为 ``resolved``，事实证据由引擎在写入时裁剪，
  本层不接收、不返回原始提示词、终端输出或附件内容。
"""
from __future__ import annotations

MAX_ID = 128
MAX_SEARCH = 256
DEFAULT_TENANT = 'tenant-default'
DECISIONS = ('ALLOW', 'MINIMIZE', 'TOKENIZE', 'BLOCK')
CLASSIFICATIONS = ('PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'SECRET')
INCIDENT_STATUSES = ('open', 'investigating', 'resolved')
INCIDENT_SEVERITIES = ('low', 'medium', 'high', 'critical')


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
