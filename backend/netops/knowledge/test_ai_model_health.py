"""AI 模型健康巡检接口的单元测试（不访问 nexora 数据库与模型）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import model_health_ops, model_health_views
from netops.knowledge.model_health_views import (
    AiModelHealthCheckAllView,
    AiModelHealthCheckView,
    AiModelHealthSummaryView,
)

TODAY = datetime.now(timezone.utc).date().isoformat()


class _Result:
    def __init__(self, rows=None, rowcount=0):
        self.rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, models=None, daily=None):
        self.models = list(models or [])
        self.daily = list(daily or [])
        self.queries = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.queries.append((text, tuple(params)))
        if 'FROM ai_model_health_check' in text:
            return _Result(self.daily)
        if 'FROM ai_model m' in text:
            return _Result(self.models)
        return _Result()

    def commit(self):
        pass


@contextmanager
def _connection(conn):
    yield conn


def _request(method='GET', data=None, query_params=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=query_params or {},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _model(**overrides):
    payload = {
        'id': 'model_1', 'provider_id': 'prov_1', 'provider_name': 'DeepSeek',
        'name': 'DeepSeek Chat', 'model_code': 'deepseek-chat',
        'model_type': 'chat', 'enabled': 1, 'provider_enabled': 1,
        'health_status': 'healthy', 'last_health_check_at': '2026-12-04T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(
            reverse('netops-ai-model-health-summary'), '/api/netops/ai/model-health/summary/',
        )
        self.assertEqual(
            reverse('netops-ai-model-health-check-all'),
            '/api/netops/ai/model-health/check-all/',
        )
        self.assertEqual(
            reverse('netops-ai-model-health-check', kwargs={'model_id': 'model_1'}),
            '/api/netops/ai/model-health/model_1/check/',
        )

    def test_permissions(self):
        self.assertEqual(
            AiModelHealthSummaryView.required_permissions, ('aiops.config.view',),
        )
        self.assertEqual(
            AiModelHealthCheckAllView.required_permissions, ('aiops.config.manage',),
        )
        self.assertEqual(
            AiModelHealthCheckView.required_permissions, ('aiops.config.manage',),
        )


class ValidationTests(SimpleTestCase):
    def test_window_days(self):
        self.assertEqual(model_health_ops._window_days(None), 90)
        self.assertEqual(model_health_ops._window_days(''), 90)
        self.assertEqual(model_health_ops._window_days('7'), 7)
        self.assertEqual(model_health_ops._window_days(90), 90)
        with self.assertRaisesMessage(ValueError, '必须在 7 到 90 之间'):
            model_health_ops._window_days('6')
        with self.assertRaisesMessage(ValueError, '必须在 7 到 90 之间'):
            model_health_ops._window_days('91')
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            model_health_ops._window_days(True)
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            model_health_ops._window_days('abc')

    def test_model_id(self):
        self.assertEqual(model_health_ops._model_id(' model_1 '), 'model_1')
        with self.assertRaisesMessage(ValueError, '不能为空'):
            model_health_ops._model_id('')
        with self.assertRaisesMessage(ValueError, '不能超过 128'):
            model_health_ops._model_id('m' * 129)

    def test_identity_defaults(self):
        self.assertEqual(
            model_health_ops._identity({'id': 'u1', 'tenant_id': 't1', 'role': 'admin'}),
            ('u1', 't1', ['admin']),
        )
        self.assertEqual(
            model_health_ops._identity({}),
            ('model-health-check', 'tenant-default', ['admin']),
        )


class SummaryTests(SimpleTestCase):
    def test_summary_aggregates_models(self):
        conn = _Conn(
            models=[
                _model(),
                _model(id='model_2', name='本地关闭', enabled=0, health_status='healthy'),
                _model(id='model_3', model_type='rerank', health_status='unknown'),
            ],
            daily=[
                {'model_id': 'model_1', 'bucket_date': TODAY, 'check_count': 4,
                 'success_count': 3, 'avg_latency_ms': 120.0},
            ],
        )
        payload = model_health_ops.summary(conn, {}, {'window_days': '7'})
        self.assertEqual(payload['window_days'], 7)
        self.assertEqual(payload['service_count'], 3)
        self.assertEqual(payload['monitored_service_count'], 1)
        self.assertEqual(payload['checked_service_count'], 1)
        self.assertEqual(payload['total_check_count'], 4)
        self.assertEqual(payload['total_failure_count'], 1)
        self.assertEqual(payload['availability_percent'], 75.0)
        self.assertEqual(payload['avg_latency_ms'], 120)
        self.assertEqual(payload['overall_status'], 'healthy')

        first = payload['services'][0]
        self.assertEqual(first['window_availability_percent'], 75.0)
        self.assertEqual(len(first['timeline']), 7)
        self.assertEqual(first['timeline'][-1]['status'], 'unhealthy')

        statuses = {item['model_id']: item['health_status'] for item in payload['services']}
        self.assertEqual(statuses['model_2'], 'disabled')
        self.assertEqual(statuses['model_3'], 'not_supported')

    def test_summary_overall_unhealthy(self):
        conn = _Conn(models=[_model(health_status='unhealthy')])
        payload = model_health_ops.summary(conn, {}, {})
        self.assertEqual(payload['overall_status'], 'unhealthy')
        self.assertEqual(payload['window_days'], 90)
        self.assertIsNone(payload['availability_percent'])

    def test_summary_unknown_without_monitored_models(self):
        conn = _Conn(models=[_model(enabled=0)])
        payload = model_health_ops.summary(conn, {}, {})
        self.assertEqual(payload['overall_status'], 'unknown')
        self.assertEqual(payload['monitored_service_count'], 0)


class CheckProjectionTests(SimpleTestCase):
    def test_projects_engine_result(self):
        payload = model_health_ops._project_check({
            'model_id': 'model_1', 'model_name': 'DeepSeek', 'model_code': 'deepseek-chat',
            'success': True, 'health_status': 'healthy', 'latency_ms': 88,
            'last_health_check_at': '2026-12-04T00:00:00+00:00',
            'error_code': None, 'message': 'ok',
            'sla': {'window_hours': 24, 'check_count': 5, 'success_count': 5,
                    'failure_count': 0, 'availability_percent': 100.0,
                    'avg_latency_ms': 90},
        })
        self.assertTrue(payload['success'])
        self.assertEqual(payload['latency_ms'], 88)
        self.assertEqual(payload['sla_check_count'], 5)
        self.assertEqual(payload['sla_availability_percent'], 100.0)

    def test_projection_defaults_on_empty(self):
        payload = model_health_ops._project_check(None)
        self.assertEqual(payload['health_status'], 'unknown')
        self.assertEqual(payload['sla_window_hours'], 24)
        self.assertEqual(payload['error_code'], '')

    def test_check_all_projects_counts(self):
        with mock.patch(
            'netops.engine.ai.services.model_health.run_scheduled_model_health_checks',
            new=mock.MagicMock(),
        ), mock.patch(
            'netops.knowledge.ai_analysis_ops._run_async',
            return_value={'checked': 3, 'healthy': 2, 'unhealthy': 1, 'skipped': 0},
        ):
            payload = model_health_ops.check_all({})
        self.assertEqual(payload, {'checked': 3, 'healthy': 2, 'unhealthy': 1, 'skipped': 0})

    def test_check_model_uses_engine_probe(self):
        engine_result = {
            'model_id': 'model_1', 'model_name': 'DeepSeek', 'model_code': 'deepseek-chat',
            'success': False, 'health_status': 'unhealthy', 'latency_ms': 0,
            'last_health_check_at': None, 'error_code': 'AI_PROVIDER_DISABLED',
            'message': 'provider is disabled', 'sla': {},
        }
        with mock.patch(
            'netops.engine.ai.services.model_health.check_model_health',
            new=mock.MagicMock(),
        ) as probe, mock.patch(
            'netops.knowledge.ai_analysis_ops._run_async', return_value=engine_result,
        ):
            payload = model_health_ops.check_model('model_1', {'id': 'u1'})
        self.assertEqual(probe.call_args.kwargs['user_id'], 'u1')
        self.assertEqual(payload['error_code'], 'AI_PROVIDER_DISABLED')


class ViewTests(SimpleTestCase):
    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def _actor(self, cls):
        return mock.patch.object(cls, 'netops_user', return_value={'username': 'alice'})

    def test_summary_view(self):
        request = _request(query_params={'window_days': '30'})
        payload = {'window_days': 30, 'services': []}
        with mock.patch.object(
            model_health_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch.object(model_health_ops, 'summary', return_value=payload) as summary:
            with self._actor(AiModelHealthSummaryView):
                response = self._view(AiModelHealthSummaryView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(summary.call_args.args[2], {'window_days': '30'})

    def test_summary_validation_maps_400(self):
        request = _request(query_params={'window_days': '3'})
        with mock.patch.object(
            model_health_views, 'engine_connection', lambda: _connection(_Conn()),
        ):
            with self._actor(AiModelHealthSummaryView):
                with self.assertRaisesMessage(ValidationError, 'window_days'):
                    self._view(AiModelHealthSummaryView, request).get(request)

    def test_check_all_disabled(self):
        request = _request('POST')
        with mock.patch.object(model_health_views, 'ai_enabled', return_value=False):
            with self._actor(AiModelHealthCheckAllView):
                with self.assertRaises(PermissionDenied):
                    self._view(AiModelHealthCheckAllView, request).post(request)

    def test_check_all_mirrors(self):
        request = _request('POST')
        result = {'checked': 2, 'healthy': 2, 'unhealthy': 0, 'skipped': 0}
        with mock.patch.object(model_health_views, 'ai_enabled', return_value=True):
            with mock.patch.object(model_health_ops, 'check_all', return_value=result):
                with mock.patch.object(model_health_views, 'mirror_event') as mirror:
                    with self._actor(AiModelHealthCheckAllView):
                        response = self._view(AiModelHealthCheckAllView, request).post(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.model_health.check_all')

    def test_check_missing_model_maps_404(self):
        request = _request('POST')
        result = {'model_id': 'missing', 'error_code': 'AI_MODEL_NOT_FOUND'}
        with mock.patch.object(model_health_views, 'ai_enabled', return_value=True):
            with mock.patch.object(model_health_ops, 'check_model', return_value=result):
                with self._actor(AiModelHealthCheckView):
                    with self.assertRaises(NotFound):
                        self._view(AiModelHealthCheckView, request).post(
                            request, model_id='missing',
                        )

    def test_check_success_mirrors(self):
        request = _request('POST')
        result = {
            'model_id': 'model_1', 'model_name': 'DeepSeek', 'success': True,
            'health_status': 'healthy', 'latency_ms': 66, 'error_code': '',
        }
        with mock.patch.object(model_health_views, 'ai_enabled', return_value=True):
            with mock.patch.object(model_health_ops, 'check_model', return_value=result) as check:
                with mock.patch.object(model_health_views, 'mirror_event') as mirror:
                    with self._actor(AiModelHealthCheckView):
                        response = self._view(AiModelHealthCheckView, request).post(
                            request, model_id='model_1',
                        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(check.call_args.args[0], 'model_1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.model_health.check')
