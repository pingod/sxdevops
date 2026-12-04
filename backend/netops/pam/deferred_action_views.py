"""PAM 延迟动作登记接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import deferred_action_ops


class PamDeferredActionViewSet(NetopsServiceViewSet):
    """高风险命令的延迟执行登记：列表与登记。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'create': 'netops.pam.operate',
    }

    def _query(self, request):
        return request.query_params if hasattr(request, 'query_params') else {}

    def list(self, request):
        try:
            with engine_connection() as conn:
                payload = deferred_action_ops.list_deferred_actions(
                    conn, self.netops_user(), self._query(request),
                )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)

    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            payload = deferred_action_ops.create_deferred_action(
                self.netops_user(), data,
            )
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='pam.deferred_action.create',
            title=f"登记延迟动作 {payload.get('action_code') or ''}",
            summary=f"计划执行 {payload.get('execute_at') or ''}",
            resource_type='netops_pam_deferred_action',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'session_id': payload.get('session_id'),
                'command_event_id': payload.get('command_event_id'),
                'risk_level': payload.get('risk_level'),
                'execute_at': payload.get('execute_at'),
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)
