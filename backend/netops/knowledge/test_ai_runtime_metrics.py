"""AI 运行时指标接口的单元测试（不访问真实数据库、模型或提供商）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.knowledge import metrics_ops
from netops.knowledge.metrics_views import AiRuntimeMetricsView


def _request():
    return SimpleNamespace(
        method='GET',
        data={},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _engine_snapshot(**overrides):
    payload = {
        'requests': {'started': 12, 'success': 10, 'error': 2},
        'by_scene': {
            'chat': {'requests': 8, 'avg_latency_ms': 1200.5, 'p95_latency_ms': 2400},
        },
        'providers': {
            'prov_1:model_1': {
                'requests': 10, 'success': 9, 'errors': 1, 'error_rate': 0.1,
                'avg_latency_ms': 900.25, 'p95_latency_ms': 1800,
                'input_tokens': 300, 'output_tokens': 120,
                'estimated_cost_usd': 0.012345,
                'secret_field': 'provider body',
            },
        },
        'limits': {'provider_limited': 1},
        'fallbacks': {'primary_failed': 2},
        'intent': {'config': 3},
        'retrieval': {
            'queries': 4, 'no_match': 1, 'no_match_rate': 0.25,
            'wrong_vendor': 0, 'version_conflict': 1, 'low_confidence': 2, 'errors': 0,
        },
        'clarification': {'asked': 1},
        'tools': {'read_only:success': 6},
        'agents': {'succeeded': 2},
        'cache': {'hits': 0, 'misses': 0},
        'jobs': {
            'events': {'enqueued': 3, 'succeeded': 2},
            'queues': {'import': {'queued': 2, 'failed': 0}},
        },
        'prompt': 'SECRET PROMPT',
        'provider_base_url': 'https://internal.example',
    }
    payload.update(overrides)
    return payload


def _observability():
    return {
        'observed_at': '2026-12-04T00:00:00+00:00',
        'sources': {'import': 'process_local', 'reindex': 'postgresql'},
        'queues': {
            'import': {'queued': 2, 'failed': 0, 'backlog': 2},
            'reindex': {'queued': 0, 'failed': 1, 'backlog': 0},
        },
        'alerts': [
            {'code': 'REINDEX_JOB_FAILURE', 'severity': 'error', 'kind': 'reindex',
             'value': 1, 'threshold': 1, 'message': 'job failed', 'detail': 'drop me'},
            'bad-alert',
        ],
        'alert_thresholds': {'backlog': 100, 'failed': 1, 'lease_anomalies': 1},
    }


def _database_snapshot():
    return {
        'backend': 'postgresql',
        'status': 'PASS',
        'read_only': True,
        'production_authority': 'postgresql',
        'relation_stats': {
            'status': 'PASS',
            'backend': 'postgresql',
            'read_only': True,
            'tables': [{
                'table': 'ai_document', 'status': 'PASS', 'live_rows': 120,
                'dead_rows': 2, 'total_bytes': 4096, 'index_bytes': 1024,
                'planner_estimated_rows': 118.0, 'dead_to_live_ratio': 0.0167,
                'vacuum_signal': None, 'sql': 'DROP SCHEMA public',
            }],
        },
        'cache': {
            'status': 'PASS', 'scope': 'allowlisted_knowledge_relations',
            'hits': 900, 'reads': 100, 'hit_rate': 0.9,
        },
        'slow_queries': {
            'status': 'PASS', 'extension': 'pg_stat_statements',
            'threshold_ms': 500.0, 'sample_size': 1, 'slow_query_count': 1,
            'max_active_ms': 0.0, 'query_text_included': False,
            'queries': [{
                'query_id': '123456', 'calls': 10, 'total_exec_ms': 1200.0,
                'mean_exec_ms': 120.0, 'rows': 5, 'shared_blks_hit': 8,
                'shared_blks_read': 1, 'query': 'SELECT secret FROM users',
            }],
        },
        'capacity': {
            'status': 'WARN', 'scope': 'current_database',
            'database_bytes': 1024, 'budget_bytes': 1000, 'usage_ratio': 0.85,
            'budget_source': 'DB-024', 'synthetic_rows_inserted': False,
            'connection_string': 'postgresql://secret',
        },
        'redaction': {
            'query_text': False, 'parameters': False, 'credentials': False,
            'tenant_ids': False, 'document_content': False,
        },
        'connection_string': 'postgresql://secret',
    }


class RouteTests(SimpleTestCase):
    def test_route_reverse(self):
        self.assertEqual(reverse('netops-ai-metrics'), '/api/netops/ai/metrics/')

    def test_permission(self):
        self.assertEqual(AiRuntimeMetricsView.required_permissions, ('aiops.chat.view',))


class ProjectionTests(SimpleTestCase):
    def test_empty_snapshot_is_zeroed(self):
        payload = metrics_ops.project({})
        self.assertEqual(payload['requests'], {})
        self.assertEqual(payload['by_scene'], {})
        self.assertEqual(payload['providers'], {})
        self.assertEqual(payload['retrieval'], {
            'queries': 0, 'no_match': 0, 'no_match_rate': 0.0, 'wrong_vendor': 0,
            'version_conflict': 0, 'low_confidence': 0, 'errors': 0,
        })
        self.assertEqual(payload['cache'], {'hits': 0, 'misses': 0})
        self.assertEqual(payload['jobs'], {'events': {}, 'queues': {}})
        self.assertEqual(payload['database']['status'], 'UNAVAILABLE')
        self.assertIn('generated_at', payload)

    def test_projection_drops_unknown_fields(self):
        payload = metrics_ops.project(_engine_snapshot())
        self.assertNotIn('prompt', payload)
        self.assertNotIn('provider_base_url', payload)
        provider = payload['providers']['prov_1:model_1']
        self.assertEqual(provider['requests'], 10)
        self.assertEqual(provider['error_rate'], 0.1)
        self.assertEqual(provider['avg_latency_ms'], 900.25)
        self.assertEqual(provider['estimated_cost_usd'], 0.012345)
        self.assertNotIn('secret_field', provider)
        self.assertEqual(payload['by_scene']['chat']['p95_latency_ms'], 2400)
        self.assertEqual(payload['retrieval']['no_match_rate'], 0.25)

    def test_projection_truncates_long_keys(self):
        payload = metrics_ops.project({'requests': {'x' * 300: 1}})
        self.assertEqual(len(list(payload['requests'])[0]), metrics_ops.MAX_KEY_LENGTH)

    def test_database_projection_keeps_aggregates_and_drops_text(self):
        payload = metrics_ops._database(_database_snapshot())
        self.assertEqual(payload['status'], 'PASS')
        self.assertTrue(payload['read_only'])
        self.assertEqual(payload['relation_stats']['tables'][0]['live_rows'], 120)
        self.assertNotIn('sql', payload['relation_stats']['tables'][0])
        self.assertEqual(payload['cache']['hit_rate'], 0.9)
        self.assertEqual(payload['slow_queries']['queries'][0]['mean_exec_ms'], 120.0)
        self.assertNotIn('query', payload['slow_queries']['queries'][0])
        self.assertFalse(payload['slow_queries']['query_text_included'])
        self.assertEqual(payload['capacity']['usage_ratio'], 0.85)
        self.assertNotIn('connection_string', payload['capacity'])
        self.assertNotIn('connection_string', payload)
        self.assertEqual(
            payload['redaction'],
            {field: False for field in metrics_ops.DB_REDACTION_FIELDS},
        )

    def test_observability_projection(self):
        payload = metrics_ops._observability(_observability())
        self.assertEqual(payload['sources']['import'], 'process_local')
        self.assertEqual(payload['queues']['import']['backlog'], 2)
        self.assertEqual(len(payload['alerts']), 1)
        self.assertEqual(payload['alerts'][0]['code'], 'REINDEX_JOB_FAILURE')
        self.assertNotIn('detail', payload['alerts'][0])
        self.assertEqual(payload['alert_thresholds']['backlog'], 100)


class SnapshotTests(SimpleTestCase):
    def test_snapshot_merges_jobs_observability(self):
        with mock.patch(
            'netops.engine.ai.services.metrics.ai_metrics',
            SimpleNamespace(snapshot=lambda: _engine_snapshot()),
        ), mock.patch(
            'netops.engine.ai.services.job_observability.snapshot',
            return_value=_observability(),
        ), mock.patch(
            'netops.engine.ai.services.database_observability.snapshot',
            return_value=_database_snapshot(),
        ):
            payload = metrics_ops.snapshot()
        self.assertEqual(payload['jobs']['events']['enqueued'], 3)
        self.assertIn('observability', payload['jobs'])
        self.assertEqual(
            payload['jobs']['observability']['alerts'][0]['severity'], 'error',
        )
        self.assertEqual(payload['database']['status'], 'PASS')
        self.assertEqual(payload['database']['capacity']['status'], 'WARN')


class ViewTests(SimpleTestCase):
    def _view(self):
        view = AiRuntimeMetricsView()
        view.request = _request()
        return view

    def test_get_returns_snapshot(self):
        request = _request()
        with mock.patch.object(
            metrics_ops, 'snapshot', return_value={'requests': {'started': 1}},
        ), mock.patch.object(AiRuntimeMetricsView, 'netops_user', return_value={}):
            response = self._view().get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['requests']['started'], 1)

    def test_engine_error_maps_502(self):
        request = _request()
        with mock.patch.object(metrics_ops, 'snapshot', side_effect=RuntimeError('boom')), \
                mock.patch.object(AiRuntimeMetricsView, 'netops_user', return_value={}):
            with self.assertRaises(NetopsEngineError) as ctx:
                self._view().get(request)
        self.assertEqual(ctx.exception.status_code, 502)
