"""AI 场景模型路由接口的单元测试（不访问 nexora 数据库与模型）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import model_route_ops, model_route_views
from netops.knowledge.model_route_views import (
    AiModelRouteDetailView,
    AiModelRouteListView,
    AiModelRouteOptionsView,
)


class _Result:
    def __init__(self, rows=None, rowcount=0):
        self.rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, routes=None, models=None, scenes=None, existing=None,
                 route_lookup=None, model_enabled=None, delete_rowcount=1):
        self.routes = list(routes or [])
        self.models = list(models or [])
        self.scenes = list(scenes or [])
        self.existing = existing
        self.route_lookup = route_lookup
        self.model_enabled = model_enabled if model_enabled is not None else {}
        self.delete_rowcount = delete_rowcount
        self.queries = []
        self.writes = []
        self.committed = False

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.queries.append((text, tuple(params)))
        if 'FROM ai_model_route r' in text and 'WHERE r.scene = ?' in text:
            return _Result([self.route_lookup] if self.route_lookup else [])
        if 'FROM ai_model_route r' in text:
            return _Result(self.routes)
        if 'SELECT DISTINCT scene FROM ai_model_route' in text:
            return _Result(self.scenes)
        if 'FROM ai_model m LEFT JOIN ai_provider' in text:
            return _Result(self.models)
        if text.startswith('SELECT id, enabled FROM ai_model'):
            model_id = params[0]
            if model_id in self.model_enabled:
                return _Result([{'id': model_id, 'enabled': self.model_enabled[model_id]}])
            return _Result()
        if text.startswith('SELECT id FROM ai_model_route WHERE scene'):
            return _Result([self.existing] if self.existing else [])
        if text.startswith('UPDATE ai_model_route'):
            self.writes.append(('update', tuple(params)))
            return _Result()
        if text.startswith('INSERT INTO ai_model_route'):
            self.writes.append(('insert', tuple(params)))
            return _Result()
        if text.startswith('DELETE FROM ai_model_route'):
            return _Result(rowcount=self.delete_rowcount)
        return _Result()

    def commit(self):
        self.committed = True


@contextmanager
def _connection(conn):
    yield conn


def _request(method='GET', data=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _route(**overrides):
    payload = {
        'id': 'route_abc123', 'scene': 'chat', 'model_id': 'model_1',
        'model_code': 'deepseek-chat', 'model_name': 'DeepSeek Chat',
        'fallback_model_id': 'model_2', 'fallback_model_code': 'qwen-plus',
        'fallback_model_name': 'Qwen Plus', 'enabled': 1, 'priority': 20,
        'data_classification': 'INTERNAL',
        'created_at': '2026-12-01T00:00:00+00:00',
        'updated_at': '2026-12-04T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(reverse('netops-ai-model-route-list'), '/api/netops/ai/model-routes/')
        self.assertEqual(
            reverse('netops-ai-model-route-options'), '/api/netops/ai/model-routes/options/',
        )
        self.assertEqual(
            reverse('netops-ai-model-route-detail', kwargs={'scene': 'chat'}),
            '/api/netops/ai/model-routes/chat/',
        )

    def test_permissions(self):
        self.assertEqual(AiModelRouteListView.required_permissions, ('aiops.config.view',))
        self.assertEqual(
            AiModelRouteListView.required_write_permissions, ('aiops.config.manage',),
        )
        self.assertEqual(
            AiModelRouteOptionsView.required_permissions, ('aiops.config.view',),
        )
        self.assertEqual(
            AiModelRouteDetailView.required_permissions, ('aiops.config.manage',),
        )


class ValidationTests(SimpleTestCase):
    def test_scene_normalization(self):
        self.assertEqual(model_route_ops.normalize_scene(' Chat '), 'chat')
        self.assertEqual(model_route_ops.normalize_scene('config-diff'), 'config-diff')
        for value in ('', 'has space', 'UPPER?'):
            with self.assertRaises(ValueError):
                model_route_ops.normalize_scene(value)
        with self.assertRaisesMessage(ValueError, '不能超过 64'):
            model_route_ops.normalize_scene('a' * 65)

    def test_priority_and_classification(self):
        self.assertEqual(model_route_ops._priority(''), 10)
        self.assertEqual(model_route_ops._priority('100'), 100)
        with self.assertRaisesMessage(ValueError, 'priority 必须在 1 到 100 之间'):
            model_route_ops._priority('0')
        with self.assertRaisesMessage(ValueError, 'priority 必须是整数'):
            model_route_ops._priority(True)
        self.assertEqual(model_route_ops.normalize_classification(''), 'PUBLIC')
        self.assertEqual(model_route_ops.normalize_classification('internal'), 'INTERNAL')
        with self.assertRaisesMessage(ValueError, '仅支持 PUBLIC'):
            model_route_ops.normalize_classification('SECRET')

    def test_bool(self):
        self.assertTrue(model_route_ops._bool('true'))
        self.assertFalse(model_route_ops._bool('0'))
        with self.assertRaisesMessage(ValueError, 'enabled 必须是布尔值'):
            model_route_ops._bool('maybe')


class ListTests(SimpleTestCase):
    def test_list_projects_joined_models(self):
        payload = model_route_ops.list_routes(_Conn(routes=[_route()]))
        item = payload['items'][0]
        self.assertEqual(payload['total'], 1)
        self.assertEqual(item['model_code'], 'deepseek-chat')
        self.assertEqual(item['fallback_model_name'], 'Qwen Plus')
        self.assertTrue(item['enabled'])
        self.assertEqual(item['priority'], 20)

    def test_options_merge_scenes_and_models(self):
        conn = _Conn(
            models=[{
                'id': 'model_1', 'name': 'DeepSeek', 'model_code': 'deepseek-chat',
                'display_name': 'DeepSeek Chat', 'model_type': 'chat', 'enabled': 1,
                'provider_name': 'DeepSeek', 'provider_type': 'deepseek',
            }],
            scenes=[{'scene': 'custom_scene'}],
        )
        payload = model_route_ops.route_options(conn)
        self.assertIn('chat', payload['scenes'])
        self.assertIn('custom_scene', payload['scenes'])
        self.assertEqual(payload['models'][0]['code'], 'deepseek-chat')
        self.assertTrue(payload['models'][0]['enabled'])
        self.assertEqual(payload['classifications'], ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL'])


class UpsertTests(SimpleTestCase):
    def test_insert_route(self):
        conn = _Conn(model_enabled={'model_1': 1, 'model_2': 1})
        route = model_route_ops.upsert_route(conn, {}, {
            'scene': 'Chat', 'model_id': 'model_1', 'fallback_model_id': 'model_2',
            'priority': '30', 'data_classification': 'internal', 'enabled': 'true',
        })
        kind, params = conn.writes[0]
        self.assertEqual(kind, 'insert')
        self.assertEqual(params[1], 'chat')
        self.assertEqual(params[2], 'model_1')
        self.assertEqual(params[3], 'model_2')
        self.assertEqual(params[4], 1)
        self.assertEqual(params[5], 30)
        self.assertEqual(params[6], 'INTERNAL')
        self.assertEqual(route['scene'], 'chat')
        self.assertEqual(route['priority'], 30)

    def test_update_existing_route(self):
        conn = _Conn(
            existing={'id': 'route_old'}, model_enabled={'model_1': 1},
        )
        model_route_ops.upsert_route(conn, {}, {
            'scene': 'chat', 'model_id': 'model_1', 'enabled': False,
        })
        kind, params = conn.writes[0]
        self.assertEqual(kind, 'update')
        self.assertEqual(params[0], 'model_1')
        self.assertEqual(params[2], 0)
        self.assertEqual(params[-1], 'chat')

    def test_primary_must_be_enabled(self):
        conn = _Conn(model_enabled={'model_1': 0})
        with self.assertRaisesMessage(ValueError, '主模型 不存在或未启用'):
            model_route_ops.upsert_route(conn, {}, {'scene': 'chat', 'model_id': 'model_1'})
        self.assertEqual(conn.writes, [])

    def test_fallback_validation(self):
        conn = _Conn(model_enabled={'model_1': 1})
        with self.assertRaisesMessage(ValueError, '不能与主模型相同'):
            model_route_ops.upsert_route(conn, {}, {
                'scene': 'chat', 'model_id': 'model_1', 'fallback_model_id': 'model_1',
            })
        with self.assertRaisesMessage(ValueError, '回退模型 不存在或未启用'):
            model_route_ops.upsert_route(conn, {}, {
                'scene': 'chat', 'model_id': 'model_1', 'fallback_model_id': 'model_2',
            })
        self.assertEqual(conn.writes, [])


class DeleteTests(SimpleTestCase):
    def test_delete_success(self):
        payload = model_route_ops.delete_route(_Conn(delete_rowcount=1), 'Chat')
        self.assertEqual(payload, {'scene': 'chat', 'status': 'deleted'})

    def test_delete_missing(self):
        with self.assertRaisesMessage(LookupError, '场景路由不存在'):
            model_route_ops.delete_route(_Conn(delete_rowcount=0), 'chat')


class ViewTests(SimpleTestCase):
    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def _actor(self, cls):
        return mock.patch.object(cls, 'netops_user', return_value={'username': 'alice'})

    def test_list_and_options(self):
        request = _request()
        with mock.patch.object(model_route_views, 'engine_connection', lambda: _connection(_Conn())):
            with mock.patch.object(model_route_ops, 'list_routes', return_value={'items': [], 'total': 0}):
                response = self._view(AiModelRouteListView, request).get(request)
            with mock.patch.object(model_route_ops, 'route_options', return_value={'scenes': []}):
                options = self._view(AiModelRouteOptionsView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(options.status_code, 200)

    def test_upsert_commits_and_mirrors(self):
        request = _request('POST', {'scene': 'chat', 'model_id': 'model_1'})
        conn = _Conn()
        route = {'id': 'route_1', 'scene': 'chat', 'model_code': 'deepseek-chat', 'enabled': True}
        with mock.patch.object(model_route_views, 'engine_connection', lambda: _connection(conn)):
            with mock.patch.object(model_route_ops, 'upsert_route', return_value=route):
                with mock.patch.object(model_route_views, 'mirror_event') as mirror:
                    with self._actor(AiModelRouteListView):
                        response = self._view(AiModelRouteListView, request).post(request)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(conn.committed)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.model_route.upsert')

    def test_upsert_validation_maps_400(self):
        request = _request('POST', {})
        with mock.patch.object(model_route_views, 'engine_connection', lambda: _connection(_Conn())):
            with mock.patch.object(
                model_route_ops, 'upsert_route', side_effect=ValueError('scene 不能为空。'),
            ):
                with self._actor(AiModelRouteListView):
                    with self.assertRaisesMessage(ValidationError, 'scene 不能为空'):
                        self._view(AiModelRouteListView, request).post(request)

    def test_delete_maps_404(self):
        request = _request('DELETE')
        with mock.patch.object(model_route_views, 'engine_connection', lambda: _connection(_Conn())):
            with mock.patch.object(
                model_route_ops, 'delete_route', side_effect=LookupError('场景路由不存在。'),
            ):
                with self._actor(AiModelRouteDetailView):
                    with self.assertRaises(NotFound):
                        self._view(AiModelRouteDetailView, request).delete(
                            request, scene='chat',
                        )

    def test_delete_commits_and_mirrors(self):
        request = _request('DELETE')
        conn = _Conn()
        with mock.patch.object(model_route_views, 'engine_connection', lambda: _connection(conn)):
            with mock.patch.object(
                model_route_ops, 'delete_route',
                return_value={'scene': 'chat', 'status': 'deleted'},
            ):
                with mock.patch.object(model_route_views, 'mirror_event') as mirror:
                    with self._actor(AiModelRouteDetailView):
                        response = self._view(AiModelRouteDetailView, request).delete(
                            request, scene='chat',
                        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(conn.committed)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.model_route.delete')
