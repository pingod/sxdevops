"""PAM 外发审计事件排队接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import external_event_ops


class PamExternalEventView(NetopsAPIView):
    """把一条脱敏后的 PAM 审计事件排队到外部目标（SIEM/日志平台）。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.operate',)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                payload = external_event_ops.queue_event(
                    conn, data,
                    tenant_id=str(self.netops_user().get('tenant_id') or ''),
                )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='pam.audit.external_event.queue',
            title=f"外发审计事件 {payload.get('destination_type') or ''}",
            summary=str(payload.get('session_id') or payload.get('id') or ''),
            resource_type='netops_pam_external_event',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'event_type': payload.get('event_type'),
                'destination_type': payload.get('destination_type'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)
