"""AI 模型目录只读接口的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import model_catalog_ops as ops
from netops.knowledge import model_views
from netops.knowledge.model_views import AiModelDeletePreviewView, AiModelListView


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


def _row(**overrides):
    values = {
        'id': 'm1', 'provider_id': 'p1', 'name': 'GPT-4o', 'model_code': 'gpt-4o',
        'model_type': 'chat', 'thinking_supported': 0, 'tool_call_supported': 1,
        'json_supported': 1, 'stream_supported': 1, 'context_length': 131072,
        'max_output_tokens': 16384, 'default_temperature': 0.7,
        'default_max_tokens': 4096, 'enabled': 1, 'is_default': 0, 'priority': 10,
        'cost_input_per_1k': 0.01, 'cost_output_per_1k': 0.03,
        'health_status': 'healthy', 'last_latency_ms': 120,
        'last_success_at': '2026-12-04T00:00:00+00:00', 'last_error_code': '',
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'api_key': 'redacted-api-key', 'base_url': 'https://internal.example',
    }
    values.update(overrides)
    return tuple(values[column] for column in ops.MODEL_COLUMNS)


def _request():
    return SimpleNamespace(
        method='GET', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(reverse('netops-ai-models'), '/api/netops/ai/models/')

    def test_requires_config_view(self):
        self.assertEqual(
            AiModelListView.required_permissions, ('aiops.config.view',),
        )


class FilterTests(SimpleTestCase):
    def test_filters_normalize(self):
        filters = ops.normalize_filters({
            'provider_id': ' p1 ', 'model_type': ' Chat ', 'search': ' gpt ',
            'enabled': 'false', 'page': '2', 'page_size': '100',
        })
        self.assertEqual(filters['provider_id'], 'p1')
        self.assertEqual(filters['model_type'], 'chat')
        self.assertEqual(filters['search'], 'gpt')
        self.assertFalse(filters['enabled'])
        self.assertEqual((filters['page'], filters['page_size']), (2, 100))

    def test_invalid_values_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'page_size 必须在 1–200'):
            ops.normalize_filters({'page_size': '201'})
        with self.assertRaisesMessage(ValueError, 'enabled 必须是布尔值'):
            ops.normalize_filters({'enabled': 'maybe'})
        with self.assertRaisesMessage(ValueError, 'page 必须是整数'):
            ops.normalize_filters({'page': 'x'})


class ListModelsTests(SimpleTestCase):
    def test_no_acl_makes_all_models_visible(self):
        conn = _Conn([_Cursor([_row(), _row(id='m2', name='BGE')]), _Cursor([])])
        payload = ops.list_models(conn, {'username': 'alice'}, {})
        self.assertEqual(payload['total'], 2)
        self.assertEqual([item['id'] for item in payload['items']], ['m1', 'm2'])
        self.assertEqual(conn.queries[1][1], ('tenant-default',))

    def test_acl_limits_visibility_and_drops_secrets(self):
        first = dict(zip(ops.MODEL_COLUMNS, _row()))
        first.update({
            'api_key': 'redacted-api-key', 'base_url': 'https://internal.example',
            'tenant_id': 'tenant-a',
        })
        conn = _Conn([
            _Cursor([first, _row(id='m2')]),
            _Cursor([
                ('m1', 'role', 'ops', 1),
                ('m2', 'role', 'ops', 0),
            ]),
        ])
        payload = ops.list_models(
            conn, {'username': 'alice', 'role': 'ops', 'tenant_id': 'tenant-a'}, {},
        )
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['id'], 'm1')
        self.assertNotIn('api_key', item)
        self.assertNotIn('base_url', item)
        self.assertNotIn('tenant_id', item)
        self.assertEqual(item['context_length'], 131072)
        self.assertTrue(item['tool_call_supported'])
        self.assertEqual(item['cost_output_per_1k'], 0.03)

    def test_acl_without_matching_role_hides_all(self):
        conn = _Conn([
            _Cursor([_row()]),
            _Cursor([('m1', 'role', 'admin', 1)]),
        ])
        payload = ops.list_models(conn, {'username': 'alice', 'role': 'ops'}, {})
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['items'], [])

    def test_filters_and_pagination_build_query(self):
        conn = _Conn([
            _Cursor([_row(), _row(id='m2'), _row(id='m3')]),
            _Cursor([]),
        ])
        payload = ops.list_models(
            conn, {}, {'provider_id': 'p1', 'model_type': 'Chat', 'enabled': '1',
                       'search': ' GPT ', 'page': '2', 'page_size': '2'},
        )
        sql, args = conn.queries[0]
        self.assertIn('WHERE provider_id = ?', sql)
        self.assertEqual(
            args, ('p1', 'chat', 1, '%gpt%', '%gpt%', '%gpt%'),
        )
        self.assertEqual(payload['total'], 3)
        self.assertEqual([item['id'] for item in payload['items']], ['m3'])
        self.assertEqual(payload['page'], 2)

    def test_invalid_filters_do_not_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'page_size 必须在 1–200'):
            ops.list_models(conn, {}, {'page_size': '999'})
        self.assertEqual(conn.queries, [])


class ViewTests(SimpleTestCase):
    def test_returns_payload(self):
        request = _request()
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 50}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'list_models', return_value=payload,
        ) as list_models:
            view = AiModelListView()
            view.request = request
            response = view.get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(list_models.call_args.args[2], {})

    def test_maps_validation_error(self):
        request = _request()
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'list_models', side_effect=ValueError('page_size 必须在 1–200 之间。'),
        ):
            view = AiModelListView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, 'page_size 必须在 1–200'):
                view.get(request)


class DeletePreviewTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-model-delete-preview', args=['m1']),
            '/api/netops/ai/models/m1/delete-preview/',
        )

    def test_requires_config_manage(self):
        self.assertEqual(
            AiModelDeletePreviewView.required_permissions, ('aiops.config.manage',),
        )

    def test_returns_dependencies(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1', 'name': 'GPT-4o', 'model_code': 'gpt-4o'}),
            _Cursor(many=[
                {'scene': 'chat', 'model_id': 'm1', 'fallback_model_id': 'm2'},
                {'scene': 'reasoning', 'model_id': 'm3', 'fallback_model_id': 'm1'},
            ]),
            _Cursor(one={'total': 3}),
        ])
        payload = ops.delete_preview(conn, 'm1')
        self.assertEqual(payload['model_id'], 'm1')
        self.assertEqual(payload['model_name'], 'GPT-4o')
        self.assertEqual(payload['route_count'], 2)
        self.assertEqual(payload['routes'][0]['scene'], 'chat')
        self.assertEqual(payload['message_count'], 3)
        self.assertFalse(payload['can_delete'])
        self.assertEqual(conn.queries[0][1], ('m1',))
        self.assertEqual(conn.queries[1][1], ('m1', 'm1'))
        self.assertNotIn('tenant_id', str(payload))

    def test_clean_model_can_delete(self):
        conn = _Conn([
            _Cursor(one=('m1', 'GPT-4o', 'gpt-4o')),
            _Cursor(many=[]),
            _Cursor(one={'total': 0}),
        ])
        payload = ops.delete_preview(conn, ' m1 ')
        self.assertTrue(payload['can_delete'])
        self.assertEqual(payload['routes'], [])
        self.assertEqual(payload['message_count'], 0)
        self.assertEqual(conn.queries[0][1], ('m1',))

    def test_missing_model_raises_lookup(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.delete_preview(conn, 'missing')
        self.assertEqual(len(conn.queries), 1)

    def test_blank_id_rejected_without_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'model_id 不能为空'):
            ops.delete_preview(conn, '  ')
        self.assertEqual(conn.queries, [])


class DeletePreviewViewTests(SimpleTestCase):
    def _manager(self):
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        return manager

    def test_returns_payload(self):
        request = _request()
        payload = {'model_id': 'm1', 'can_delete': True}
        with mock.patch.object(
            AiModelDeletePreviewView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(),
        ), mock.patch.object(
            ops, 'delete_preview', return_value=payload,
        ) as delete_preview:
            view = AiModelDeletePreviewView()
            view.request = request
            response = view.get(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(delete_preview.call_args.args[1], 'm1')

    def test_maps_lookup_error(self):
        request = _request()
        with mock.patch.object(
            AiModelDeletePreviewView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(),
        ), mock.patch.object(
            ops, 'delete_preview', side_effect=LookupError('模型不存在。'),
        ):
            view = AiModelDeletePreviewView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '模型不存在'):
                view.get(request, 'missing')
