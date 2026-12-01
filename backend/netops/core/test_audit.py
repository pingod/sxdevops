"""网络运维审计接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.core import audit_ops
from netops.core import audit_views
from netops.core.audit_views import NetopsAuditEventViewSet
from rbac.registry import BUILTIN_ROLES, PERMISSION_DEFINITIONS

EVENT = {
    'id': 'evt-1',
    'event_type': 'CONFIG_BACKUP',
    'category': 'config',
    'severity': 'warning',
    'status': 'success',
    'actor_username': 'netadmin',
    'actor_role': 'Administrator',
    'source_ip': '127.0.0.1',
    'target_type': 'device',
    'target_id': 'dev-1',
    'target_name': 'core-sw-01',
    'summary': '备份设备配置',
    'details': {'duration_ms': 120},
    'before': {},
    'after': {},
    'created_at': '2026-12-01T08:00:00Z',
    'request_id': 'req-1',
}


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class FakeConnection:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, sql, params=None):
        return FakeCursor(self._rows)


class AuditRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-audit-event-list'), '/api/netops/audit/events/',
        )
        self.assertEqual(
            reverse('netops-audit-event-detail', kwargs={'pk': 'evt-1'}),
            '/api/netops/audit/events/evt-1/',
        )
        self.assertEqual(
            reverse('netops-audit-event-summary'),
            '/api/netops/audit/events/summary/',
        )
        self.assertEqual(
            reverse('netops-audit-event-options'),
            '/api/netops/audit/events/options/',
        )
        self.assertEqual(
            reverse('netops-audit-event-export'),
            '/api/netops/audit/events/export/',
        )

    def test_all_actions_require_audit_view(self):
        self.assertEqual(NetopsAuditEventViewSet.netops_module, 'core')
        for action in ('list', 'retrieve', 'summary', 'options', 'export'):
            self.assertEqual(
                NetopsAuditEventViewSet.rbac_permissions[action],
                'netops.audit.view',
            )

    def test_permission_is_available_in_core_module(self):
        with override_settings(NETOPS_MODULES=('core',)):
            self.assertTrue(features.permission_enabled('netops.audit.view'))
        with override_settings(NETOPS_MODULES=('inventory',)):
            self.assertFalse(features.permission_enabled('netops.audit.view'))


class AuditRegistryTests(SimpleTestCase):
    def test_permission_is_registered(self):
        codes = {row[0] for row in PERMISSION_DEFINITIONS}
        self.assertIn('netops.audit.view', codes)

    def test_read_roles_can_view_audit(self):
        roles = {role['code']: role for role in BUILTIN_ROLES}
        for code in ('ops-admin', 'security-auditor', 'read-only'):
            with self.subTest(role=code):
                self.assertIn('netops.audit.view', roles[code]['permissions'])


class AuditFilterTests(SimpleTestCase):
    def test_defaults(self):
        filters = audit_ops.normalize_filters({})
        self.assertEqual(filters, {
            'category': 'all', 'severity': 'all', 'status': 'all',
            'time_range': 'all', 'search': '',
            'page': 1, 'page_size': 20,
        })

    def test_trims_and_accepts_values(self):
        filters = audit_ops.normalize_filters({
            'category': ' ipam ', 'severity': 'warning', 'status': 'failed',
            'time_range': '7d', 'search': ' backup ', 'page': '2',
            'page_size': '50',
        })
        self.assertEqual(filters['category'], 'ipam')
        self.assertEqual(filters['search'], 'backup')
        self.assertEqual(filters['page'], 2)
        self.assertEqual(filters['page_size'], 50)

    def test_rejects_invalid_time_range(self):
        with self.assertRaisesMessage(ValueError, '时间范围仅支持'):
            audit_ops.normalize_filters({'time_range': '1y'})

    def test_rejects_invalid_page_and_size(self):
        with self.assertRaisesMessage(ValueError, '页码必须在 1–10000000 之间'):
            audit_ops.normalize_filters({'page': '0'})
        with self.assertRaisesMessage(ValueError, '页码必须是整数'):
            audit_ops.normalize_filters({'page': 'x'})
        with self.assertRaisesMessage(ValueError, '每页条数必须在 1–200 之间'):
            audit_ops.normalize_filters({'page_size': '201'})
        with self.assertRaisesMessage(ValueError, '每页条数必须是整数'):
            audit_ops.normalize_filters({'page_size': 'many'})

    def test_rejects_long_text(self):
        with self.assertRaisesMessage(ValueError, '搜索关键词不能超过 200'):
            audit_ops.normalize_filters({'search': 'x' * 201})
        with self.assertRaisesMessage(ValueError, '分类不能超过 64'):
            audit_ops.normalize_filters({'category': 'x' * 65})


class AuditAggregateTests(SimpleTestCase):
    def test_summarize_counts(self):
        conn = FakeConnection([{
            'total': 120, 'last_24h': 12, 'high_risk': 5, 'failed': 7,
        }])
        data = audit_ops.summarize(conn)
        self.assertEqual(data['total'], 120)
        self.assertEqual(data['last_24h'], 12)
        self.assertEqual(data['high_risk'], 5)
        self.assertEqual(data['failed'], 7)
        self.assertTrue(data['generated_at'].endswith('Z'))

    def test_summarize_handles_empty_table(self):
        conn = FakeConnection([{
            'total': 0, 'last_24h': None, 'high_risk': None, 'failed': None,
        }])
        data = audit_ops.summarize(conn)
        self.assertEqual(data['last_24h'], 0)
        self.assertEqual(data['high_risk'], 0)
        self.assertEqual(data['failed'], 0)

    def test_options_group_counts(self):
        class OptionsConnection:
            def execute(self, sql, params=None):
                if 'category AS value' in sql:
                    return FakeCursor([
                        {'value': 'ipam', 'count': 3},
                        {'value': 'pam', 'count': 1},
                    ])
                if 'severity AS value' in sql:
                    return FakeCursor([{'value': 'warning', 'count': 2}])
                return FakeCursor([{'value': 'success', 'count': 4}])

        data = audit_ops.list_options(OptionsConnection())
        self.assertEqual(data['categories'][0], {'value': 'ipam', 'count': 3})
        self.assertEqual(data['severities'], [{'value': 'warning', 'count': 2}])
        self.assertEqual(data['statuses'], [{'value': 'success', 'count': 4}])


class AuditExportCsvTests(SimpleTestCase):
    def test_export_csv_renders_headers_and_rows(self):
        text = audit_ops.export_csv([EVENT])
        lines = text.splitlines()
        self.assertEqual(lines[0], ','.join(audit_ops.EXPORT_HEADERS))
        self.assertIn('CONFIG_BACKUP', lines[1])
        self.assertIn('备份设备配置', lines[1])
        self.assertIn('netadmin', lines[1])
        self.assertNotIn('\ufeff', text)


class AuditViewTests(SimpleTestCase):
    View = NetopsAuditEventViewSet

    def _request(self, params=None):
        return SimpleNamespace(query_params=params or {})

    def test_list_passes_filters_to_engine(self):
        view = self.View()
        listing = {'items': [EVENT], 'total': 1, 'page': 2, 'page_size': 20}
        with mock.patch(
            'netops.engine.services.audit_service.list_audit_events',
            return_value=listing,
        ) as listing_call:
            response = view.list(self._request({
                'category': 'ipam', 'time_range': '7d', 'search': ' backup ',
                'page': '2',
            }))
        listing_call.assert_called_once_with(
            category='ipam', severity='all', status='all', time_range='7d',
            search='backup', page=2, page_size=20,
        )
        self.assertEqual(response.data['total'], 1)

    def test_list_rejects_invalid_filter(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '时间范围仅支持'):
            view.list(self._request({'time_range': 'year'}))

    def test_retrieve_missing_returns_404(self):
        view = self.View()
        with mock.patch(
            'netops.engine.services.audit_service.get_audit_event',
            return_value=None,
        ):
            with self.assertRaisesMessage(NotFound, '审计事件不存在'):
                view.retrieve(self._request(), 'missing')

    def test_retrieve_returns_event(self):
        view = self.View()
        with mock.patch(
            'netops.engine.services.audit_service.get_audit_event',
            return_value=EVENT,
        ) as getter:
            response = view.retrieve(self._request(), 'evt-1')
        getter.assert_called_once_with('evt-1')
        self.assertEqual(response.data['id'], 'evt-1')

    def test_summary_uses_engine_connection(self):
        view = self.View()

        @contextmanager
        def fake_connection():
            yield FakeConnection([{
                'total': 10, 'last_24h': 2, 'high_risk': 3, 'failed': 1,
            }])

        with mock.patch.object(audit_views, 'engine_connection', fake_connection):
            response = view.summary(self._request())
        self.assertEqual(response.data['total'], 10)
        self.assertEqual(response.data['failed'], 1)

    def test_options_uses_engine_connection(self):
        view = self.View()

        @contextmanager
        def fake_connection():
            yield FakeConnection([{'value': 'ipam', 'count': 3}])

        with mock.patch.object(audit_views, 'engine_connection', fake_connection):
            response = view.options(self._request())
        self.assertEqual(
            response.data,
            {
                'categories': [{'value': 'ipam', 'count': 3}],
                'severities': [{'value': 'ipam', 'count': 3}],
                'statuses': [{'value': 'ipam', 'count': 3}],
            },
        )

    def test_export_adds_bom_and_headers(self):
        view = self.View()
        with mock.patch(
            'netops.engine.services.audit_service.list_audit_events',
            return_value={'items': [EVENT], 'total': 1},
        ):
            response = view.export(self._request({'category': 'config'}))
        content = response.content.decode('utf-8')
        self.assertTrue(content.startswith('\ufeff'))
        self.assertIn('CONFIG_BACKUP', content)
        self.assertIn('备份设备配置', content)
        self.assertEqual(
            response['Content-Disposition'],
            'attachment; filename="netops-audit-events.csv"',
        )
        self.assertEqual(response['X-Total-Count'], '1')

    def test_export_paginates_until_total(self):
        view = self.View()
        first = {'items': [EVENT, {**EVENT, 'id': 'evt-2'}], 'total': 3}
        second = {'items': [{**EVENT, 'id': 'evt-3'}], 'total': 3}
        with mock.patch.object(audit_ops, 'EXPORT_PAGE_SIZE', 2), mock.patch.object(
            audit_ops, 'MAX_EXPORT_ROWS', 5,
        ), mock.patch(
            'netops.engine.services.audit_service.list_audit_events',
            side_effect=[first, second],
        ) as listing_call:
            response = view.export(self._request())
        self.assertEqual(listing_call.call_count, 2)
        self.assertEqual(listing_call.call_args_list[1].kwargs['page'], 2)
        rows = response.content.decode('utf-8').splitlines()
        self.assertEqual(len(rows), 4)
        self.assertEqual(response['X-Export-Limit'], '5')