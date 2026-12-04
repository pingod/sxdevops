"""AI 语义嵌入状态接口的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import model_views
from netops.knowledge import semantic_embedding_ops as ops
from netops.knowledge.model_views import AiSemanticEmbeddingStatusView


class _Cursor:
    def __init__(self, many=None, one=None):
        self.many = many
        self.one = one

    def fetchall(self):
        return self.many or []

    def fetchone(self):
        return self.one


class _Conn:
    def __init__(self, results):
        self.results = list(results)
        self.queries = []

    def execute(self, sql, args=()):
        self.queries.append((' '.join(sql.split()), tuple(args)))
        return self.results.pop(0)


def _request():
    return SimpleNamespace(
        method='GET', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _manager(conn=None):
    manager = mock.MagicMock()
    manager.__enter__.return_value = conn or _Conn([])
    manager.__exit__.return_value = False
    return manager


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-semantic-embedding-status'),
            '/api/netops/ai/models/semantic-embedding/status/',
        )

    def test_requires_config_view(self):
        self.assertEqual(
            AiSemanticEmbeddingStatusView.required_permissions,
            ('aiops.config.view',),
        )


class EngineProjectionTests(SimpleTestCase):
    def test_whitelists_fields_and_drops_secrets(self):
        engine = ops._engine({
            'provider': 'sidecar', 'model_id': 'bge-m3', 'dimensions': 1024,
            'version': 'v2', 'contract_verified': 1, 'cooling_down': 0,
            'status': 'ready', 'last_error': 'https://internal.example',
            'endpoint': 'https://internal.example/embeddings', 'api_key': 'x',
        })
        self.assertEqual(engine['provider'], 'sidecar')
        self.assertEqual(engine['model'], 'bge-m3')
        self.assertEqual(engine['dimensions'], 1024)
        self.assertTrue(engine['contract_verified'])
        self.assertFalse(engine['cooling_down'])
        self.assertNotIn('last_error', engine)
        self.assertNotIn('endpoint', engine)
        self.assertNotIn('api_key', engine)

    def test_missing_engine_state_defaults(self):
        engine = ops._engine(None)
        self.assertEqual(engine['status'], 'unknown')
        self.assertEqual(engine['model'], '')
        self.assertEqual(engine['dimensions'], 0)


class EmbeddingStatusTests(SimpleTestCase):
    def _conn(self, has_column, models, stats):
        return _Conn([
            _Cursor(one={'column_name': 'embedding_v2'} if has_column else None),
            _Cursor(many=models),
            _Cursor(one=stats),
        ])

    def test_projects_models_and_coverage(self):
        conn = self._conn(
            True,
            [
                {'id': 'm1', 'name': 'BGE-M3', 'model_code': 'bge-m3',
                 'provider_name': 'Local', 'enabled': 1, 'provider_enabled': 1},
                {'id': 'm2', 'name': 'BGE-Large', 'model_code': 'bge-large',
                 'provider_name': 'Local', 'enabled': 1, 'provider_enabled': 0},
            ],
            {'total': 4, 'semantic_v2': 2, 'local_v1': 3},
        )
        with mock.patch.object(
            ops, 'semantic_embedding_status',
            return_value={'provider': 'db_openai_compatible', 'status': 'ready',
                          'model': 'bge-m3', 'dimensions': 1024},
        ):
            payload = ops.embedding_status(conn)
        self.assertEqual(payload['engine']['status'], 'ready')
        self.assertEqual(len(payload['configured_models']), 2)
        self.assertTrue(payload['configured_models'][0]['enabled'])
        self.assertFalse(payload['configured_models'][1]['enabled'])
        self.assertEqual(payload['chunk_stats']['total_chunks'], 4)
        self.assertEqual(payload['chunk_stats']['semantic_v2_chunks'], 2)
        self.assertEqual(payload['chunk_stats']['semantic_coverage_percent'], 50.0)
        self.assertTrue(payload['chunk_stats']['semantic_column_present'])
        stats_sql = conn.queries[2][0]
        self.assertIn('embedding_v2 IS NOT NULL', stats_sql)
        self.assertEqual(conn.queries[1][1], (ops.MAX_EMBEDDING_MODELS,))
        self.assertNotIn('api_key', str(payload))

    def test_missing_semantic_column_reports_zero(self):
        conn = self._conn(False, [], {'total': 5, 'semantic_v2': 0, 'local_v1': 5})
        with mock.patch.object(
            ops, 'semantic_embedding_status',
            return_value={'provider': 'none', 'status': 'disabled'},
        ):
            payload = ops.embedding_status(conn)
        stats = payload['chunk_stats']
        self.assertFalse(stats['semantic_column_present'])
        self.assertEqual(stats['semantic_v2_chunks'], 0)
        self.assertEqual(stats['semantic_coverage_percent'], 0.0)
        self.assertIn('0 AS semantic_v2', conn.queries[2][0])

    def test_empty_chunks_do_not_divide_by_zero(self):
        conn = self._conn(True, [], {'total': 0, 'semantic_v2': 0, 'local_v1': 0})
        with mock.patch.object(ops, 'semantic_embedding_status', return_value={}):
            payload = ops.embedding_status(conn)
        self.assertEqual(payload['chunk_stats']['semantic_coverage_percent'], 0.0)


class ViewTests(SimpleTestCase):
    def test_returns_payload(self):
        request = _request()
        payload = {'engine': {}, 'configured_models': [], 'chunk_stats': {}}
        with mock.patch.object(
            AiSemanticEmbeddingStatusView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=_manager(),
        ), mock.patch.object(
            ops, 'embedding_status', return_value=payload,
        ) as embedding_status:
            view = AiSemanticEmbeddingStatusView()
            view.request = request
            response = view.get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(embedding_status.call_count, 1)

    def test_maps_engine_error(self):
        request = _request()
        with mock.patch.object(
            AiSemanticEmbeddingStatusView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=_manager(),
        ), mock.patch.object(
            ops, 'embedding_status', side_effect=ValueError('查询失败。'),
        ):
            view = AiSemanticEmbeddingStatusView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, '查询失败'):
                view.get(request)
