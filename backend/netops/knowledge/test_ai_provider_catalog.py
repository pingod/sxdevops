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
    AiProviderKeyHistoryView,
    AiProviderListView,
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
