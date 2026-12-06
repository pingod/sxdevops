"""知识库评测运行接口：参数边界、脱敏返回与不可用映射（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.engine.services import knowledge_evaluation_service
from netops.knowledge.evaluation_views import (
    EvaluationUnavailable,
    KnowledgeEvaluationRunView,
)


def _request():
    return SimpleNamespace(
        method='POST', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-knowledge-evaluation-run'),
            '/api/netops/knowledge/evaluation/run/',
        )

    def test_requires_knowledge_manage(self):
        self.assertEqual(
            KnowledgeEvaluationRunView.required_permissions,
            ('netops.knowledge.manage',),
        )


class EvaluationRunViewTests(SimpleTestCase):
    def _post(self, actor=None):
        request = _request()
        view = KnowledgeEvaluationRunView()
        view.request = request
        with mock.patch.object(
            KnowledgeEvaluationRunView, 'netops_user', return_value=actor or {},
        ):
            return view.post(request)

    def test_success_strips_case_details_and_tenant(self):
        report = {
            'status': 'passed',
            'tenant_id': 't1',
            'case_count': 2,
            'metrics': {'retrieval_accuracy': 0.97},
            'gates': [{'metric': 'retrieval_accuracy', 'passed': True}],
            'cases': [{'id': 'case-1', 'expected_ids': ['doc-1']}],
        }
        with mock.patch.object(
            knowledge_evaluation_service, 'run_evaluation', return_value=report,
        ):
            response = self._post({'tenant_id': 't1'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('cases', response.data)
        self.assertNotIn('tenant_id', response.data)
        self.assertTrue(response.data['redacted'])
        self.assertFalse(response.data['contains_case_content'])
        self.assertEqual(response.data['metrics']['retrieval_accuracy'], 0.97)

    def test_dataset_missing_maps_to_503_with_chinese_detail(self):
        error = knowledge_evaluation_service.KnowledgeEvaluationError(
            'EVAL_DATASET_NOT_CONFIGURED', 'Evaluation dataset is not configured', 503,
        )
        with mock.patch.object(
            knowledge_evaluation_service, 'run_evaluation', side_effect=error,
        ):
            with self.assertRaises(EvaluationUnavailable) as ctx:
                self._post()
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn('评测数据集未配置', str(ctx.exception.detail))

    def test_runner_missing_maps_to_503(self):
        error = knowledge_evaluation_service.KnowledgeEvaluationError(
            'EVAL_RUNNER_UNAVAILABLE', 'runner unavailable', 503,
        )
        with mock.patch.object(
            knowledge_evaluation_service, 'run_evaluation', side_effect=error,
        ):
            with self.assertRaises(EvaluationUnavailable) as ctx:
                self._post()
        self.assertIn('评测运行脚本未配置', str(ctx.exception.detail))

    def test_invalid_dataset_maps_to_400(self):
        error = knowledge_evaluation_service.KnowledgeEvaluationError(
            'EVAL_DATASET_INVALID', 'invalid dataset', 503,
        )
        with mock.patch.object(
            knowledge_evaluation_service, 'run_evaluation', side_effect=error,
        ):
            with self.assertRaisesMessage(ValidationError, '评测数据集格式不合法'):
                self._post()

    def test_unexpected_engine_error_is_not_exposed(self):
        with mock.patch.object(
            knowledge_evaluation_service, 'run_evaluation',
            side_effect=RuntimeError('engine exploded'),
        ):
            with self.assertRaises(NetopsEngineError) as ctx:
                self._post()
        self.assertNotIn('engine exploded', str(ctx.exception.detail))
