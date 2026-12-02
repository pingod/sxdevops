"""设备采集状态与熔断浏览单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import collection_status_ops, views as monitoring_views
from netops.monitoring.views import (
    CollectionStatusSummaryView,
    CollectionStatusView,
)

SERVICE = 'netops.engine.services.collection_status_service'


def _row(**overrides):
    base = {
        'device_id': 'dev-1',
        'hostname': 'edge-1',
        'ip_address': '192.0.2.10',
        'site_id': 'site-1',
        'site_name': '示例站点',
        'collector': 'snmp_metrics',
        'status': 'success',
        'effective_status': 'success',
        'transport': 'snmp',
        'source': 'scheduler',
        'circuit_state': 'closed',
        'failure_class': '',
        'last_attempt_at': '2026-12-02T00:00:00+00:00',
        'last_success_at': '2026-12-02T00:00:00+00:00',
        'last_failure_at': '',
        'next_retry_at': '',
        'updated_at': '2026-12-02T00:00:00+00:00',
        'duration_ms': 12.5,
        'consecutive_failures': 0,
        'coverage_total': 10,
        'coverage_supported': 9,
        'error_code': '',
        'error_message': '',
        'age_seconds': 30,
        'stale_after_seconds': 180,
        'metadata': {'password': 'should-not-leak', 'note': 'x'},
        'tenant_id': 'tenant-secret',
    }
    base.update(overrides)
    return base


class _FakeConn:
    def __init__(self, scope_rows=None):
        self.scope_rows = scope_rows or []
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return self.scope_rows


@contextmanager
def _fake_connection(conn):
    yield conn


class CollectionStatusRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-collection-status'),
            '/api/netops/monitoring/collection-status/',
        )
        self.assertEqual(
            reverse('netops-monitoring-collection-status-summary'),
            '/api/netops/monitoring/collection-status/summary/',
        )

    def test_routes_resolve_to_views(self):
        self.assertIs(
            resolve('/api/netops/monitoring/collection-status/').func.cls,
            CollectionStatusView,
        )
        self.assertIs(
            resolve(
                '/api/netops/monitoring/collection-status/summary/',
            ).func.cls,
            CollectionStatusSummaryView,
        )

    def test_permissions_and_module(self):
        for view in (CollectionStatusView, CollectionStatusSummaryView):
            self.assertEqual(view.netops_module, 'monitoring')
            self.assertEqual(
                view.required_permissions, ('netops.monitoring.view',),
            )


class CollectionStatusValidationTests(SimpleTestCase):
    def test_page_defaults_and_bounds(self):
        self.assertEqual(collection_status_ops.page_params({}), (1, 50))
        self.assertEqual(
            collection_status_ops.page_params({'page': '2', 'page_size': '100'}),
            (2, 100),
        )
        self.assertEqual(
            collection_status_ops.page_params({'limit': '10'}), (1, 10),
        )
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            collection_status_ops.page_params({'page': '0'})
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            collection_status_ops.page_params({'page': 'abc'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            collection_status_ops.page_params({'page_size': '201'})

    def test_status_and_circuit_choices(self):
        self.assertEqual(
            collection_status_ops._choice(
                {}, 'status', collection_status_ops.STATUSES, 'status',
            ),
            '',
        )
        self.assertEqual(
            collection_status_ops._choice(
                {'status': 'STALE'}, 'status',
                collection_status_ops.STATUSES, 'status',
            ),
            'stale',
        )
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            collection_status_ops._choice(
                {'status': 'healthy'}, 'status',
                collection_status_ops.STATUSES, 'status',
            )
        with self.assertRaisesMessage(ValueError, 'circuit 仅支持'):
            collection_status_ops._choice(
                {'circuit': 'half-open'}, 'circuit',
                collection_status_ops.CIRCUITS, 'circuit',
            )


class CollectionStatusListTests(SimpleTestCase):
    def _list(self, rows, params=None, scope=None):
        conn = _FakeConn()
        scope = scope if scope is not None else SimpleNamespace(
            tenant_id=None, site_ids=None, device_group_ids=None,
        )
        with mock.patch.object(
            collection_status_ops, '_scope', return_value=scope,
        ), mock.patch(
            f'{SERVICE}.list_collection_status', return_value=rows,
        ) as service:
            payload = collection_status_ops.list_status(conn, {}, params or {})
        return payload, service

    def test_whitelist_fields_and_no_metadata_leak(self):
        payload, _service = self._list([_row()])
        item = payload['items'][0]
        self.assertEqual(item['device_id'], 'dev-1')
        self.assertEqual(item['effective_status'], 'success')
        self.assertEqual(item['circuit_state'], 'closed')
        self.assertEqual(item['coverage_supported'], 9)
        self.assertNotIn('metadata', item)
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('password', str(item))
        self.assertNotIn('tenant-secret', str(item))

    def test_unrestricted_scope_passes_none_and_reports_unlimited(self):
        payload, service = self._list([_row()])
        kwargs = service.call_args.kwargs
        self.assertIsNone(kwargs['site_ids'])
        self.assertIsNone(kwargs['device_group_ids'])
        self.assertFalse(payload['scope_limited'])

    def test_restricted_scope_is_forwarded(self):
        scope = SimpleNamespace(
            tenant_id='tenant-1', site_ids=('site-1',),
            device_group_ids=('group-1',),
        )
        payload, service = self._list([_row()], scope=scope)
        kwargs = service.call_args.kwargs
        self.assertEqual(kwargs['site_ids'], ('site-1',))
        self.assertEqual(kwargs['device_group_ids'], ('group-1',))
        self.assertTrue(payload['scope_limited'])

    def test_status_filter_and_summary(self):
        rows = [
            _row(device_id='dev-1', collector='snmp_metrics'),
            _row(
                device_id='dev-2', collector='arp', effective_status='failed',
                circuit_state='open', consecutive_failures=5,
            ),
            _row(
                device_id='dev-2', collector='mac_table',
                effective_status='stale',
            ),
        ]
        payload, _service = self._list(rows, {'status': 'failed'})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['collector'], 'arp')
        self.assertEqual(payload['summary']['by_status'], {'failed': 1})
        self.assertEqual(payload['summary']['by_circuit'], {'open': 1})
        self.assertEqual(payload['collectors'], [{'id': 'arp', 'name': 'arp'}])

    def test_circuit_filter(self):
        rows = [
            _row(device_id='dev-1', circuit_state='closed'),
            _row(device_id='dev-2', circuit_state='backoff'),
            _row(device_id='dev-3', circuit_state='open'),
        ]
        payload, _service = self._list(rows, {'circuit': 'open'})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['device_id'], 'dev-3')

    def test_keyword_matches_hostname_ip_device_and_site(self):
        rows = [
            _row(device_id='dev-1', hostname='edge-core-1'),
            _row(device_id='dev-2', hostname='edge-2', ip_address='198.51.100.9'),
            _row(device_id='sw-3', hostname='core-3', site_name='分支机房'),
        ]
        self.assertEqual(
            self._list(rows, {'q': 'core'})[0]['total'], 2,
        )
        self.assertEqual(
            self._list(rows, {'q': '198.51.100'})[0]['total'], 1,
        )
        self.assertEqual(
            self._list(rows, {'q': 'sw-3'})[0]['total'], 1,
        )
        self.assertEqual(
            self._list(rows, {'q': '分支'})[0]['total'], 1,
        )

    def test_failing_device_count_deduplicates(self):
        rows = [
            _row(device_id='dev-1', effective_status='failed'),
            _row(device_id='dev-1', collector='arp', effective_status='stale'),
            _row(device_id='dev-2', collector='arp', effective_status='success'),
        ]
        payload, _service = self._list(rows)
        self.assertEqual(payload['summary']['total'], 3)
        self.assertEqual(payload['summary']['device_count'], 2)
        self.assertEqual(payload['summary']['failing_device_count'], 1)

    def test_pagination_slices_filtered_records(self):
        rows = [
            _row(device_id=f'dev-{index}') for index in range(5)
        ]
        payload, _service = self._list(rows, {'page': '2', 'page_size': '2'})
        self.assertEqual(payload['total'], 5)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(
            [item['device_id'] for item in payload['items']],
            ['dev-2', 'dev-3'],
        )

    def test_collector_and_device_filters_are_forwarded(self):
        _payload, service = self._list(
            [_row()], {'collector': 'arp', 'device_id': 'dev-1', 'site_id': 'site-1'},
        )
        kwargs = service.call_args.kwargs
        self.assertEqual(kwargs['collector'], 'arp')
        self.assertEqual(kwargs['device_id'], 'dev-1')
        self.assertEqual(kwargs['site_id'], 'site-1')

    def test_invalid_status_raises_before_query(self):
        with mock.patch(
            f'{SERVICE}.list_collection_status',
        ) as service:
            with self.assertRaisesMessage(ValueError, 'status 仅支持'):
                collection_status_ops.list_status(
                    _FakeConn(), {}, {'status': 'healthy'},
                )
            service.assert_not_called()


class CollectionStatusSummaryTests(SimpleTestCase):
    def test_summary_normalizes_counts(self):
        scope = SimpleNamespace(
            tenant_id=None, site_ids=None, device_group_ids=None,
        )
        data = {
            'total': 3,
            'by_status': {'success': 2, 'failed': 1},
            'by_collector': {'arp': {'success': 1, 'failed': 1}},
            'sweeps': {'arp': {'cursor_position': 12}},
            'queues': {'arp': {'pending': 4, 'total': 4}},
        }
        with mock.patch.object(
            collection_status_ops, '_scope', return_value=scope,
        ), mock.patch(
            f'{SERVICE}.collection_status_summary', return_value=data,
        ) as service:
            payload = collection_status_ops.status_summary(_FakeConn(), {})
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['by_status'], {'success': 2, 'failed': 1})
        self.assertEqual(payload['by_collector']['arp']['failed'], 1)
        self.assertEqual(payload['sweeps']['arp']['cursor_position'], 12)
        self.assertEqual(payload['queues']['arp']['total'], 4)
        self.assertFalse(payload['scope_limited'])
        service.assert_called_once()

    def test_summary_handles_missing_sections(self):
        scope = SimpleNamespace(
            tenant_id='tenant-1', site_ids=(), device_group_ids=(),
        )
        with mock.patch.object(
            collection_status_ops, '_scope', return_value=scope,
        ), mock.patch(
            f'{SERVICE}.collection_status_summary', return_value={},
        ):
            payload = collection_status_ops.status_summary(_FakeConn(), {})
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['by_status'], {})
        self.assertEqual(payload['by_collector'], {})
        self.assertEqual(payload['sweeps'], {})
        self.assertEqual(payload['queues'], {})
        self.assertTrue(payload['scope_limited'])


class CollectionStatusViewTests(SimpleTestCase):
    def test_list_view_returns_payload(self):
        payload = {'items': [], 'total': 0}
        view = CollectionStatusView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            monitoring_views, 'collection_status_ops',
        ) as ops, mock.patch.object(
            CollectionStatusView, 'netops_user', return_value={'id': 'sx-demo'},
        ):
            ops.list_status.return_value = payload
            response = view.get(SimpleNamespace(query_params={}))
        self.assertEqual(response.data, payload)
        self.assertEqual(ops.list_status.call_args.args[2], {})

    def test_list_view_translates_validation_error(self):
        view = CollectionStatusView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            CollectionStatusView, 'netops_user', return_value={'id': 'sx-demo'},
        ):
            with self.assertRaisesMessage(ValidationError, 'page 必须是正整数'):
                view.get(SimpleNamespace(query_params={'page': '0'}))

    def test_summary_view_returns_payload(self):
        payload = {'total': 0, 'by_status': {}}
        view = CollectionStatusSummaryView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            monitoring_views, 'collection_status_ops',
        ) as ops, mock.patch.object(
            CollectionStatusSummaryView, 'netops_user',
            return_value={'id': 'sx-demo'},
        ):
            ops.status_summary.return_value = payload
            response = view.get(SimpleNamespace())
        self.assertEqual(response.data, payload)
