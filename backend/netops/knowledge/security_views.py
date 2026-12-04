"""AI 安全网关审计接口：部署状态、安全事件与安全事件工单。"""
from __future__ import annotations

from django.http import HttpResponse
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


class AiSecurityAdapterAuditView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        return Response(_call(security_ops.adapter_audit))


class AiSecurityAttachmentCheckView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request):
        payload = _call(security_ops.scan_attachment, request.data)
        return Response(payload)


class AiSecurityEventExportView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        content = _call(
            security_ops.export_events, self.netops_user(), request.query_params,
        )
        row_count = max(len(content.strip().splitlines()) - 1, 0)
        response = HttpResponse(
            ('\ufeff' + content).encode('utf-8'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="ai-security-events.csv"'
        response['X-Export-Limit'] = str(security_ops.EXPORT_LIMIT)
        response['X-Export-Rows'] = str(row_count)
        mirror_event(
            request,
            action='aiops.security.events.export',
            title='导出 AI 安全事件',
            summary=f'共 {row_count} 条',
            severity='info',
            resource_type='aiops_security_event',
            resource_id='export',
            metadata={'row_count': row_count},
        )
        return response


class AiSecurityIncidentView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)
    required_write_permissions = ('aiops.audit.manage',)

    def get(self, request):
        payload = _call(
            security_ops.list_incidents, self.netops_user(), request.query_params,
        )
        return Response(payload)

    def post(self, request):
        payload = _call(
            security_ops.create_incident, self.netops_user(), request.data,
        )
        mirror_event(
            request,
            action='aiops.security.incident.create',
            title=f"创建 AI 安全事件工单 {payload.get('id')}",
            summary=str(payload.get('incident_type') or ''),
            severity='warning',
            resource_type='aiops_security_incident',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'incident_type': payload.get('incident_type'),
                'severity': payload.get('severity'),
                'evidence_key_count': len(payload.get('evidence_keys') or []),
            },
        )
        return Response(payload, status=201)


class AiSecurityIncidentExportView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        content = _call(
            security_ops.export_incidents, self.netops_user(), request.query_params,
        )
        row_count = max(len(content.strip().splitlines()) - 1, 0)
        response = HttpResponse(
            ('\ufeff' + content).encode('utf-8'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="ai-security-incidents.csv"'
        response['X-Export-Limit'] = str(security_ops.EXPORT_LIMIT)
        response['X-Export-Rows'] = str(row_count)
        mirror_event(
            request,
            action='aiops.security.incidents.export',
            title='导出 AI 安全事件工单',
            summary=f'共 {row_count} 条',
            severity='info',
            resource_type='aiops_security_incident',
            resource_id='export',
            metadata={'row_count': row_count},
        )
        return response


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
