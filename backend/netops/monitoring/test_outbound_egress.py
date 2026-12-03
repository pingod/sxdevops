"""出口 IP 观测历史的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import outbound_egress_ops
from netops.monitoring import outbound_views
from netops.monitoring.outbound_views import OutboundEgressEventsView

ROUTE_NAME = 'netops-monitoring-outbound-egress-events'


class _Result:
    def __init__(self, rows=None):
        self._rows = rows or []
        self.sql = ''
        self.params = None

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, rows=None):
        self.result = _Result(rows)
        self.calls = []

    def execute(self, sql, params=None):
        self.result.sql = sql
        self.result.params = params
        self.calls.append((sql, params))
        return self.result


def _row(**overrides):
    payload = {
        'id': 'evt-1',
        'node_id': 'node-1',
        'node_name': 'probe-a',
        'observed_at': '2026-12-01T08:30:00+00:00',
        'previous_ip': '198.51.100.10',
        'confirmed_ip': '198.51.100.11',
        'source_a_ip': '198.51.100.11',
        'source_b_ip': '198.51.100.11',
        'consistent': 't',
        'error_message': '',
        'public_ip_source': 'detected',
        'public_ip_verified': 'true',
        # 引擎内部字段，不应出现在响应里。
        'node_type': 'platform-server',
        'source_ip': '192.0.2.5',
        'tenant_id': 'tenant-should-not-leak',
    }
    payload.update(overrides)
    return payload


def _events(params=None, rows=None):
    conn = _Conn(rows if rows is not None else [_row()])
    return outbound_egress_ops.egress_events(conn, params or {}), conn


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse(ROUTE_NAME),
            '/api/netops/monitoring/outbound-egress-events/',
        )

    def test_requires_monitoring_view(self):
        self.assertEqual(
            OutboundEgressEventsView.required_permissions,
            ('netops.monitoring.view',),
        )

    def test_router_prefix_set_unchanged(self):
        from netops.monitoring.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'monitoring', 'alerts', 'incidents', 'topology', 'wan-links',
                'wan-correlations', 'wan-link-groups', 'wan-reports',
                'outbound-probes', 'metrics', 'collection-plans', 'capacity',
                'telemetry', 'alert-config', 'notification-channels',
                'alert-email-profiles',
            },
        )


class LimitTests(SimpleTestCase):
    def test_default_limit(self):
        payload, conn = _events()
        self.assertEqual(payload['limit'], 50)
        self.assertEqual(conn.result.params, (50,))

    def test_limit_bounds_are_inclusive(self):
        for value in (1, 200):
            payload, conn = _events({'limit': str(value)})
            self.assertEqual(payload['limit'], value)
            self.assertEqual(conn.result.params, (value,))

    def test_invalid_limit_raises_chinese_message(self):
        for value in ('0', '201', 'abc', '  '):
            with self.assertRaisesMessage(ValueError, 'limit 必须是 1 到 200'):
                outbound_egress_ops.normalize_limit({'limit': value})

    def test_empty_limit_uses_default(self):
        self.assertEqual(outbound_egress_ops.normalize_limit({'limit': ''}), 50)


class QueryTests(SimpleTestCase):
    def test_query_shape(self):
        _payload, conn = _events()
        sql = conn.result.sql
        self.assertIn('FROM outbound_egress_ip_events e', sql)
        self.assertIn('LEFT JOIN outbound_probe_nodes n ON n.id = e.node_id', sql)
        self.assertIn('ORDER BY e.observed_at DESC', sql)
        self.assertIn('LIMIT ?', sql)
        self.assertEqual(len(conn.calls), 1)


class ProjectionTests(SimpleTestCase):
    def test_projection_is_whitelisted(self):
        payload, _conn = _events()
        item = payload['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'node_id', 'node_name', 'observed_at', 'previous_ip',
                'confirmed_ip', 'source_a_ip', 'source_b_ip', 'consistent',
                'changed', 'error_message', 'public_ip_source',
                'public_ip_verified',
            },
        )
        self.assertNotIn('node_type', item)
        self.assertNotIn('source_ip', item)
        self.assertNotIn('tenant_id', item)

    def test_values_are_normalized(self):
        payload, _conn = _events()
        item = payload['items'][0]
        self.assertEqual(item['node_name'], 'probe-a')
        self.assertIs(item['consistent'], True)
        self.assertIs(item['public_ip_verified'], True)
        self.assertIs(item['changed'], True)

    def test_boolean_coercion(self):
        for raw, expected in (
            (True, True), ('t', True), ('1', True), ('TRUE', True),
            (False, False), ('f', False), ('0', False), (None, False),
        ):
            payload, _conn = _events(rows=[_row(consistent=raw)])
            self.assertIs(payload['items'][0]['consistent'], expected)

    def test_changed_requires_both_ips(self):
        for previous, confirmed, expected in (
            ('198.51.100.10', '198.51.100.11', True),
            ('198.51.100.10', '198.51.100.10', False),
            ('', '198.51.100.11', False),
            ('198.51.100.10', '', False),
            ('', '', False),
        ):
            payload, _conn = _events(
                rows=[_row(previous_ip=previous, confirmed_ip=confirmed)],
            )
            self.assertIs(payload['items'][0]['changed'], expected)

    def test_total_and_generated_at(self):
        payload, _conn = _events(rows=[_row(), _row(id='evt-2')])
        self.assertEqual(payload['total'], 2)
        self.assertEqual(len(payload['items']), 2)
        self.assertTrue(payload['generated_at'])

    def test_empty_result(self):
        payload, _conn = _events(rows=[])
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['limit'], 50)


class ViewTests(SimpleTestCase):
    def _request(self, params=None):
        return SimpleNamespace(query_params=params or {}, data={})

    def test_success_returns_payload(self):
        payload = {'items': [], 'total': 0, 'limit': 50, 'generated_at': 'now'}
        manager = mock.MagicMock()
        manager.__enter__.return_value = object()
        with mock.patch.object(
            outbound_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            outbound_views.outbound_egress_ops, 'egress_events',
            return_value=payload,
        ) as events:
            response = OutboundEgressEventsView().get(
                self._request({'limit': '10'}),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(events.call_args.args[1], {'limit': '10'})

    def test_invalid_limit_maps_to_400(self):
        manager = mock.MagicMock()
        manager.__enter__.return_value = object()
        with mock.patch.object(
            outbound_views, 'engine_connection', return_value=manager,
        ), mock.patch.object(
            outbound_views.outbound_egress_ops, 'egress_events',
            side_effect=ValueError('limit 必须是 1 到 200 之间的整数。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'limit 必须是'):
                OutboundEgressEventsView().get(self._request({'limit': '0'}))
