"""AI 评测与实验观测接口。

只读展示引擎实验运行、灰度与影子观测（已脱敏）；实验持久化需要
PostgreSQL，不可用时返回 503 而不是伪装成空结果。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from netops.core.views import NetopsAPIView, translate_engine_exception

from . import experiment_observability_ops


class ExperimentObservabilityUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '实验观测暂不可用（需要 PostgreSQL 持久化）。'
    default_code = 'eval_observability_unavailable'


class AiExperimentObservabilityView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('netops.knowledge.view',)

    def get(self, request):
        from netops.engine.ai.services.ai_experiment_service import (
            ExperimentPersistenceError,
        )

        actor = self.netops_user() or {}
        tenant_id = str(actor.get('tenant_id') or 'tenant-default')
        try:
            payload = experiment_observability_ops.observability(
                limit=request.query_params.get('limit') or 50,
                tenant_id=tenant_id,
            )
        except ExperimentPersistenceError as exc:
            raise ExperimentObservabilityUnavailable() from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)
