"""知识引擎 UAT 用例与签署记录。

用例目录由引擎内置、代码只读；用户只记录验收结论、备注和证据引用。
"""
from __future__ import annotations

from .services import _text


def _service():
    from netops.engine.services import knowledge_uat_service

    return knowledge_uat_service


def _tenant(user):
    from netops.engine.core.tenant_policy import tenant_id_for_write

    return tenant_id_for_write(user=user)


def list_cases(params, user):
    params = params if isinstance(params, dict) else {}
    return _service().list_uat_cases(
        tenant_id=_tenant(user),
        campaign_id=_text(params.get('campaign_id'), 'campaign_id', 128) or _service().CAMPAIGN_ID,
        suite=_text(params.get('suite'), 'suite', 32),
        vendor=_text(params.get('vendor'), 'vendor', 64),
        status=_text(params.get('status'), 'status', 32) or 'all',
        search=_text(params.get('search'), 'search', 256),
    )


def case_detail(case_id, user):
    case_id = _text(case_id, 'case_id', 128, required=True)
    payload = list_cases({'search': case_id}, user)
    item = next((row for row in payload.get('items') or [] if row.get('case_id') == case_id), None)
    if item is None:
        raise LookupError('UAT 用例不存在')
    return item


def sign_case(case_id, data, user):
    data = data if isinstance(data, dict) else {}
    decision = _text(data.get('decision'), 'decision', 32, required=True).lower()
    return _service().sign_uat_case(
        case_id,
        tenant_id=_tenant(user),
        campaign_id=_text(data.get('campaign_id'), 'campaign_id', 128) or _service().CAMPAIGN_ID,
        user=user,
        decision=decision,
        comment=_text(data.get('comment'), 'comment', 4000),
        evidence_ref=_text(data.get('evidence_ref'), 'evidence_ref', 1024),
    )


def case_history(case_id, user):
    return _service().list_uat_case_history(
        case_id,
        tenant_id=_tenant(user),
        campaign_id=_service().CAMPAIGN_ID,
    )
