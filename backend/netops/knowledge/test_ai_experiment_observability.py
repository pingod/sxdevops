"""AI 实验观测接口的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.services.ai_experiment_service import (
    ExperimentPersistenceError,
)
from netops.knowledge import evaluation_views
from netops.knowledge import experiment_observability_ops as ops
from netops.knowledge.evaluation_views import (
    AiExperimentObservabilityView,
    ExperimentObservabilityUnavailable,
)


def _request(params=None):
    return SimpleNamespace(
        method='GET', data={}, query_params=params or {},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class ObservabilityTests(SimpleTestCase):
    def test_defaults_limit_and_tenant(self):
        with mock.patch(
            'netops.engine.ai.services.ai_experiment_service.'
            'get_experiment_observability',
            return_value={'schema_version': 'obs-002-v1'},
        ) as observability:
            payload = ops.observability()
        self.assertEqual(payload['schema_version'], 'obs-002-v1')
        self.assertEqual(
            observability.call_args.kwargs,
            {'tenant_id': 'tenant-default', 'limit': 50},
        )

    def test_custom_limit_and_tenant(self):
        with mock.patch(
            'netops.engine.ai.services.ai_experiment_service.'
            'get_experiment_observability',
            return_value={},
        ) as observability:
            ops.observability(limit='25', tenant_id='t1')
        self.assertEqual(
            observability.call_args.kwargs, {'tenant_id': 't1', 'limit': 25},
        )

    def test_invalid_limit_is_rejected(self):
        for value in (0, 101, 'x'):
            with self.assertRaises(ValueError):
                ops.observability(limit=value)
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1–100'):
            ops.observability(limit=101)


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-evaluation-observability'),
            '/api/netops/ai/evaluation/observability/',
        )

    def test_requires_knowledge_view(self):
        self.assertEqual(
            AiExperimentObservabilityView.required_permissions,
            ('netops.knowledge.view',),
        )


class ViewTests(SimpleTestCase):
    def test_returns_redacted_payload(self):
        request = _request({'limit': '25'})
        payload = {
            'schema_version': 'obs-002-v1', 'redacted': True,
            'runs': [], 'rollouts': [], 'shadow_observations': [],
        }
        with mock.patch.object(
            AiExperimentObservabilityView, 'netops_user',
            return_value={'tenant_id': 't1'},
        ), mock.patch.object(
            ops, 'observability', return_value=payload,
        ) as observability:
            view = AiExperimentObservabilityView()
            view.request = request
            response = view.get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(
            observability.call_args.kwargs, {'limit': '25', 'tenant_id': 't1'},
        )

    def test_persistence_unavailable_maps_to_503(self):
        request = _request()
        with mock.patch.object(
            AiExperimentObservabilityView, 'netops_user', return_value={},
        ), mock.patch.object(
            ops, 'observability',
            side_effect=ExperimentPersistenceError('requires PostgreSQL'),
        ):
            view = AiExperimentObservabilityView()
            view.request = request
            with self.assertRaises(ExperimentObservabilityUnavailable) as ctx:
                view.get(request)
        self.assertEqual(ctx.exception.status_code, 503)

    def test_invalid_limit_maps_to_400(self):
        request = _request({'limit': 'x'})
        with mock.patch.object(
            AiExperimentObservabilityView, 'netops_user', return_value={},
        ), mock.patch.object(
            evaluation_views.experiment_observability_ops, 'observability',
            side_effect=ValueError('limit 必须是整数。'),
        ):
            view = AiExperimentObservabilityView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, 'limit 必须是整数'):
                view.get(request)
