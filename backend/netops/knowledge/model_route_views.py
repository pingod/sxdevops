"""AI 场景模型路由接口。

读接口用于查看场景与可用模型，写接口维护场景路由；写入与删除镜像事件墙。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import model_route_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiModelRouteListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)
    required_write_permissions = ('aiops.config.manage',)

    def get_permissions(self):
        if self.request.method not in ('GET', 'HEAD', 'OPTIONS'):
            self.required_permissions = self.required_write_permissions
        return super().get_permissions()

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(model_route_ops.list_routes, conn)
        return Response(payload)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            route = _run(model_route_ops.upsert_route, conn, self.netops_user(), data)
            conn.commit()
        mirror_event(
            request,
            action='netops.ai.model_route.upsert',
            title=f"更新 AI 场景路由 {route.get('scene') or ''}",
            summary=str(route.get('model_code') or route.get('model_id') or ''),
            resource_type='ai_model_route',
            resource_id=str(route.get('id') or ''),
            resource_name=str(route.get('scene') or ''),
            metadata={
                'fallback_model_id': route.get('fallback_model_id'),
                'enabled': route.get('enabled'),
                'priority': route.get('priority'),
            },
        )
        return Response(route, status=200)


class AiModelRouteOptionsView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(model_route_ops.route_options, conn)
        return Response(payload)


class AiModelRouteDetailView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def delete(self, request, scene):
        with engine_connection() as conn:
            payload = _run(model_route_ops.delete_route, conn, scene)
            conn.commit()
        mirror_event(
            request,
            action='netops.ai.model_route.delete',
            title=f"删除 AI 场景路由 {payload.get('scene') or scene}",
            resource_type='ai_model_route',
            resource_id=str(payload.get('scene') or scene),
            resource_name=str(payload.get('scene') or scene),
        )
        return Response(payload)
