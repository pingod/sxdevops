"""AI 配置生成与变更草稿接口。

生成默认关闭：未开启 ``AI_ENABLED`` 时返回 403，不构造请求也不触达模型。
草稿接口只接受服务端签发的计划令牌，令牌错误映射 403，风险未确认映射 409。
"""
from __future__ import annotations

from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsAPIView, NetopsConflict, translate_engine_exception

from . import governance_ops
from .agent_views import AI_DISABLED_MESSAGE, ai_enabled


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiConfigGenerateView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request):
        if not ai_enabled():
            raise PermissionDenied(AI_DISABLED_MESSAGE)
        data = request.data if isinstance(request.data, dict) else {}
        result = _run(governance_ops.generate_config, self.netops_user(), data)
        mirror_event(
            request,
            action='netops.ai.governance.generate',
            title=f"AI 生成配置方案 {result.get('vendor') or ''}",
            summary=str(result.get('request_id') or ''),
            resource_type='ai_config_plan',
            resource_id=str(result.get('request_id') or ''),
            metadata={
                'command_count': len(result.get('commands') or []),
                'warning_count': len(result.get('safety_warnings') or []),
            },
        )
        return Response(result)


class AiConfigDraftView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            result = governance_ops.create_draft(self.netops_user(), data)
        except governance_ops.PlanTokenError as exc:
            raise PermissionDenied(str(exc)) from exc
        except governance_ops.DraftRiskNotAcknowledged as exc:
            raise NetopsConflict(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.ai.governance.draft',
            title=f"AI 配置变更草稿 {result.get('order_number') or result.get('change_id') or ''}",
            summary=str(result.get('title') or ''),
            resource_type='change_order',
            resource_id=str(result.get('change_id') or ''),
            metadata={
                'command_count': result.get('command_count'),
                'status': result.get('status'),
            },
        )
        return Response(result, status=201)
