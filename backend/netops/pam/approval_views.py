"""PAM 命令审批请求接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import approval_ops


class PamApprovalViewSet(NetopsServiceViewSet):
    """CONFIRM 命令审批：列表、详情、申请与决定。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'create': 'netops.pam.request',
        'decide': 'netops.pam.operate',
    }

    def _query(self, request):
        return request.query_params if hasattr(request, 'query_params') else {}

    def list(self, request):
        try:
            with engine_connection() as conn:
                payload = approval_ops.list_approvals(
                    conn, self.netops_user(), self._query(request),
                )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    def retrieve(self, request, pk=None):
        try:
            with engine_connection() as conn:
                payload = approval_ops.get_approval(conn, self.netops_user(), pk)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = approval_ops.request_approval(self.netops_user(), data)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='pam.approval.request',
            title=f"申请命令审批 {payload.get('id') or ''}",
            summary=f"会话 {payload.get('session_id') or ''}",
            resource_type='netops_pam_approval',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'session_id': payload.get('session_id'),
                'command_event_id': payload.get('command_event_id'),
                'expires_at': payload.get('expires_at'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def decide(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = approval_ops.decide_approval(pk, self.netops_user(), data)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='pam.approval.decide',
            title=f"命令审批 {payload.get('state') or ''}",
            summary=f"审批单 {payload.get('id') or pk}",
            severity='warning' if payload.get('state') == 'denied' else 'info',
            resource_type='netops_pam_approval',
            resource_id=str(payload.get('id') or pk),
            metadata={
                'state': payload.get('state'),
                'mfa_verified': payload.get('mfa_verified'),
                'command_event_id': payload.get('command_event_id'),
            },
        )
        return Response(payload)
