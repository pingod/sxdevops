"""路由邻居 SNMP 采集适配层与视图 action 的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import routing_neighbor_ops
from netops.network import views as network_views
from netops.network.views import IpLocatorViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    def __init__(self, device=None):
        self.device = device
        self.events = []
        self.commits = 0

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        self.events.append((normalized, tuple(params)))
        if normalized.startswith('SELECT * FROM devices'):
            return SimpleNamespace(
                fetchone=lambda: dict(self.device) if self.device else None,
            )
        return SimpleNamespace(rowcount=1)

    def commit(self):
        self.commits += 1


def _device(**overrides):
    device = {
        'id': 'd1', 'hostname': 'sw-core-01', 'ip_address': '192.0.2.10',
        'platform': 'cisco_ios', 'snmp_collection_enabled': 1,
    }
    device.update(overrides)
    return device


BGP_RECORD = {
    'protocol': 'bgp', 'neighbor_ip': '198.51.100.1', 'router_id': '10.0.0.1',
    'local_as': 65001, 'remote_as': 65002, 'uptime_seconds': 3600,
    'state': 'Established', 'interface': 'Gi0/1',
}
OSPF_RECORD = {
    'protocol': 'ospf', 'neighbor_ip': '198.51.100.2', 'router_id': '10.0.0.2',
    'state': 'Full', 'priority': 1, 'interface': 'Gi0/2', 'area_id': '0.0.0.1',
}


class RoutingNeighborNormalizeTests(SimpleTestCase):
    def test_protocol_is_restricted(self):
        self.assertEqual(routing_neighbor_ops.normalize_protocol(' BGP '), 'bgp')
        self.assertEqual(routing_neighbor_ops.normalize_protocol('ospf'), 'ospf')
        for value in ('', 'isis', 'rip', None):
            with self.assertRaisesMessage(ValueError, 'bgp 或 ospf'):
                routing_neighbor_ops.normalize_protocol(value)

    def test_bgp_record_is_normalized(self):
        item = routing_neighbor_ops._record('bgp', BGP_RECORD)
        self.assertEqual(item['neighbor_id'], '10.0.0.1')
        self.assertEqual(item['neighbor_ip'], '198.51.100.1')
        self.assertEqual(item['local_interface'], 'Gi0/1')
        self.assertEqual(item['uptime'], '3600')
        self.assertEqual(item['local_as'], 65001)
        self.assertEqual(item['remote_as'], 65002)
        self.assertEqual(item['area_id'], '')

    def test_bgp_record_without_neighbor_ip_is_dropped(self):
        self.assertIsNone(routing_neighbor_ops._record('bgp', {'router_id': '10.0.0.1'}))

    def test_ospf_record_defaults_area(self):
        item = routing_neighbor_ops._record('ospf', OSPF_RECORD)
        self.assertEqual(item['neighbor_id'], '10.0.0.2')
        self.assertEqual(item['area_id'], '0.0.0.1')
        self.assertEqual(item['local_interface'], 'Gi0/2')
        fallback = routing_neighbor_ops._record('ospf', {'neighbor_ip': '198.51.100.9'})
        self.assertEqual(fallback['neighbor_id'], '198.51.100.9')
        self.assertEqual(fallback['area_id'], '0.0.0.0')

    def test_ospf_record_without_identity_is_dropped(self):
        self.assertIsNone(routing_neighbor_ops._record('ospf', {'state': 'Full'}))

    def test_unnormalizable_row_rejects_whole_snapshot(self):
        self.assertIsNone(
            routing_neighbor_ops._normalize_records('bgp', [BGP_RECORD, 'bad']),
        )
        self.assertIsNone(
            routing_neighbor_ops._normalize_records('bgp', [{'router_id': '10.0.0.1'}]),
        )
        self.assertEqual(
            len(routing_neighbor_ops._normalize_records('bgp', [BGP_RECORD])), 1,
        )


class RoutingNeighborCollectTests(SimpleTestCase):
    def _collect(self, conn, result, protocol='bgp'):
        with mock.patch.object(
            routing_neighbor_ops, '_service',
        ) as service, mock.patch(
            'netops.network.routing_neighbor_ops._now_iso', return_value='2026-12-02T10:00:00+08:00',
        ):
            service.return_value.collect_device_routing_neighbors_snmp.return_value = result
            payload = routing_neighbor_ops.collect(conn, 'd1', protocol)
        return payload, service.return_value.collect_device_routing_neighbors_snmp

    def test_success_replaces_previous_facts(self):
        conn = FakeConn(device=_device())
        payload, engine = self._collect(conn, {
            'protocol': 'bgp', 'status': 'success', 'records': [BGP_RECORD],
        })
        self.assertEqual(payload['inserted'], 1)
        self.assertEqual(payload['records'], 1)
        self.assertEqual(payload['protocol'], 'bgp')
        self.assertEqual(payload['device']['hostname'], 'sw-core-01')
        self.assertEqual(engine.call_args.args[1], 'bgp')
        deletes = [
            params for sql, params in conn.events
            if sql.startswith('DELETE FROM routing_neighbors')
        ]
        self.assertEqual(deletes, [('d1', 'bgp')])
        inserts = [
            params for sql, params in conn.events
            if sql.startswith('INSERT INTO routing_neighbors')
        ]
        self.assertEqual(len(inserts), 1)
        self.assertEqual(inserts[0][0], 'd1_bgp_198.51.100.1_Gi0/1')
        self.assertEqual(inserts[0][-1], '2026-12-02T10:00:00+08:00')
        self.assertEqual(conn.commits, 1)

    def test_empty_snapshot_still_replaces_facts(self):
        conn = FakeConn(device=_device())
        payload, _engine = self._collect(conn, {
            'protocol': 'ospf', 'status': 'no_neighbors', 'records': [],
        }, protocol='ospf')
        self.assertEqual(payload['status'], 'no_neighbors')
        self.assertEqual(payload['inserted'], 0)
        self.assertTrue(any(
            sql.startswith('DELETE FROM routing_neighbors') for sql, _params in conn.events
        ))
        self.assertFalse(any(
            sql.startswith('INSERT INTO routing_neighbors') for sql, _params in conn.events
        ))

    def test_duplicate_records_are_collapsed(self):
        conn = FakeConn(device=_device())
        payload, _engine = self._collect(conn, {
            'protocol': 'bgp', 'status': 'success',
            'records': [BGP_RECORD, dict(BGP_RECORD)],
        })
        self.assertEqual(payload['inserted'], 1)

    def test_missing_device_is_not_found(self):
        conn = FakeConn(device=None)
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            routing_neighbor_ops.collect(conn, 'd1', 'bgp')

    def test_blank_device_id_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'device_id'):
            routing_neighbor_ops.collect(FakeConn(device=_device()), '  ', 'bgp')

    def test_invalid_protocol_is_rejected_before_collection(self):
        conn = FakeConn(device=_device())
        with mock.patch.object(routing_neighbor_ops, '_service') as service:
            with self.assertRaisesMessage(ValueError, 'bgp 或 ospf'):
                routing_neighbor_ops.collect(conn, 'd1', 'isis')
        service.assert_not_called()

    def test_engine_failure_is_translated_without_writing(self):
        conn = FakeConn(device=_device())
        with mock.patch.object(routing_neighbor_ops, '_service') as service:
            service.return_value.collect_device_routing_neighbors_snmp.side_effect = (
                RuntimeError('SNMP credentials are not configured')
            )
            with self.assertRaisesMessage(RuntimeError, '路由邻居采集失败') as caught:
                routing_neighbor_ops.collect(conn, 'd1', 'bgp')
        self.assertNotIn('SNMP credentials', str(caught.exception))
        self.assertFalse(any(
            sql.startswith(('DELETE', 'INSERT')) for sql, _params in conn.events
        ))
        self.assertEqual(conn.commits, 0)

    def test_incomplete_snapshot_keeps_previous_facts(self):
        conn = FakeConn(device=_device())
        with mock.patch.object(routing_neighbor_ops, '_service') as service:
            service.return_value.collect_device_routing_neighbors_snmp.return_value = {
                'protocol': 'bgp', 'status': 'partial', 'records': [BGP_RECORD],
            }
            with self.assertRaisesMessage(RuntimeError, '不完整'):
                routing_neighbor_ops.collect(conn, 'd1', 'bgp')
        self.assertFalse(any(
            sql.startswith(('DELETE', 'INSERT')) for sql, _params in conn.events
        ))

    def test_unnormalizable_record_keeps_previous_facts(self):
        conn = FakeConn(device=_device())
        with mock.patch.object(routing_neighbor_ops, '_service') as service:
            service.return_value.collect_device_routing_neighbors_snmp.return_value = {
                'protocol': 'bgp', 'status': 'success', 'records': [{'router_id': '10.0.0.1'}],
            }
            with self.assertRaisesMessage(RuntimeError, '无法识别'):
                routing_neighbor_ops.collect(conn, 'd1', 'bgp')
        self.assertEqual(conn.commits, 0)


class RoutingNeighborActionTests(SimpleTestCase):
    def _request(self, data=None, params=None, method='POST'):
        return SimpleNamespace(
            method=method,
            query_params=params or {},
            data=data or {},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-ip-locator-collect-routing-neighbors', kwargs={'device_id': 'd1'}),
            '/api/netops/ip-locator/routing-neighbors/collect/d1/',
        )

    def test_action_is_registered_for_rbac_surface(self):
        self.assertEqual(
            IpLocatorViewSet.rbac_permissions['collect_routing_neighbors'],
            'netops.locate.operate',
        )
        self.assertEqual(
            IpLocatorViewSet.rbac_permissions['routing_neighbors'],
            'netops.locate.view',
        )

    def test_action_collects_and_mirrors_event(self):
        payload = {
            'device': {'id': 'd1', 'hostname': 'sw-core-01'},
            'protocol': 'bgp', 'status': 'success', 'inserted': 2,
        }
        with mock.patch.object(network_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    network_views.routing_neighbor_ops, 'collect', return_value=payload,
                ) as collected, \
                mock.patch.object(network_views, 'mirror_event') as mirror:
            response = IpLocatorViewSet().collect_routing_neighbors(
                self._request({'protocol': 'BGP'}), device_id='d1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(collected.call_args.args[1:], ('d1', 'bgp'))
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.locate.routing_neighbors')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'd1')

    def test_action_accepts_protocol_from_query_string(self):
        with mock.patch.object(network_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    network_views.routing_neighbor_ops, 'collect',
                    return_value={'device': {}, 'protocol': 'ospf', 'inserted': 0},
                ) as collected, \
                mock.patch.object(network_views, 'mirror_event'):
            IpLocatorViewSet().collect_routing_neighbors(
                self._request(params={'protocol': 'ospf'}), device_id='d1',
            )
        self.assertEqual(collected.call_args.args[1:], ('d1', 'ospf'))

    def test_action_writes_failure_event_and_reraises(self):
        from netops.core.views import NetopsEngineError

        with mock.patch.object(network_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    network_views.routing_neighbor_ops, 'collect',
                    side_effect=RuntimeError('路由邻居采集失败，请检查设备 SNMP 策略、凭据与网络可达性。'),
                ), \
                mock.patch.object(network_views, 'mirror_failure') as failure:
            with self.assertRaises(NetopsEngineError):
                IpLocatorViewSet().collect_routing_neighbors(
                    self._request({'protocol': 'bgp'}), device_id='d1',
                )
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.locate.routing_neighbors')
        self.assertEqual(failure.call_args.kwargs['resource_id'], 'd1')

    def test_action_surfaces_validation_error(self):
        with mock.patch.object(network_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    network_views.routing_neighbor_ops, 'collect',
                    side_effect=ValueError('protocol 仅支持 bgp 或 ospf。'),
                ), \
                mock.patch.object(network_views, 'mirror_failure'):
            with self.assertRaises(ValidationError):
                IpLocatorViewSet().collect_routing_neighbors(
                    self._request({'protocol': 'isis'}), device_id='d1',
                )

    def test_action_surfaces_not_found(self):
        with mock.patch.object(network_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    network_views.routing_neighbor_ops, 'collect',
                    side_effect=LookupError('设备不存在。'),
                ), \
                mock.patch.object(network_views, 'mirror_failure'):
            with self.assertRaises(NotFound):
                IpLocatorViewSet().collect_routing_neighbors(
                    self._request({'protocol': 'bgp'}), device_id='missing',
                )
