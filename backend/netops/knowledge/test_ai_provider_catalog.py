"""AI 提供商目录接口的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import provider_ops as ops
from netops.knowledge import provider_views
from netops.knowledge.provider_views import (
    AiProviderDeletePreviewView,
    AiProviderHealthView,
    AiProviderKeyHistoryView,
    AiProviderListView,
    AiProviderUpdateView,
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
        self.committed = False

    def execute(self, sql, args=()):
        self.queries.append((' '.join(sql.split()), tuple(args)))
        return self.results.pop(0)

    def commit(self):
        self.committed = True


def _row(**overrides):
    values = {column: None for column in ops.PROVIDER_COLUMNS}
    values.update({
        'id': 'prov1', 'name': 'OpenAI', 'provider_type': 'openai',
        'enabled': 1, 'timeout': 30, 'max_retries': 2,
        'health_status': 'healthy',
        'last_health_check_at': '2026-12-04T00:00:00+00:00',
        'last_success_at': '2026-12-04T00:00:00+00:00',
        'last_error_code': '', 'data_region': 'cn',
        'allowed_data_classification': 'PUBLIC', 'no_training_confirmed': 1,
        'retention_days': 30, 'tags_json': '["prod", "gpu"]',
        'api_key_masked': 'sk-***', 'created_by': 'admin',
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'base_url': 'https://internal.example/v1',
        'proxy_url': 'http://proxy.internal:8080',
        'api_key_encrypted': 'encrypted-secret',
        'data_processing_agreement_ref': 'contract-123',
        'approved_endpoint_patterns_json': '["https://internal.example"]',
    })
    values.update(overrides)
    return values


def _request():
    return SimpleNamespace(
        method='GET', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-providers'), '/api/netops/ai/providers/',
        )

    def test_requires_config_view(self):
        self.assertEqual(
            AiProviderListView.required_permissions, ('aiops.config.view',),
        )


class FilterTests(SimpleTestCase):
    def test_filters_normalize(self):
        filters = ops.normalize_filters({
            'search': ' Prod ', 'provider_type': ' OpenAI ',
            'data_region': ' CN ', 'health_status': ' Healthy ',
            'enabled': 'false', 'page': '2', 'page_size': '50',
        })
        self.assertEqual(filters['search'], 'Prod')
        self.assertEqual(filters['provider_type'], 'openai')
        self.assertEqual(filters['data_region'], 'cn')
        self.assertEqual(filters['health_status'], 'healthy')
        self.assertFalse(filters['enabled'])
        self.assertEqual((filters['page'], filters['page_size']), (2, 50))

    def test_invalid_values_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'page_size 必须在 1–100'):
            ops.normalize_filters({'page_size': '101'})
        with self.assertRaisesMessage(ValueError, 'page 必须是整数'):
            ops.normalize_filters({'page': 'x'})
        with self.assertRaisesMessage(ValueError, 'enabled 必须是布尔值'):
            ops.normalize_filters({'enabled': 'maybe'})


class ListProvidersTests(SimpleTestCase):
    def test_projects_whitelisted_fields_only(self):
        conn = _Conn([
            _Cursor(one={'total': 1}),
            _Cursor(many=[_row()]),
        ])
        payload = ops.list_providers(conn, {})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], 20)
        item = payload['items'][0]
        self.assertEqual(item['id'], 'prov1')
        self.assertEqual(item['name'], 'OpenAI')
        self.assertTrue(item['enabled'])
        self.assertTrue(item['no_training_confirmed'])
        self.assertTrue(item['has_api_key'])
        self.assertEqual(item['retention_days'], 30)
        self.assertEqual(item['tags'], ['prod', 'gpu'])
        text = str(payload)
        for forbidden in (
            'sk-***', 'internal.example', 'proxy.internal',
            'encrypted-secret', 'contract-123',
        ):
            self.assertNotIn(forbidden, text)

    def test_missing_key_and_bad_tags_degrade(self):
        conn = _Conn([
            _Cursor(one={'total': 1}),
            _Cursor(many=[_row(api_key_masked=None, tags_json='not-json')]),
        ])
        item = ops.list_providers(conn, {})['items'][0]
        self.assertFalse(item['has_api_key'])
        self.assertEqual(item['tags'], [])

    def test_filters_and_paging_are_pushed_down(self):
        conn = _Conn([
            _Cursor(one={'total': 3}),
            _Cursor(many=[]),
        ])
        ops.list_providers(conn, {
            'search': ' Prod ', 'provider_type': ' OpenAI ',
            'data_region': ' CN ', 'health_status': ' Healthy ',
            'enabled': 'false', 'page': '2', 'page_size': '50',
        })
        count_sql, count_args = conn.queries[0]
        self.assertIn('COUNT(*) AS total FROM ai_provider', count_sql)
        self.assertEqual(
            count_args,
            ('%prod%', '%prod%', '%prod%', '%prod%',
             'openai', 'cn', 'healthy', 0),
        )
        rows_sql, rows_args = conn.queries[1]
        self.assertIn('ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?', rows_sql)
        self.assertEqual(rows_args[-2:], (50, 50))

    def test_empty_page(self):
        conn = _Conn([_Cursor(one={'total': 0}), _Cursor(many=[])])
        payload = ops.list_providers(conn, {})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 0)


class ViewTests(SimpleTestCase):
    def test_returns_payload(self):
        request = _request()
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'list_providers', return_value=payload,
        ) as list_providers:
            view = AiProviderListView()
            view.request = request
            response = view.get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(
            list_providers.call_args.args[1], request.query_params,
        )

    def test_maps_engine_error(self):
        request = _request()
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'list_providers', side_effect=ValueError('查询失败。'),
        ):
            view = AiProviderListView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, '查询失败'):
                view.get(request)


class KeyHistoryTests(SimpleTestCase):
    def test_returns_versions_and_audit_without_key_material(self):
        conn = _Conn([
            _Cursor(one=('prov1', 'OpenAI')),
            _Cursor(many=[(
                2, 'active', 'admin', '2026-12-04T00:00:00+00:00',
                None, None, True,
            )]),
            _Cursor(many=[(
                2, 'rotate', 'admin', 'manual_rotation',
                '2026-12-04T00:00:00+00:00',
            )]),
        ])
        payload = ops.key_history(conn, ' prov1 ')
        self.assertEqual(payload['provider_id'], 'prov1')
        self.assertEqual(payload['provider_name'], 'OpenAI')
        self.assertEqual(payload['versions'], [{
            'key_version': 2, 'status': 'active', 'created_by': 'admin',
            'created_at': '2026-12-04T00:00:00+00:00', 'retired_at': '',
            'invalidated_at': '', 'ciphertext_retained': True,
        }])
        self.assertEqual(payload['audit'], [{
            'key_version': 2, 'action': 'rotate', 'actor': 'admin',
            'reason_code': 'manual_rotation',
            'created_at': '2026-12-04T00:00:00+00:00',
        }])
        self.assertEqual(
            conn.queries[1][1], ('prov1', ops.MAX_KEY_VERSIONS),
        )
        self.assertEqual(conn.queries[2][1], ('prov1', ops.MAX_KEY_AUDIT))
        text = str(payload)
        for forbidden in ('sk-', 'encrypted', 'api_key', 'https://'):
            self.assertNotIn(forbidden, text)

    def test_empty_history_returns_lists(self):
        conn = _Conn([
            _Cursor(one=('prov1', 'OpenAI')),
            _Cursor(many=[]),
            _Cursor(many=[]),
        ])
        payload = ops.key_history(conn, 'prov1')
        self.assertEqual(payload['versions'], [])
        self.assertEqual(payload['audit'], [])

    def test_missing_provider_is_not_found(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.key_history(conn, 'missing')
        self.assertEqual(len(conn.queries), 1)

    def test_empty_id_is_rejected(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'provider_id 不能为空'):
            ops.key_history(conn, '   ')
        self.assertEqual(conn.queries, [])


class KeyHistoryViewTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-provider-key-history', kwargs={'provider_id': 'prov1'}),
            '/api/netops/ai/providers/prov1/key-history/',
        )

    def test_requires_config_manage(self):
        self.assertEqual(
            AiProviderKeyHistoryView.required_permissions,
            ('aiops.config.manage',),
        )

    def test_returns_payload(self):
        request = _request()
        payload = {'provider_id': 'prov1', 'provider_name': 'OpenAI',
                   'versions': [], 'audit': []}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'key_history', return_value=payload,
        ) as key_history:
            view = AiProviderKeyHistoryView()
            view.request = request
            response = view.get(request, 'prov1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(key_history.call_args.args[1], 'prov1')

    def test_missing_provider_maps_to_404(self):
        request = _request()
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'key_history', side_effect=LookupError('提供商不存在。'),
        ):
            view = AiProviderKeyHistoryView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '提供商不存在'):
                view.get(request, 'missing')


class UpdateProviderTests(SimpleTestCase):
    def test_updates_non_sensitive_fields_and_projects(self):
        conn = _Conn([
            _Cursor(one=('prov1',)),
            _Cursor(one=None),
            _Cursor(one=_row(
                name='OpenAI 生产', enabled=0, timeout=60, max_retries=5,
                data_region='global',
                allowed_data_classification='INTERNAL',
                no_training_confirmed=1, retention_days=None,
                tags_json='["prod", "gpu"]',
            )),
        ])
        payload = ops.update_provider(conn, ' prov1 ', {
            'name': ' OpenAI 生产 ',
            'enabled': False,
            'timeout': 60,
            'max_retries': 5,
            'data_region': ' global ',
            'allowed_data_classification': 'internal',
            'no_training_confirmed': True,
            'retention_days': None,
            'tags': ['prod', 'gpu', 'prod'],
        })
        self.assertEqual(payload['id'], 'prov1')
        self.assertEqual(payload['name'], 'OpenAI 生产')
        self.assertFalse(payload['enabled'])
        self.assertEqual(payload['allowed_data_classification'], 'INTERNAL')
        self.assertEqual(payload['tags'], ['prod', 'gpu'])
        self.assertEqual(payload['updated_fields'], [
            'allowed_data_classification', 'data_region', 'enabled',
            'max_retries', 'name', 'no_training_confirmed',
            'retention_days', 'tags', 'timeout',
        ])
        text = str(payload)
        for forbidden in (
            'sk-', 'encrypted', 'api_key_masked', 'api_key_encrypted',
            'https://', 'proxy',
        ):
            self.assertNotIn(forbidden, text)
        self.assertTrue(payload['has_api_key'])
        self.assertEqual(conn.queries[1][1][-1], 'prov1')
        self.assertIn('tags_json', conn.queries[1][0])
        self.assertEqual(conn.queries[2][1], ('prov1',))

    def test_missing_provider_raises_lookup_error(self):
        conn = _Conn([_Cursor(one=None)])
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.update_provider(conn, 'missing', {'enabled': False})
        self.assertEqual(len(conn.queries), 1)

    def test_rejects_empty_payload_and_restricted_fields(self):
        conn = _Conn([])
        for payload, message in (
            ({}, '没有可更新的字段'),
            ({'base_url': 'https://example/v1'}, '不支持更新字段'),
            ({'api_key': 'secret'}, '不支持更新字段'),
            ({'proxy_url': 'http://proxy'}, '不支持更新字段'),
            ({'name': '   '}, 'name 不能为空'),
            ({'timeout': 0}, 'timeout 必须在 1–600'),
            ({'timeout': 601}, 'timeout 必须在 1–600'),
            ({'max_retries': -1}, 'max_retries 必须在 0–10'),
            ({'max_retries': 11}, 'max_retries 必须在 0–10'),
            ({'allowed_data_classification': 'SECRET'}, '只能是 PUBLIC'),
            ({'retention_days': -1}, 'retention_days 必须在 0–3650'),
            ({'retention_days': 3651}, 'retention_days 必须在 0–3650'),
            ({'enabled': 'maybe'}, 'enabled 必须是布尔值'),
            ({'tags': 'x' * 65}, '单个标签不能超过'),
            ({'tags': [str(index) for index in range(33)]}, '不能超过 32 个'),
            ({'tags': [1]}, 'tags 必须是字符串数组'),
        ):
            with self.subTest(payload=payload):
                with self.assertRaisesMessage(ValueError, message):
                    ops.update_provider(conn, 'prov1', payload)
        self.assertEqual(conn.queries, [])

    def test_numeric_strings_and_chinese_comma_tags_are_accepted(self):
        conn = _Conn([
            _Cursor(one=('prov1',)),
            _Cursor(one=None),
            _Cursor(one=_row(tags_json='["a", "b"]')),
        ])
        payload = ops.update_provider(conn, 'prov1', {
            'timeout': '45', 'retention_days': '365', 'tags': 'a，b，a',
        })
        self.assertEqual(payload['updated_fields'], [
            'retention_days', 'tags', 'timeout',
        ])
        self.assertIn('"a", "b"', conn.queries[1][1][2])


class UpdateProviderViewTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-provider-detail', kwargs={'provider_id': 'prov1'}),
            '/api/netops/ai/providers/prov1/',
        )

    def test_requires_view_to_read_and_manage_to_write(self):
        self.assertEqual(
            AiProviderUpdateView.required_permissions, ('aiops.config.view',),
        )
        self.assertEqual(
            AiProviderUpdateView.required_write_permissions,
            ('aiops.config.manage',),
        )

    def test_put_commits_and_mirrors_field_names(self):
        request = _request()
        request.method = 'PUT'
        conn = _Conn([])
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        payload = {'id': 'prov1', 'name': 'OpenAI', 'updated_fields': ['enabled']}
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'update_provider', return_value=payload,
        ) as update_provider, mock.patch.object(
            provider_views, 'mirror_event',
        ) as mirror_event:
            view = AiProviderUpdateView()
            view.request = request
            response = view.put(request, 'prov1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertTrue(conn.committed)
        self.assertEqual(
            update_provider.call_args.args[2], {},
        )
        kwargs = mirror_event.call_args.kwargs
        self.assertEqual(kwargs['action'], 'aiops.provider.update')
        self.assertEqual(kwargs['metadata'], {'fields': ['enabled']})
        self.assertNotIn('https://', str(kwargs))

    def test_patch_and_error_mapping(self):
        request = _request()
        request.method = 'PATCH'
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'update_provider', side_effect=LookupError('提供商不存在。'),
        ):
            view = AiProviderUpdateView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '提供商不存在'):
                view.patch(request, 'missing')
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'update_provider', side_effect=ValueError('没有可更新的字段。'),
        ):
            view = AiProviderUpdateView()
            view.request = request
            with self.assertRaisesMessage(ValidationError, '没有可更新的字段'):
                view.patch(request, 'prov1')


class ProviderDetailTests(SimpleTestCase):
    def test_detail_projects_without_address_or_key(self):
        conn = _Conn([_Cursor(one=_row())])
        payload = ops.get_provider(conn, ' prov1 ')
        self.assertEqual(payload['id'], 'prov1')
        self.assertEqual(payload['name'], 'OpenAI')
        self.assertTrue(payload['has_api_key'])
        text = str(payload)
        for forbidden in (
            'sk-', 'encrypted', 'api_key_masked', 'api_key_encrypted',
            'https://', 'proxy',
        ):
            self.assertNotIn(forbidden, text)
        self.assertEqual(conn.queries[0][0].count('SELECT'), 1)

    def test_detail_missing_provider(self):
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.get_provider(_Conn([_Cursor(one=None)]), 'missing')

    def test_health_projects_last_error_at(self):
        conn = _Conn([_Cursor(one=_row(
            health_status='degraded', last_error_code='AI_RATE_LIMITED',
            last_error_at='2026-12-04T01:00:00+00:00',
        ))])
        payload = ops.provider_health(conn, 'prov1')
        self.assertEqual(payload, {
            'provider_id': 'prov1',
            'provider_name': 'OpenAI',
            'health_status': 'degraded',
            'last_health_check_at': '2026-12-04T00:00:00+00:00',
            'last_success_at': '2026-12-04T00:00:00+00:00',
            'last_error_code': 'AI_RATE_LIMITED',
            'last_error_at': '2026-12-04T01:00:00+00:00',
        })

    def test_health_missing_provider(self):
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.provider_health(_Conn([_Cursor(one=None)]), 'missing')

    def test_delete_preview_lists_models_and_routes(self):
        conn = _Conn([
            _Cursor(one=('prov1', 'OpenAI', 1)),
            _Cursor(many=[('m1', 'gpt-4o', 1), ('m2', 'gpt-4o-mini', 0)]),
            _Cursor(many=[
                ('chat', 'm1', 'm2'),
                ('reasoning', 'other', 'm2'),
            ]),
        ])
        payload = ops.delete_preview(conn, 'prov1')
        self.assertEqual(payload['provider_id'], 'prov1')
        self.assertEqual(payload['provider_name'], 'OpenAI')
        self.assertTrue(payload['enabled'])
        self.assertEqual(payload['model_count'], 2)
        self.assertEqual(payload['models'], [
            {'id': 'm1', 'name': 'gpt-4o', 'enabled': True},
            {'id': 'm2', 'name': 'gpt-4o-mini', 'enabled': False},
        ])
        self.assertEqual(payload['route_count'], 2)
        self.assertEqual(payload['routes'][0], {
            'scene': 'chat', 'model_id': 'm1', 'fallback_model_id': 'm2',
        })
        self.assertFalse(payload['can_delete'])
        self.assertEqual(conn.queries[2][1], ('prov1', 'prov1'))

    def test_delete_preview_without_references_can_delete(self):
        conn = _Conn([
            _Cursor(one=('prov1', 'OpenAI', 0)),
            _Cursor(many=[]),
            _Cursor(many=[]),
        ])
        payload = ops.delete_preview(conn, 'prov1')
        self.assertEqual(payload['model_count'], 0)
        self.assertEqual(payload['route_count'], 0)
        self.assertTrue(payload['can_delete'])
        self.assertFalse(payload['enabled'])

    def test_delete_preview_missing_provider(self):
        with self.assertRaisesMessage(LookupError, '提供商不存在'):
            ops.delete_preview(_Conn([_Cursor(one=None)]), 'missing')


class ProviderDetailViewTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(
            reverse('netops-ai-provider-health', kwargs={'provider_id': 'prov1'}),
            '/api/netops/ai/providers/prov1/health/',
        )
        self.assertEqual(
            reverse(
                'netops-ai-provider-delete-preview',
                kwargs={'provider_id': 'prov1'},
            ),
            '/api/netops/ai/providers/prov1/delete-preview/',
        )

    def test_permissions(self):
        self.assertEqual(
            AiProviderHealthView.required_permissions, ('aiops.config.view',),
        )
        self.assertEqual(
            AiProviderDeletePreviewView.required_permissions,
            ('aiops.config.manage',),
        )

    def test_detail_get_uses_view_permission(self):
        request = _request()
        payload = {'id': 'prov1', 'name': 'OpenAI'}
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'get_provider', return_value=payload,
        ) as get_provider:
            view = AiProviderUpdateView()
            view.request = request
            response = view.get(request, 'prov1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(get_provider.call_args.args[1], 'prov1')

    def test_health_and_delete_preview_return_payloads(self):
        request = _request()
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        health = {'provider_id': 'prov1', 'health_status': 'healthy'}
        preview = {'provider_id': 'prov1', 'can_delete': False}
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'provider_health', return_value=health,
        ), mock.patch.object(
            ops, 'delete_preview', return_value=preview,
        ):
            view = AiProviderHealthView()
            view.request = request
            self.assertEqual(view.get(request, 'prov1').data, health)
            preview_view = AiProviderDeletePreviewView()
            preview_view.request = request
            self.assertEqual(preview_view.get(request, 'prov1').data, preview)

    def test_missing_provider_maps_to_404(self):
        request = _request()
        manager = mock.MagicMock()
        manager.__enter__.return_value = _Conn([])
        manager.__exit__.return_value = False
        with mock.patch.object(
            provider_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            ops, 'provider_health', side_effect=LookupError('提供商不存在。'),
        ):
            view = AiProviderHealthView()
            view.request = request
            with self.assertRaisesMessage(NotFound, '提供商不存在'):
                view.get(request, 'missing')
