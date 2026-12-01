"""配置合规接口：概览、规则基线、审计发现与执行。

合规规则、运行记录与发现由 vendored 引擎 ``compliance_service`` 维护，
表结构来自 NEXORA 基线 schema；本层只做参数校验、分页信封、RBAC 与事件墙。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception
from rbac.permissions import build_rbac_permission

FINDING_STATUSES = ('open', 'in_progress', 'accepted_risk', 'resolved')
SEVERITIES = ('critical', 'high', 'medium', 'low')
MAX_RUN_DEVICES = 500
MAX_SEARCH_LENGTH = 200
MAX_OWNER_LENGTH = 128
MAX_NOTE_LENGTH = 2000


def _service():
    from netops.engine.services import compliance_service

    return compliance_service


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _choice(value, allowed, field, allow_all=True):
    text = str(value or '').strip()
    if not text or (allow_all and text == 'all'):
        return ''
    if text not in allowed:
        raise ValidationError({field: [f'不支持的值：{text}']})
    return text


class ComplianceViewSet(NetopsServiceViewSet):
    """配置合规基线、审计发现与执行。"""

    netops_module = 'config'
    rbac_permissions = {
        'overview': 'netops.config.view',
        'rules': 'netops.config.view',
        'findings': 'netops.config.view',
        'finding': 'netops.config.view',
        'update_finding': 'netops.config.manage',
        'run': 'netops.config.manage',
    }

    def get_permissions(self):
        # 同一路径 GET 读详情（view），PUT 跟进（manage）。
        if (
            getattr(self, 'action', None) == 'finding'
            and getattr(self.request, 'method', 'GET') == 'PUT'
        ):
            return [
                IsAuthenticated(),
                build_rbac_permission('netops.config.manage')(),
            ]
        return super().get_permissions()

    @action(detail=False, methods=['get'])
    def overview(self, request):
        return Response(_run(_service().get_overview))

    @action(detail=False, methods=['get'])
    def rules(self, request):
        return Response({'items': _run(_service().list_rules)})

    @action(detail=False, methods=['get'])
    def findings(self, request):
        params = request.query_params
        pagination = self.get_pagination(default_page_size=20)
        severity = _choice(params.get('severity'), SEVERITIES, 'severity')
        finding_status = _choice(params.get('status'), FINDING_STATUSES, 'status')
        category = str(params.get('category') or '').strip()[:64]
        search = str(params.get('search') or '').strip()[:MAX_SEARCH_LENGTH]
        payload = _run(
            _service().list_findings,
            severity=severity or None,
            status=finding_status or None,
            category=category or None,
            search=search or None,
            page=pagination.page,
            page_size=pagination.page_size,
        )
        return Response(
            pagination.envelope(payload.get('items'), payload.get('total'))
        )

    @action(
        detail=False, methods=['get', 'put'],
        url_path=r'findings/(?P<finding_id>[^/.]+)',
    )
    def finding(self, request, finding_id=None):
        if request.method == 'PUT':
            return self.update_finding(request, finding_id)
        item = _run(_service().get_finding, finding_id)
        if not item:
            raise NotFound('合规发现不存在')
        return Response(item)

    def update_finding(self, request, finding_id):
        data = request.data if isinstance(request.data, dict) else {}
        finding_status = _choice(
            data.get('status'), FINDING_STATUSES, 'status', allow_all=False,
        )
        owner = data.get('owner')
        note = data.get('note')
        if owner is not None:
            owner = str(owner).strip()
            if len(owner) > MAX_OWNER_LENGTH:
                raise ValidationError(
                    {'owner': [f'负责人不能超过 {MAX_OWNER_LENGTH} 字']}
                )
        if note is not None:
            note = str(note).strip()
            if len(note) > MAX_NOTE_LENGTH:
                raise ValidationError(
                    {'note': [f'备注不能超过 {MAX_NOTE_LENGTH} 字']}
                )
        if not finding_status and owner is None and note is None:
            raise ValidationError({'detail': ['请提供 status、owner 或 note']})
        item = _run(
            _service().update_finding,
            finding_id,
            status=finding_status or None,
            owner=owner,
            note=note,
        )
        if not item:
            raise NotFound('合规发现不存在')
        mirror_event(
            request=request,
            action='compliance.finding.update',
            title='更新合规发现',
            summary=f'{item.get("title") or finding_id} · {item.get("status")}',
            resource_type='compliance_finding',
            resource_id=finding_id,
            resource_name=item.get('title') or '',
            metadata={
                'status': item.get('status') or '',
                'owner': item.get('owner') or '',
                'rule_id': item.get('rule_id') or '',
                'device_id': item.get('device_id') or '',
            },
        )
        return Response(item)

    @action(detail=False, methods=['post'])
    def run(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        device_ids = data.get('device_ids') or []
        if device_ids:
            if not isinstance(device_ids, list) or any(
                not isinstance(entry, str) or not entry.strip()
                for entry in device_ids
            ):
                raise ValidationError({'device_ids': ['必须是设备 ID 数组']})
            device_ids = list(dict.fromkeys(
                entry.strip() for entry in device_ids
            ))
            if len(device_ids) > MAX_RUN_DEVICES:
                raise ValidationError(
                    {'device_ids': [f'单次最多审计 {MAX_RUN_DEVICES} 台设备']}
                )
        user = self.netops_user()
        summary = _run(
            _service().run_compliance_audit,
            device_ids=device_ids or None,
            initiated_by=user['username'],
            actor_id=str(user['id']),
            actor_role=user['role'],
        )
        mirror_event(
            request=request,
            action='compliance.run',
            title='执行配置合规审计',
            summary=(
                f"设备 {summary.get('total_devices') or 0} 台，"
                f"得分 {summary.get('score')}，"
                f"未通过检查 {summary.get('failed_checks') or 0} 项"
            ),
            resource_type='compliance_run',
            resource_id=summary.get('run_id') or '',
            metadata={
                'total_devices': summary.get('total_devices') or 0,
                'total_rules': summary.get('total_rules') or 0,
                'score': summary.get('score'),
                'failed_checks': summary.get('failed_checks') or 0,
            },
        )
        return Response(summary, status=status.HTTP_201_CREATED)