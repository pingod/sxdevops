"""AI 用量总览与预算接口的单元测试（不访问真实数据库与模型）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.knowledge import usage_overview_ops
from netops.knowledge.usage_overview_views import AIUsageSummaryView


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, totals=None, statuses=None, scenes=None, daily=None, providers=None):
        self.totals = totals
        self.statuses = list(statuses or [])
        self.scenes = list(scenes or [])
        self.daily = daily
        self.providers = list(providers or [])
        self.queries = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.queries.append((text, tuple(params)))
        if 'FROM ai_request_log' in text and 'AVG(latency_ms)' in text:
            return _Result([self.totals] if self.totals else [])
        if 'SELECT status AS key' in text:
            return _Result(self.statuses)
        if 'SELECT scene AS key' in text:
            return _Result(self.scenes)
        if 'FROM ai_usage_daily WHERE date' in text:
            return _Result([self.daily] if self.daily else [])
        if 'FROM ai_usage_daily u' in text:
            return _Result(self.providers)
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _request():
    return SimpleNamespace(
        method='GET',
        data={},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _provider(**overrides):
    payload = {
        'provider_id': 'prov_1', 'provider_name': 'DeepSeek',
        'model_id': 'model_1', 'model_name': 'DeepSeek Chat', 'model_code': 'deepseek-chat',
        'requests': 10, 'success_count': 9, 'error_count': 1,
        'input_tokens': 800, 'output_tokens': 300,
        'estimated_cost': 0.5, 'avg_latency_ms': 910.456,
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_route_reverse(self):
        self.assertEqual(
            reverse('netops-ai-usage-summary'), '/api/netops/ai/usage/summary/',
        )

    def test_permission(self):
        self.assertEqual(AIUsageSummaryView.required_permissions, ('aiops.chat.view',))


class OverviewTests(SimpleTestCase):
    def _conn(self):
        return _Conn(
            totals={
                'request_count': 12, 'input_tokens': 1000,
                'output_tokens': 400, 'avg_latency_ms': 850.456,
            },
            statuses=[{'key': 'success', 'value': 10}, {'key': 'error', 'value': 2}],
            scenes=[{'key': 'chat', 'value': 8}, {'key': 'config', 'value': 4}],
            daily={'cost': 0.75},
            providers=[
                _provider(),
                _provider(
                    provider_id='prov_2', provider_name=None,
                    model_id='model_2', model_name=None, model_code=None,
                    requests=0, success_count=0, error_count=0,
                    estimated_cost=0.0, avg_latency_ms=0,
                ),
            ],
        )

    def test_overview_aggregates(self):
        conn = self._conn()
        with mock.patch.object(usage_overview_ops, '_budget', return_value=1.0):
            payload = usage_overview_ops.overview(conn)
        self.assertEqual(payload['total_requests'], 12)
        self.assertEqual(payload['total_tokens'], 1400)
        self.assertEqual(payload['avg_latency_ms'], 850.46)
        self.assertEqual(payload['status_breakdown'], {'success': 10, 'error': 2})
        self.assertEqual(payload['scene_breakdown'], {'chat': 8, 'config': 4})
        self.assertEqual(payload['daily_estimated_cost_usd'], 0.75)
        self.assertEqual(payload['estimated_cost_usd'], 0.5)
        self.assertEqual(payload['budget_usd'], 1.0)
        self.assertEqual(payload['budget_percent'], 75.0)
        self.assertFalse(payload['budget_alert'])

        first = payload['providers'][0]
        self.assertEqual(first['error_rate'], 0.1)
        self.assertEqual(first['avg_latency_ms'], 910.46)
        self.assertEqual(first['estimated_cost_usd'], 0.5)
        second = payload['providers'][1]
        self.assertEqual(second['provider_name'], 'prov_2')
        self.assertEqual(second['model_name'], 'model_2')
        self.assertEqual(second['error_rate'], 0.0)

        breakdown_sql, params = conn.queries[-1]
        self.assertIn('LIMIT ?', breakdown_sql)
        self.assertEqual(params, (usage_overview_ops.MAX_PROVIDERS,))

    def test_budget_alert_at_threshold(self):
        with mock.patch.object(usage_overview_ops, '_budget', return_value=0.9):
            payload = usage_overview_ops.overview(self._conn())
        self.assertEqual(payload['budget_percent'], 83.33)
        self.assertTrue(payload['budget_alert'])

    def test_zero_budget_disables_alert(self):
        with mock.patch.object(usage_overview_ops, '_budget', return_value=0.0):
            payload = usage_overview_ops.overview(self._conn())
        self.assertEqual(payload['budget_percent'], 0.0)
        self.assertFalse(payload['budget_alert'])

    def test_empty_database(self):
        with mock.patch.object(usage_overview_ops, '_budget', return_value=0.0):
            payload = usage_overview_ops.overview(_Conn())
        self.assertEqual(payload['total_requests'], 0)
        self.assertEqual(payload['total_tokens'], 0)
        self.assertEqual(payload['providers'], [])
        self.assertEqual(payload['status_breakdown'], {})

    def test_budget_read_failure_falls_back_to_zero(self):
        with mock.patch(
            'netops.engine.core.config.settings',
            SimpleNamespace(AI_DAILY_BUDGET_USD='not-a-number'),
        ):
            self.assertEqual(usage_overview_ops._budget(), 0.0)


class ViewTests(SimpleTestCase):
    def _view(self):
        view = AIUsageSummaryView()
        view.request = _request()
        return view

    def test_get_returns_overview(self):
        request = _request()
        with mock.patch.object(
            usage_overview_ops, 'overview', return_value={'total_requests': 3},
        ), mock.patch(
            'netops.knowledge.usage_overview_views.engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch.object(AIUsageSummaryView, 'netops_user', return_value={}):
            response = self._view().get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total_requests'], 3)

    def test_engine_error_maps_502(self):
        request = _request()
        with mock.patch.object(
            usage_overview_ops, 'overview', side_effect=RuntimeError('boom'),
        ), mock.patch(
            'netops.knowledge.usage_overview_views.engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch.object(AIUsageSummaryView, 'netops_user', return_value={}):
            with self.assertRaises(NetopsEngineError) as ctx:
                self._view().get(request)
        self.assertEqual(ctx.exception.status_code, 502)
