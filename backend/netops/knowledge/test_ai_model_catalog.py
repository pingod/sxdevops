"""AI 模型目录与访问控制接口的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import model_catalog_ops as ops
from netops.knowledge import model_views
from netops.core.views import NetopsConflict
from netops.knowledge.model_views import (
    AiModelAccessView,
    AiModelDeletePreviewView,
    AiModelExportView,
    AiModelListView,
    AiModelPreferenceView,
    AiModelUpdateView,
)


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

    def commit(self):
        self.committed = True


def _row(**overrides):
    values = {
        'id': 'm1', 'provider_id': 'p1', 'name': 'GPT-4o', 'display_name': 'GPT-4o',
        'model_code': 'gpt-4o',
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


class ModelAccessListTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-model-access', args=['m1']),
            '/api/netops/ai/models/m1/access/',
        )

    def test_requires_config_manage(self):
        self.assertEqual(
            AiModelAccessView.required_permissions, ('aiops.config.manage',),
        )

    def test_lists_entries_in_tenant(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1'}),
            _Cursor(many=[
                {'subject_type': 'role', 'subject_id': 'ops', 'allow_access': 1,
                 'created_by': 'alice', 'created_at': '2026-12-04T00:00:00+00:00'},
                {'subject_type': 'user', 'subject_id': 'bob', 'allow_access': 0,
                 'created_by': 'alice', 'created_at': '2026-12-04T00:01:00+00:00'},
            ]),
        ])
        payload = ops.list_model_acl(conn, {'tenant_id': 'tenant-a'}, 'm1')
        self.assertEqual(payload['model_id'], 'm1')
        self.assertFalse(payload['open_to_all'])
        self.assertEqual([e['subject_id'] for e in payload['entries']], ['ops', 'bob'])
        self.assertTrue(payload['entries'][0]['allow_access'])
        self.assertFalse(payload['entries'][1]['allow_access'])
        self.assertEqual(conn.queries[1][1], ('m1', 'tenant-a'))
        self.assertNotIn('tenant-a', str(payload))

    def test_empty_acl_means_open_to_all(self):
        conn = _Conn([_Cursor(one={'id': 'm1'}), _Cursor(many=[])])
        payload = ops.list_model_acl(conn, {}, 'm1')
        self.assertTrue(payload['open_to_all'])
        self.assertEqual(payload['entries'], [])

    def test_missing_model_raises_lookup(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.list_model_acl(conn, {}, 'missing')

    def test_blank_id_rejected_without_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'model_id 不能为空'):
            ops.list_model_acl(conn, {}, ' ')
        self.assertEqual(conn.queries, [])


class ModelAccessSetTests(SimpleTestCase):
    def _existing(self, acl_id=None):
        return _Cursor(one={'id': acl_id} if acl_id else None)

    def test_inserts_new_entry_for_actor_tenant(self):
        conn = _Conn([_Cursor(one={'id': 'm1'}), self._existing(), _Cursor()])
        payload = ops.set_model_acl(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice'}, 'm1',
            {'subject_type': 'Role', 'subject_id': ' ops ', 'allow_access': 'false',
             'tenant_id': 'tenant-evil'},
        )
        self.assertTrue(payload['created'])
        self.assertFalse(payload['allow_access'])
        self.assertEqual(payload['subject_type'], 'role')
        self.assertEqual(payload['subject_id'], 'ops')
        sql, args = conn.queries[-1]
        self.assertIn('INSERT INTO ai_model_acl', sql)
        self.assertEqual(args[2], 'tenant-a')
        self.assertEqual(args[4], 'ops')
        self.assertEqual(args[5], 0)
        self.assertEqual(args[6], 'alice')
        self.assertTrue(args[0].startswith('acl_'))

    def test_updates_existing_entry(self):
        conn = _Conn([_Cursor(one={'id': 'm1'}), self._existing('acl1'), _Cursor()])
        payload = ops.set_model_acl(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice'}, 'm1',
            {'subject_type': 'tenant', 'subject_id': 'tenant-a'},
        )
        self.assertFalse(payload['created'])
        self.assertTrue(payload['allow_access'])
        sql, args = conn.queries[-1]
        self.assertIn('UPDATE ai_model_acl', sql)
        self.assertEqual(args, (1, 'alice', args[2], 'acl1'))

    def test_rejects_invalid_subject_type_without_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'subject_type 必须是 role、user 或 tenant'):
            ops.set_model_acl(conn, {}, 'm1', {'subject_type': 'group', 'subject_id': 'x'})
        self.assertEqual(conn.queries, [])

    def test_rejects_blank_subject_and_invalid_allow(self):
        with self.assertRaisesMessage(ValueError, 'subject_id 不能为空'):
            ops.set_model_acl(_Conn([]), {}, 'm1', {'subject_type': 'role', 'subject_id': ' '})
        with self.assertRaisesMessage(ValueError, 'allow_access 必须是布尔值'):
            ops.set_model_acl(
                _Conn([]), {}, 'm1',
                {'subject_type': 'role', 'subject_id': 'ops', 'allow_access': 'maybe'},
            )

    def test_missing_model_raises_lookup(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.set_model_acl(conn, {}, 'missing', {'subject_type': 'role', 'subject_id': 'ops'})


class ModelAccessViewTests(SimpleTestCase):
    def _manager(self):
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        return manager

    def test_post_commits_and_mirrors(self):
        request = _request()
        payload = {'model_id': 'm1', 'subject_type': 'role', 'subject_id': 'ops',
                   'allow_access': True}
        manager = self._manager()
        with mock.patch.object(
            AiModelAccessView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'set_model_acl', return_value=payload,
        ) as set_acl, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelAccessView()
            view.request = request
            response = view.post(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(set_acl.call_args.args[2], 'm1')
        self.assertTrue(manager.__enter__.return_value.committed)
        mirror.assert_called_once()

    def test_get_returns_entries(self):
        request = _request()
        payload = {'model_id': 'm1', 'entries': [], 'open_to_all': True}
        with mock.patch.object(
            AiModelAccessView, 'netops_user', return_value={},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(),
        ), mock.patch.object(
            ops, 'list_model_acl', return_value=payload,
        ):
            view = AiModelAccessView()
            view.request = request
            response = view.get(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)


class ModelPreferenceTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-model-preference'),
            '/api/netops/ai/models/preferences/default/',
        )

    def test_permissions(self):
        self.assertEqual(
            AiModelPreferenceView.required_permissions, ('aiops.chat.view',),
        )
        self.assertEqual(
            AiModelPreferenceView.required_write_permissions, ('aiops.chat.analyze',),
        )

    def test_get_existing_preference(self):
        conn = _Conn([_Cursor(one={
            'model_id': 'm1', 'name': 'GPT-4o', 'model_code': 'gpt-4o',
            'enabled': 1, 'model_enabled': 1, 'updated_at': '2026-12-04T00:00:00+00:00',
        })])
        payload = ops.get_model_preference(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice'},
        )
        self.assertEqual(payload['model_id'], 'm1')
        self.assertEqual(payload['model_name'], 'GPT-4o')
        self.assertTrue(payload['enabled'])
        self.assertTrue(payload['model_enabled'])
        tenant, opaque = conn.queries[0][1]
        self.assertEqual(tenant, 'tenant-a')
        self.assertTrue(opaque.startswith('nxa_user_'))

    def test_get_without_preference_is_empty(self):
        conn = _Conn([_Cursor(one=None)])
        payload = ops.get_model_preference(conn, {'tenant_id': 'tenant-a', 'username': 'alice'})
        self.assertEqual(payload['model_id'], '')
        self.assertFalse(payload['enabled'])

    def test_missing_user_rejected(self):
        with self.assertRaisesMessage(ValueError, '缺少用户标识'):
            ops.get_model_preference(_Conn([]), {'tenant_id': 'tenant-a'})

    def test_set_creates_preference_for_visible_model(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1', 'name': 'GPT-4o', 'model_code': 'gpt-4o'}),
            _Cursor(many=[('m1', 'role', 'ops', 1)]),
            _Cursor(one=None),
            _Cursor(),
        ])
        payload = ops.set_model_preference(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice', 'role': 'ops'},
            {'model_id': ' m1 '},
        )
        self.assertTrue(payload['created'])
        self.assertEqual(payload['model_id'], 'm1')
        self.assertEqual(conn.queries[0][1], ('m1',))
        sql, args = conn.queries[-1]
        self.assertIn('INSERT INTO ai_user_model_preference', sql)
        self.assertTrue(args[0].startswith('pref_'))
        self.assertEqual(args[1], 'tenant-a')
        self.assertTrue(args[2].startswith('nxa_user_'))
        self.assertEqual(args[3], 'm1')

    def test_set_updates_existing_preference(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1', 'name': 'GPT-4o', 'model_code': 'gpt-4o'}),
            _Cursor(many=[]),
            _Cursor(one={'id': 'pref1'}),
            _Cursor(),
        ])
        payload = ops.set_model_preference(
            conn, {'username': 'alice'}, {'model_id': 'm1'},
        )
        self.assertFalse(payload['created'])
        sql, args = conn.queries[-1]
        self.assertIn('UPDATE ai_user_model_preference', sql)
        self.assertEqual(args[0], 'm1')
        self.assertEqual(args[2], 'pref1')

    def test_set_rejects_missing_or_disabled_model(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在或已停用'):
            ops.set_model_preference(conn, {'username': 'alice'}, {'model_id': 'm1'})

    def test_set_rejects_model_not_granted_by_acl(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1', 'name': 'GPT-4o', 'model_code': 'gpt-4o'}),
            _Cursor(many=[('m1', 'role', 'admin', 1)]),
        ])
        with self.assertRaisesMessage(PermissionError, '未授权'):
            ops.set_model_preference(
                conn, {'username': 'alice', 'role': 'ops'}, {'model_id': 'm1'},
            )

    def test_set_requires_model_id_without_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'model_id 不能为空'):
            ops.set_model_preference(conn, {'username': 'alice'}, {})
        self.assertEqual(conn.queries, [])


class ModelPreferenceViewTests(SimpleTestCase):
    def _manager(self):
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        return manager

    def test_post_commits_and_mirrors(self):
        request = _request()
        payload = {'model_id': 'm1', 'model_name': 'GPT-4o', 'model_code': 'gpt-4o'}
        manager = self._manager()
        with mock.patch.object(
            AiModelPreferenceView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'set_model_preference', return_value=payload,
        ) as set_pref, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelPreferenceView()
            view.request = request
            response = view.post(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(set_pref.call_args.args[2], {})
        self.assertTrue(manager.__enter__.return_value.committed)
        mirror.assert_called_once()


class ModelAccessDeleteTests(SimpleTestCase):
    def test_removes_entry_and_reports_open_access(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1'}),
            _Cursor(one={'id': 'acl1'}),
            _Cursor(),
            _Cursor(one={'total': 0}),
        ])
        payload = ops.delete_model_acl(
            conn, {'tenant_id': 'tenant-a'},
            'm1', {'subject_type': 'Role', 'subject_id': ' ops '},
        )
        self.assertTrue(payload['removed'])
        self.assertTrue(payload['open_to_all'])
        self.assertEqual(payload['subject_type'], 'role')
        self.assertEqual(payload['subject_id'], 'ops')
        sql, args = conn.queries[2]
        self.assertIn('DELETE FROM ai_model_acl', sql)
        self.assertEqual(args, ('acl1',))
        self.assertEqual(conn.queries[3][1], ('m1', 'tenant-a'))

    def test_reports_remaining_entries(self):
        conn = _Conn([
            _Cursor(one={'id': 'm1'}),
            _Cursor(one={'id': 'acl1'}),
            _Cursor(),
            _Cursor(one={'total': 2}),
        ])
        payload = ops.delete_model_acl(
            conn, {}, 'm1', {'subject_type': 'user', 'subject_id': 'bob'},
        )
        self.assertFalse(payload['open_to_all'])

    def test_missing_model_raises_lookup(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.delete_model_acl(conn, {}, 'm1', {'subject_type': 'role', 'subject_id': 'ops'})

    def test_missing_entry_raises_lookup(self):
        conn = _Conn([_Cursor(one={'id': 'm1'}), _Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '访问控制条目不存在'):
            ops.delete_model_acl(conn, {}, 'm1', {'subject_type': 'role', 'subject_id': 'ops'})

    def test_validates_subject_without_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'subject_type 必须是 role、user 或 tenant'):
            ops.delete_model_acl(conn, {}, 'm1', {'subject_type': 'group', 'subject_id': 'x'})
        with self.assertRaisesMessage(ValueError, 'subject_id 不能为空'):
            ops.delete_model_acl(conn, {}, 'm1', {'subject_type': 'role', 'subject_id': ' '})
        self.assertEqual(conn.queries, [])


class ModelAccessDeleteViewTests(SimpleTestCase):
    def test_delete_commits_and_mirrors(self):
        request = _request()
        request.query_params = {'subject_type': 'role', 'subject_id': 'ops'}
        payload = {'model_id': 'm1', 'subject_type': 'role', 'subject_id': 'ops',
                   'removed': True, 'open_to_all': False}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            AiModelAccessView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'delete_model_acl', return_value=payload,
        ) as delete_acl, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelAccessView()
            view.request = request
            response = view.delete(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(delete_acl.call_args.args[2], 'm1')
        self.assertEqual(delete_acl.call_args.args[3], request.query_params)
        self.assertTrue(manager.__enter__.return_value.committed)
        mirror.assert_called_once()


class ClearModelPreferenceTests(SimpleTestCase):
    def test_clears_existing_preference(self):
        conn = _Conn([
            _Cursor(one={'id': 'pref1', 'model_id': 'm1'}),
            _Cursor(),
        ])
        payload = ops.clear_model_preference(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice'},
        )
        self.assertTrue(payload['cleared'])
        self.assertEqual(payload['model_id'], 'm1')
        sql, args = conn.queries[1]
        self.assertIn('DELETE FROM ai_user_model_preference', sql)
        self.assertEqual(args, ('pref1',))

    def test_no_preference_is_noop(self):
        conn = _Conn([_Cursor(one=None)])
        payload = ops.clear_model_preference(conn, {'username': 'alice'})
        self.assertFalse(payload['cleared'])
        self.assertEqual(payload['model_id'], '')
        self.assertEqual(len(conn.queries), 1)

    def test_missing_user_rejected(self):
        with self.assertRaisesMessage(ValueError, '缺少用户标识'):
            ops.clear_model_preference(_Conn([]), {})


class ClearModelPreferenceViewTests(SimpleTestCase):
    def test_delete_commits_and_mirrors(self):
        request = _request()
        payload = {'model_id': 'm1', 'cleared': True}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            AiModelPreferenceView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'clear_model_preference', return_value=payload,
        ) as clear_pref, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelPreferenceView()
            view.request = request
            response = view.delete(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(clear_pref.call_count, 1)
        self.assertTrue(manager.__enter__.return_value.committed)
        mirror.assert_called_once()


class ModelExportTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-models-export'),
            '/api/netops/ai/models/export/',
        )

    def test_exports_filtered_rows_with_capabilities(self):
        conn = _Conn([
            _Cursor([
                _row(),
                _row(id='m2', provider_id='p2', name='BGE', model_code='bge',
                     model_type='embedding', thinking_supported=1, enabled=0,
                     health_status='unknown', last_latency_ms=None,
                     cost_input_per_1k=0, cost_output_per_1k=0),
            ]),
            _Cursor([]),
        ])
        content = ops.export_models(
            conn, {}, {'provider_id': 'p1', 'model_type': 'chat',
                       'enabled': '1', 'search': 'gpt'},
        )
        lines = content.strip().splitlines()
        self.assertEqual(lines[0], ','.join(ops.EXPORT_FIELDS))
        self.assertIn('m1,GPT-4o,gpt-4o,p1,chat,tools|json|stream', lines[1])
        self.assertIn('m2,BGE,bge,p2,embedding,thinking|tools|json|stream', lines[2])
        self.assertIn(',false,false,0.0,0.0,unknown,,', lines[2])
        sql, args = conn.queries[0]
        self.assertIn('WHERE provider_id = ?', sql)
        self.assertEqual(args, ('p1', 'chat', 1, '%gpt%', '%gpt%', '%gpt%'))

    def test_empty_export_keeps_header(self):
        conn = _Conn([_Cursor([]), _Cursor([])])
        content = ops.export_models(conn, {}, {})
        self.assertEqual(content.strip(), ','.join(ops.EXPORT_FIELDS))

    def test_invalid_filters_do_not_export(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'search 不能超过 128 个字符'):
            ops.export_models(conn, {}, {'search': 'x' * 129})
        self.assertEqual(conn.queries, [])


class ModelExportViewTests(SimpleTestCase):
    def test_returns_csv_with_bom_and_headers(self):
        request = _request()
        request.query_params = {'provider_id': 'p1'}
        content = 'model_id,name\nm1,GPT-4o\n'
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            AiModelExportView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'export_models', return_value=content,
        ) as export_models, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelExportView()
            view.request = request
            response = view.get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(response['X-Export-Rows'], '1')
        self.assertTrue(bytes(response.content).startswith(b'\xef\xbb\xbf'))
        self.assertIn('m1,GPT-4o', bytes(response.content).decode('utf-8-sig'))
        self.assertEqual(export_models.call_args.args[2], request.query_params)
        mirror.assert_called_once()


class ModelUpdateTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-model-detail', kwargs={'model_id': 'm1'}),
            '/api/netops/ai/models/m1/',
        )

    def test_requires_config_manage(self):
        self.assertEqual(
            AiModelUpdateView.required_permissions, ('aiops.config.manage',),
        )

    def test_updates_enabled_and_returns_projection(self):
        conn = _Conn([
            _Cursor(one=('m1', 'p1')),
            _Cursor(),
            _Cursor(one=_row(enabled=0)),
        ])
        payload = ops.update_model(conn, {}, 'm1', {'enabled': False})
        self.assertFalse(payload['enabled'])
        self.assertEqual(payload['updated_fields'], ['enabled'])
        sql, args = conn.queries[1]
        self.assertTrue(sql.startswith(
            'UPDATE ai_model SET enabled = ?, updated_at = ? WHERE id = ?',
        ))
        self.assertEqual(args[0], 0)
        self.assertEqual(args[-1], 'm1')
        self.assertIn('SELECT id, provider_id FROM ai_model', conn.queries[0][0])

    def test_empty_payload_is_rejected(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, '至少需要提供一个可修改字段'):
            ops.update_model(conn, {}, 'm1', {})
        self.assertEqual(conn.queries, [])

    def test_unknown_fields_do_not_write(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, '至少需要提供一个可修改字段'):
            ops.update_model(conn, {}, 'm1', {'provider_id': 'p2', 'id': 'x'})
        self.assertEqual(conn.queries, [])

    def test_missing_model_is_not_found(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.update_model(conn, {}, 'missing', {'enabled': True})
        self.assertEqual(len(conn.queries), 1)

    def test_duplicate_model_code_is_conflict(self):
        conn = _Conn([_Cursor(one=('m1', 'p1')), _Cursor(one=('m9',))])
        with self.assertRaisesMessage(FileExistsError, '模型编码'):
            ops.update_model(conn, {}, 'm1', {'model_code': 'gpt-4o'})
        self.assertEqual(len(conn.queries), 2)
        self.assertNotIn('UPDATE ai_model SET model_code', conn.queries[1][0])

    def test_default_flag_clears_other_models(self):
        conn = _Conn([
            _Cursor(one=('m1', 'p1')),
            _Cursor(),
            _Cursor(),
            _Cursor(one=_row(is_default=1)),
        ])
        payload = ops.update_model(conn, {}, 'm1', {'is_default': True})
        self.assertTrue(payload['is_default'])
        self.assertEqual(
            conn.queries[1],
            ('UPDATE ai_model SET is_default = 0 WHERE id <> ?', ('m1',)),
        )

    def test_invalid_values_are_rejected_before_write(self):
        cases = [
            ({'priority': 0}, 'priority 不能小于 1'),
            ({'context_length': 8}, 'context_length 不能小于 1024'),
            ({'model_type': 'image'}, 'model_type 仅支持'),
            ({'enabled': 'maybe'}, 'enabled 必须是布尔值'),
            ({'enabled': None}, '至少需要提供一个可修改字段'),
            ({'default_temperature': 2.5}, 'default_temperature 必须在 0.0–2.0 之间'),
            ({'cost_input_per_1k': -1}, 'cost_input_per_1k 不能小于 0.0'),
            ({'name': '   '}, 'name 不能为空'),
            ({'model_code': 'x' * 257}, 'model_code 不能超过 256'),
        ]
        for data, message in cases:
            conn = _Conn([])
            with self.assertRaisesMessage(ValueError, message):
                ops.update_model(conn, {}, 'm1', data)
            self.assertEqual(conn.queries, [])


class ModelUpdateViewTests(SimpleTestCase):
    def _manager(self, conn):
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return manager

    def test_put_commits_and_mirrors_field_names(self):
        request = _request()
        request.method = 'PUT'
        request.data = {'enabled': False}
        conn = _Conn([])
        payload = {'id': 'm1', 'enabled': False, 'updated_fields': ['enabled']}
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(conn),
        ), mock.patch.object(
            ops, 'update_model', return_value=payload,
        ) as update_model, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelUpdateView()
            view.request = request
            response = view.put(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertTrue(conn.committed)
        self.assertEqual(update_model.call_args.args[2], 'm1')
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'aiops.model.update',
        )
        self.assertEqual(
            mirror.call_args.kwargs['metadata'], {'updated_fields': ['enabled']},
        )

    def test_maps_missing_model_to_404(self):
        request = _request()
        request.method = 'PUT'
        request.data = {'enabled': True}
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'update_model', side_effect=LookupError('模型不存在。'),
        ):
            view = AiModelUpdateView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '模型不存在'):
                view.put(request, 'missing')

    def test_maps_duplicate_code_to_conflict(self):
        request = _request()
        request.method = 'PUT'
        request.data = {'model_code': 'gpt-4o'}
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'update_model',
            side_effect=FileExistsError('该提供商下已存在相同的模型编码。'),
        ):
            view = AiModelUpdateView()
            view.request = request
            with self.assertRaises(NetopsConflict):
                view.put(request, 'm1')

    def test_maps_invalid_payload_to_400(self):
        request = _request()
        request.method = 'PUT'
        request.data = {'enabled': 'maybe'}
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'update_model', side_effect=ValueError('enabled 必须是布尔值。'),
        ):
            view = AiModelUpdateView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, 'enabled 必须是布尔值'):
                view.put(request, 'm1')


class DeleteModelTests(SimpleTestCase):
    def test_deletes_model_without_references(self):
        conn = _Conn([
            _Cursor(one=('m1', 'GPT-4o', 'gpt-4o')),
            _Cursor(one={'total': 0}),
            _Cursor(one={'total': 0}),
            _Cursor(),
        ])
        payload = ops.delete_model(conn, 'm1')
        self.assertEqual(
            payload,
            {'model_id': 'm1', 'model_code': 'gpt-4o', 'deleted': True},
        )
        self.assertEqual(
            conn.queries[-1], ('DELETE FROM ai_model WHERE id = ?', ('m1',)),
        )

    def test_route_references_block_delete(self):
        conn = _Conn([
            _Cursor(one=('m1', 'GPT-4o', 'gpt-4o')),
            _Cursor(one={'total': 2}),
        ])
        with self.assertRaisesMessage(FileExistsError, '场景路由'):
            ops.delete_model(conn, 'm1')
        self.assertEqual(len(conn.queries), 2)
        self.assertNotIn('DELETE FROM ai_model', conn.queries[-1][0])

    def test_message_references_block_delete(self):
        conn = _Conn([
            _Cursor(one=('m1', 'GPT-4o', 'gpt-4o')),
            _Cursor(one={'total': 0}),
            _Cursor(one={'total': 3}),
        ])
        with self.assertRaisesMessage(FileExistsError, '历史对话'):
            ops.delete_model(conn, 'm1')
        self.assertEqual(len(conn.queries), 3)
        self.assertNotIn('DELETE FROM ai_model', conn.queries[-1][0])

    def test_missing_model_is_not_found(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '模型不存在'):
            ops.delete_model(conn, 'missing')
        self.assertEqual(len(conn.queries), 1)

    def test_empty_id_is_rejected(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'model_id 不能为空'):
            ops.delete_model(conn, '   ')
        self.assertEqual(conn.queries, [])


class DeleteModelViewTests(SimpleTestCase):
    def _manager(self, conn):
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return manager

    def test_delete_commits_and_mirrors(self):
        request = _request()
        request.method = 'DELETE'
        conn = _Conn([])
        payload = {'model_id': 'm1', 'model_code': 'gpt-4o', 'deleted': True}
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(conn),
        ), mock.patch.object(
            ops, 'delete_model', return_value=payload,
        ) as delete_model, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelUpdateView()
            view.request = request
            response = view.delete(request, 'm1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertTrue(conn.committed)
        self.assertEqual(delete_model.call_args.args[1], 'm1')
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'aiops.model.delete',
        )
        self.assertEqual(
            mirror.call_args.kwargs['metadata'], {'model_code': 'gpt-4o'},
        )

    def test_route_references_map_to_conflict(self):
        request = _request()
        request.method = 'DELETE'
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'delete_model',
            side_effect=FileExistsError('该模型仍被业务场景路由使用。'),
        ):
            view = AiModelUpdateView()
            view.request = request
            with self.assertRaises(NetopsConflict):
                view.delete(request, 'm1')

    def test_missing_model_maps_to_404(self):
        request = _request()
        request.method = 'DELETE'
        with mock.patch.object(
            AiModelUpdateView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'delete_model', side_effect=LookupError('模型不存在。'),
        ):
            view = AiModelUpdateView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '模型不存在'):
                view.delete(request, 'missing')


class CreateModelTests(SimpleTestCase):
    def test_creates_model_with_defaults(self):
        conn = _Conn([
            _Cursor(one=('openai', 1)),
            _Cursor(one=None),
            _Cursor(),
            _Cursor(one=_row(id='model_new', name='New', display_name='New',
                             model_code='new')),
        ])
        payload = ops.create_model(conn, {}, {
            'provider_id': ' p1 ', 'name': ' New ', 'model_code': ' new ',
        })
        self.assertTrue(payload['created'])
        self.assertEqual(payload['id'], 'model_new')
        self.assertEqual(payload['name'], 'New')
        self.assertEqual(payload['display_name'], 'New')
        self.assertEqual(payload['health_status'], 'healthy')
        insert_sql, args = conn.queries[2]
        self.assertTrue(insert_sql.startswith('INSERT INTO ai_model ('))
        self.assertEqual(args[ops.INSERT_COLUMNS.index('provider_id')], 'p1')
        self.assertEqual(args[ops.INSERT_COLUMNS.index('model_type')], 'chat')
        self.assertEqual(args[ops.INSERT_COLUMNS.index('thinking_supported')], 0)
        self.assertEqual(args[ops.INSERT_COLUMNS.index('tool_call_supported')], 1)
        self.assertEqual(args[ops.INSERT_COLUMNS.index('enabled')], 1)
        self.assertEqual(args[ops.INSERT_COLUMNS.index('priority')], 10)
        self.assertEqual(args[ops.INSERT_COLUMNS.index('display_name')], 'New')

    def test_default_flag_clears_other_models(self):
        conn = _Conn([
            _Cursor(one=('openai', 1)),
            _Cursor(one=None),
            _Cursor(),
            _Cursor(),
            _Cursor(one=_row(id='model_new')),
        ])
        ops.create_model(conn, {}, {
            'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
            'is_default': True,
        })
        self.assertEqual(
            conn.queries[2],
            ('UPDATE ai_model SET is_default = 0', ()),
        )

    def test_missing_provider_is_not_found(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.create_model(conn, {}, {
                'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
            })
        self.assertEqual(len(conn.queries), 1)

    def test_disabled_provider_is_conflict(self):
        conn = _Conn([_Cursor(one=('openai', 0))])
        with self.assertRaisesMessage(FileExistsError, '提供商已停用'):
            ops.create_model(conn, {}, {
                'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
            })
        self.assertEqual(len(conn.queries), 1)

    def test_duplicate_model_code_is_conflict(self):
        conn = _Conn([_Cursor(one=('openai', 1)), _Cursor(one=('m9',))])
        with self.assertRaisesMessage(FileExistsError, '模型编码'):
            ops.create_model(conn, {}, {
                'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
            })
        self.assertEqual(len(conn.queries), 2)

    def test_required_fields_are_validated_before_query(self):
        cases = [
            ({'name': 'New', 'model_code': 'new'}, 'provider_id 不能为空'),
            ({'provider_id': 'p1', 'model_code': 'new'}, 'name 不能为空'),
            ({'provider_id': 'p1', 'name': 'New'}, 'model_code 不能为空'),
            ({'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
              'priority': 0}, 'priority 不能小于 1'),
            ({'provider_id': 'p1', 'name': 'New', 'model_code': 'new',
              'model_type': 'image'}, 'model_type 仅支持'),
        ]
        for data, message in cases:
            conn = _Conn([])
            with self.assertRaisesMessage(ValueError, message):
                ops.create_model(conn, {}, data)
            self.assertEqual(conn.queries, [])


class CreateModelViewTests(SimpleTestCase):
    def _manager(self, conn):
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return manager

    def test_post_commits_and_mirrors(self):
        request = _request()
        request.method = 'POST'
        request.data = {'provider_id': 'p1', 'name': 'New', 'model_code': 'new'}
        conn = _Conn([])
        payload = {'id': 'model_new', 'provider_id': 'p1', 'model_code': 'new',
                   'created': True}
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(conn),
        ), mock.patch.object(
            ops, 'create_model', return_value=payload,
        ) as create_model, mock.patch.object(
            model_views, 'mirror_event',
        ) as mirror:
            view = AiModelListView()
            view.request = request
            response = view.post(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertTrue(conn.committed)
        self.assertEqual(create_model.call_args.args[2], request.data)
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'aiops.model.create',
        )
        self.assertEqual(
            mirror.call_args.kwargs['metadata'],
            {'provider_id': 'p1', 'model_code': 'new'},
        )

    def test_duplicate_code_maps_to_conflict(self):
        request = _request()
        request.method = 'POST'
        request.data = {'provider_id': 'p1', 'name': 'New', 'model_code': 'new'}
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'create_model',
            side_effect=FileExistsError('该提供商下已存在相同的模型编码。'),
        ):
            view = AiModelListView()
            view.request = request
            with self.assertRaises(NetopsConflict):
                view.post(request)

    def test_invalid_payload_maps_to_400(self):
        request = _request()
        request.method = 'POST'
        request.data = {}
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'create_model',
            side_effect=ValueError('provider_id 不能为空。'),
        ):
            view = AiModelListView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, 'provider_id 不能为空'):
                view.post(request)

    def test_missing_provider_maps_to_404(self):
        request = _request()
        request.method = 'POST'
        request.data = {'provider_id': 'p1', 'name': 'New', 'model_code': 'new'}
        with mock.patch.object(
            AiModelListView, 'netops_user', return_value={'username': 'alice'},
        ), mock.patch.object(
            model_views, 'engine_connection', return_value=self._manager(_Conn([])),
        ), mock.patch.object(
            ops, 'create_model', side_effect=LookupError('提供商不存在。'),
        ):
            view = AiModelListView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '提供商不存在'):
                view.post(request)
