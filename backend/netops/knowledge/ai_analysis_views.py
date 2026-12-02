"""AI 分析、用量与审计接口。

四类分析默认关闭：只有 ``AI_ENABLED`` 打开时才允许调用；未开启时返回 403 并
给出中文提示，绝不触达任何模型。用量与审计只读。
"""
from __future__ import annotations

from django.conf import settings
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import ai_analysis_ops

AI_DISABLED_MESSAGE = (
    'AI 默认关闭：未开启 AI_ENABLED，不会调用任何模型。'
    '如需使用分析能力，请先完成模型 Provider 与安全评估配置。'
)


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except LookupError as exc:
        raise ValidationError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def ai_enabled():
    return bool(getattr(settings, 'AI_ENABLED', False))


class AIAnalysisView(NetopsAPIView):
    """``POST /api/netops/ai/analysis/<kind>/``。"""

    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.analyze',)
    kind = None

    def post(self, request):
        if not ai_enabled():
            raise PermissionDenied(AI_DISABLED_MESSAGE)
        kind = self.kind
        data = request.data if isinstance(request.data, dict) else {}
        result = _run(ai_analysis_ops.analyze, kind, data, self.netops_user())
        mirror_event(
            request,
            action=f'netops.ai.analysis.{kind}',
            title=f'AI 分析 {kind}',
            summary=str(result.get('request_id') or ''),
            resource_type='ai_analysis',
            resource_id=str(result.get('request_id') or ''),
            metadata={'scene': kind},
        )
        return Response({'kind': kind, 'result': result})


class CommandAnalysisView(AIAnalysisView):
    kind = 'command'


class ConfigAnalysisView(AIAnalysisView):
    kind = 'config'


class DiffAnalysisView(AIAnalysisView):
    kind = 'diff'


class AlarmAnalysisView(AIAnalysisView):
    kind = 'alarm'


class AIUsageView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request):
        days = _run(
            ai_analysis_ops.normalize_days, request.query_params.get('days'),
        )
        with engine_connection() as conn:
            payload = _run(ai_analysis_ops.usage_summary, conn, days)
        return Response(payload)


class AIAuditView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.audit.view',)

    def get(self, request):
        filters = _run(ai_analysis_ops.normalize_audit_filters, request.query_params)
        with engine_connection() as conn:
            payload = _run(ai_analysis_ops.list_audit, conn, filters)
        return Response(payload)


class AIStatusView(APIView):
    """AI 开关与就绪状态；不要求网络运维权限，供配置页显示关闭态提示。"""

    def get(self, request):
        from .ai_config import get_ai_status

        try:
            status = get_ai_status()
        except Exception as exc:  # noqa: BLE001 - 状态查询失败时仍返回关闭态
            status = {'enabled': ai_enabled(), 'ready': False, 'message': str(exc)}
        return Response({
            'ai_enabled': ai_enabled(),
            'external_enabled': bool(getattr(settings, 'EXTERNAL_AI_ENABLED', False)),
            'status': status,
        })
