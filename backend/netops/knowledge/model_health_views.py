"""AI 模型健康巡检接口。

汇总接口只读 ``ai_model`` / ``ai_model_health_check``；探测接口默认关闭，
只有 ``AI_ENABLED`` 打开时才允许调用，未开启时返回 403，绝不触达任何模型。
探测结果只包含状态、延迟、错误码与 SLA 统计，不包含提示词或模型输出。
"""
from __future__ import annotations

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import model_health_ops
from .agent_views import AI_DISABLED_MESSAGE, ai_enabled


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiModelHealthSummaryView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                model_health_ops.summary, conn, self.netops_user(), request.query_params
            )
        return Response(payload)


class AiModelHealthCheckAllView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def post(self, request):
        if not ai_enabled():
            raise PermissionDenied(AI_DISABLED_MESSAGE)
        result = _run(model_health_ops.check_all, self.netops_user())
        mirror_event(
            request,
            action='netops.ai.model_health.check_all',
            title='执行 AI 模型健康巡检',
            summary=f"checked={result.get('checked')} unhealthy={result.get('unhealthy')}",
            resource_type='ai_model_health',
            metadata=result,
        )
        return Response(result)


class AiModelHealthCheckView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def post(self, request, model_id):
        if not ai_enabled():
            raise PermissionDenied(AI_DISABLED_MESSAGE)
        result = _run(model_health_ops.check_model, model_id, self.netops_user())
        if result.get('error_code') == 'AI_MODEL_NOT_FOUND':
            raise NotFound('模型不存在。')
        mirror_event(
            request,
            action='netops.ai.model_health.check',
            title=f"巡检 AI 模型 {result.get('model_name') or model_id}",
            summary=str(result.get('health_status') or ''),
            resource_type='ai_model',
            resource_id=str(result.get('model_id') or model_id),
            resource_name=str(result.get('model_name') or ''),
            metadata={
                'success': result.get('success'),
                'latency_ms': result.get('latency_ms'),
                'error_code': result.get('error_code'),
            },
        )
        return Response(result)
