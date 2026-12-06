"""AI 评测与实验观测接口。

只读展示引擎实验运行、灰度与影子观测（已脱敏）；实验持久化需要
PostgreSQL，不可用时返回 503 而不是伪装成空结果。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from netops.core.views import NetopsAPIView, translate_engine_exception

from . import experiment_observability_ops


class ExperimentObservabilityUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '实验观测暂不可用（需要 PostgreSQL 持久化）。'
    default_code = 'eval_observability_unavailable'


class EvaluationUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '评测暂不可用。'
    default_code = 'knowledge_evaluation_unavailable'


_EVALUATION_UNAVAILABLE_DETAILS = {
    'EVAL_DATASET_NOT_CONFIGURED': '评测数据集未配置，暂无法运行评测。',
    'EVAL_RUNNER_UNAVAILABLE': '评测运行脚本未配置，暂无法运行评测。',
    'EVAL_POSTGRES_REQUIRED': '评测需要 PostgreSQL，当前环境不可用。',
    'EVAL_RUN_FAILED': '评测执行失败，请稍后重试。',
}

_EVALUATION_INVALID_DETAILS = {
    'EVAL_DATASET_INVALID': '评测数据集格式不合法。',
    'EVAL_DATASET_TOO_LARGE': '评测数据集超出大小限制。',
}


class KnowledgeEvaluationRunView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('netops.knowledge.manage',)

    def post(self, request):
        from netops.engine.services import knowledge_evaluation_service as service

        actor = self.netops_user() or {}
        try:
            report = service.run_evaluation(actor)
        except service.KnowledgeEvaluationError as exc:
            if exc.code in _EVALUATION_INVALID_DETAILS:
                raise ValidationError(_EVALUATION_INVALID_DETAILS[exc.code]) from exc
            raise EvaluationUnavailable(
                _EVALUATION_UNAVAILABLE_DETAILS.get(exc.code, '评测暂不可用。'),
            ) from exc
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        # 用例明细含预期文档标识，接口只返回阈值、指标与结论。
        report.pop('cases', None)
        report.pop('tenant_id', None)
        report['redacted'] = True
        report['contains_case_content'] = False
        return Response(report)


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
