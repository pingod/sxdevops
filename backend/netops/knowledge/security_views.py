"""AI 安全网关审计接口：部署状态、安全事件与安全事件工单。"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import security_ops


def _call(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiSecurityStatusView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        return Response(_call(security_ops.deployment_status))


class AiSecurityPolicyView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        return Response(_call(security_ops.policy))


class AiSecurityTestPayloadView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def post(self, request):
        payload = _call(
            security_ops.test_payload, self.netops_user(), request.data,
        )
        return Response(payload)


class AiSecurityEventView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        payload = _call(
            security_ops.list_events, self.netops_user(), request.query_params,
        )
        return Response(payload)


class AiSecurityIncidentView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        payload = _call(
            security_ops.list_incidents, self.netops_user(), request.query_params,
        )
        return Response(payload)


class AiSecurityIncidentResolveView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.manage',)

    def post(self, request, incident_id):
        payload = _call(
            security_ops.resolve_incident, self.netops_user(), incident_id,
        )
        mirror_event(
            request,
            action='aiops.security.incident.resolve',
            title=f"关闭 AI 安全事件工单 {payload.get('id') or incident_id}",
            summary=str(payload.get('resolved_at') or ''),
            severity='warning',
            resource_type='aiops_security_incident',
            resource_id=str(payload.get('id') or incident_id),
            metadata={'status': payload.get('status')},
        )
        return Response(payload)
