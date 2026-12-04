"""AI Agent 智能诊断接口。

运行默认关闭：只有 ``AI_ENABLED`` 打开时才允许调用 Runner；未开启时返回
403 并给出中文提示，绝不触达任何模型。列表、工具目录、轨迹与取消只读写
nexora 自己的表。
"""
from __future__ import annotations

from django.conf import settings
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import agent_ops

AI_DISABLED_MESSAGE = (
    'AI 默认关闭：未开启 AI_ENABLED，不会调用任何模型。'
    '如需使用智能诊断，请先完成模型 Provider 与安全评估配置。'
)


def ai_enabled():
    return bool(getattr(settings, 'AI_ENABLED', False))


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiAgentListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(agent_ops.list_agents, conn)
        return Response(payload)


class AiAgentToolListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request):
        return Response(_run(agent_ops.list_tools))


class AiAgentRunView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request):
        if not ai_enabled():
            raise PermissionDenied(AI_DISABLED_MESSAGE)
        data = request.data if isinstance(request.data, dict) else {}
        result = _run(agent_ops.run_agent, self.netops_user(), data)
        mirror_event(
            request,
            action='netops.ai.agent.run',
            title=f"AI 智能诊断 {result.get('agent_code') or ''}",
            summary=str(result.get('run_id') or ''),
            resource_type='ai_agent_run',
            resource_id=str(result.get('run_id') or ''),
            metadata={'status': result.get('status')},
        )
        return Response(result)


class AiAgentTraceView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request, run_id):
        with engine_connection() as conn:
            payload = _run(agent_ops.get_trace, conn, self.netops_user(), run_id)
        return Response(payload)


class AiAgentCancelView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request, run_id):
        with engine_connection() as conn:
            payload = _run(agent_ops.cancel_run, conn, self.netops_user(), run_id)
            conn.commit()
        mirror_event(
            request,
            action='netops.ai.agent.cancel',
            title=f"取消 AI 智能诊断 {run_id}",
            summary=str(payload.get('status') or ''),
            resource_type='ai_agent_run',
            resource_id=str(payload.get('run_id') or run_id),
            metadata={'cancel_requested': payload.get('cancel_requested')},
        )
        return Response(payload)
