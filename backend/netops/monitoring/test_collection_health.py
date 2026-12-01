"""采集分配健康视图单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import collection_health, views as monitoring_views
from netops.monitoring.views import CollectionHealthView


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row(**overrides):
    base = {
        'id': 'asg-1',
        'asset_id': 'dev-1',
        'collector_id': 'collector-1',
        'module_variant_id': 'variant-1',
        'interval_seconds': 60,
        'enabled': 1,
        'last_compiled_at': '2026-12-01T00:00:00+00:00',
        'hostname': '{{HOSTNAME_grfrwwso}}',
        'ip_address': '192.0.2.10',
        'device_health': 'online',
        'collector_name': '本地采集器',
        'collector_code': 'local',
        'collection_status': 'success',
        'last_success_at': _now_iso(),
        'last_attempt_at': _now_iso(),
        'duration_ms': 12.5,
        'consecutive_failures': 0,
        'error_code': '',
    }
    base.update(overrides)
    return base


class _FakeConn:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return self.rows


@contextmanager
def _fake_connection(conn):
    yield conn


class CollectionHealthRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-collection-health'),
            '/api/netops/monitoring/collection-health/',
        )

    def test_route_resolves_to_view(self):
        match = resolve('/api/netops/monitoring/collection-health/')
        self.assertIs(match.func.cls, CollectionHealthView)

    def test_permissions_and_module(self):
        self.assertEqual(CollectionHealthView.netops_module, 'monitoring')
        self.assertEqual(
            CollectionHealthView.required_permissions, ('netops.monitoring.view',),
        )


class CollectionHealthValidationTests(SimpleTestCase):
    def test_page_defaults_and_bounds(self):
        self.assertEqual(collection_health._page({}), (1, 20))
        self.assertEqual(
            collection_health._page({'page': '3', 'page_size': '50'}), (3, 50),
        )
        self.assertEqual(collection_health._page({'limit': '10'}), (1, 10))
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            collection_health._page({'page': '0'})
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            collection_health._page({'page': 'abc'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            collection_health._page({'page_size': '0'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            collection_health._page({'page_size': '201'})

    def test_status_filter(self):
        self.assertEqual(collection_health._status({}), '')
        self.assertEqual(collection_health._status({'status': 'ok'}), 'OK')
        self.assertEqual(collection_health._status({'status': 'FAILED'}), 'FAILED')
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            collection_health._status({'status': 'healthy'})

    def test_collector_id_limit(self):
        self.assertEqual(
            collection_health._collector_id({'collector_id': ' c1 '}), 'c1',
        )
        with self.assertRaisesMessage(ValueError, '不能超过 128'):
            collection_health._collector_id({'collector_id': 'x' * 129})


class CollectionHealthBuildTests(SimpleTestCase):
    def test_classifies_assignment_rows(self):
        rows = [
            _row(),
            _row(id='asg-disabled', enabled=0),
            _row(id='asg-auth', error_code='AUTH_FAILED', collection_status='failed'),
            _row(id='asg-failed', collection_status='failed'),
            _row(id='asg-unknown-error', error_code='SOMETHING_NEW'),
            _row(id='asg-stale', last_success_at='2000-01-01T00:00:00+00:00'),
            _row(id='asg-never', last_success_at=None, collection_status='unknown'),
        ]
        payload = collection_health.build_payload(rows)
        by_id = {item['assignment_id']: item for item in payload['items']}
        self.assertEqual(by_id['asg-1']['status'], 'OK')
        self.assertEqual(by_id['asg-disabled']['status'], 'DISABLED')
        self.assertEqual(by_id['asg-auth']['status'], 'FAILED')
        self.assertEqual(by_id['asg-auth']['error_code'], 'AUTH_FAILED')
        self.assertEqual(by_id['asg-failed']['status'], 'FAILED')
        self.assertEqual(by_id['asg-failed']['error_code'], 'MODULE_ERROR')
        self.assertEqual(by_id['asg-unknown-error']['status'], 'FAILED')
        self.assertEqual(by_id['asg-unknown-error']['error_code'], 'MODULE_ERROR')
        self.assertEqual(by_id['asg-stale']['status'], 'STALE')
        self.assertEqual(by_id['asg-never']['status'], 'UNKNOWN')
        self.assertEqual(by_id['asg-1']['collector_name'], '本地采集器')
        self.assertEqual(by_id['asg-1']['hostname'], '{{HOSTNAME_grfrwwso}}')
        self.assertEqual(by_id['asg-1']['module_variant_id'], 'variant-1')
        self.assertEqual(payload['total'], 7)
        self.assertEqual(
            payload['summary']['by_status'],
            {'OK': 1, 'DISABLED': 1, 'FAILED': 3, 'STALE': 1, 'UNKNOWN': 1},
        )
        self.assertAlmostEqual(payload['summary']['health_ratio'], 1 / 7)

    def test_status_filter_and_pagination(self):
        rows = [
            _row(id=f'asg-{index}', asset_id=f'dev-{index}')
            for index in range(5)
        ]
        payload = collection_health.build_payload(
            rows, status='OK', page=2, page_size=2,
        )
        self.assertEqual(payload['total'], 5)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 2)
        self.assertEqual(len(payload['items']), 2)
        self.assertEqual(
            [item['assignment_id'] for item in payload['items']],
            ['asg-2', 'asg-3'],
        )
        self.assertEqual(payload['summary']['total'], 5)
        self.assertEqual(payload['summary']['healthy'], 5)

    def test_collectors_are_unique_and_sorted(self):
        rows = [
            _row(id='a', collector_id='c2', collector_name='乙采集器', collector_code='b'),
            _row(id='b', collector_id='c1', collector_name='甲采集器', collector_code='a'),
            _row(id='c', collector_id='c2', collector_name='乙采集器', collector_code='b'),
        ]
        payload = collection_health.build_payload(rows)
        self.assertEqual(
            payload['collectors'],
            [
                {'id': 'c2', 'name': '乙采集器'},
                {'id': 'c1', 'name': '甲采集器'},
            ],
        )

    def test_collector_filter_is_passed_to_query(self):
        conn = _FakeConn([_row()])
        payload = collection_health.collection_health(
            conn, {'collector_id': 'collector-1', 'status': 'ok'},
        )
        sql, params = conn.calls[0]
        self.assertIn('WHERE a.collector_id = ?', sql)
        self.assertEqual(params, ('collector-1',))
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['status'], 'OK')

    def test_query_without_filter_uses_empty_params(self):
        conn = _FakeConn([])
        payload = collection_health.collection_health(conn, {})
        sql, params = conn.calls[0]
        self.assertNotIn('WHERE a.collector_id', sql)
        self.assertEqual(params, ())
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['summary']['by_status'], {})


class CollectionHealthViewTests(SimpleTestCase):
    def test_view_returns_payload(self):
        payload = {'items': [], 'total': 0, 'summary': {}, 'collectors': []}
        view = CollectionHealthView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=_fake_connection(_FakeConn([])),
        ), mock.patch.object(
            monitoring_views.collection_health, 'collection_health',
            return_value=payload,
        ):
            response = view.get(SimpleNamespace(query_params={}))
        self.assertEqual(response.data, payload)

    def test_view_translates_validation_error(self):
        view = CollectionHealthView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn([])),
        ):
            with self.assertRaisesMessage(ValidationError, 'page 必须是正整数'):
                view.get(SimpleNamespace(query_params={'page': '0'}))
            with self.assertRaisesMessage(ValidationError, 'status 仅支持'):
                view.get(SimpleNamespace(query_params={'status': 'healthy'}))