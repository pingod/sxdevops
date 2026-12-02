"""MAC 地址接入位置定位的单元测试（不访问真实设备与数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import mac_locate_ops
from netops.network import views as network_views
from netops.network.views import IpLocatorViewSet


class FakeConn:
    """最小连接桩：记录 SQL 与参数，返回预置设备行。"""

    def __init__(self, rows=None):
        self.rows = rows if rows is not None else []
        self.sql = ''
        self.params = ()

    def execute(self, sql, params=()):
        self.sql = sql
        self.params = tuple(params)
        return self

    def fetchall(self):
        return list(self.rows)

    def close(self):
        pass


def _engine_result(**overrides):
    result = {
        'query_type': 'mac',
        'target_ip': '192.0.2.20',
        'found': True,
        'ip': '192.0.2.20',
        'related_ips': [
            {
                'ip': '192.0.2.20',
                'source': 'arp',
                'device_id': 'dev-1',
                'device_name': 'access-1',
                'interface_name': 'Vlan10',
                'vlan': '10',
                'site_id': 'site-1',
                'site_name': '测试站点',
                'address_space_id': 'space-1',
                'address_space_name': '办公网',
                'observed_at': '2026-12-02T00:00:00+00:00',
            },
        ],
        'mac': 'aa:bb:cc:dd:ee:ff',
        'mac_display': 'AA:BB:CC:DD:EE:FF',
        'arp_source': {
            'device_id': 'dev-1',
            'device': 'core-1',
            'device_ip': '198.51.100.10',
            'interface': 'Vlan10',
            'vlan': '10',
            'source': 'arp',
            'observed_at': '2026-12-02T00:00:00+00:00',
        },
        'locations': [
            {
                'switch_id': 'dev-2',
                'switch_name': 'access-1',
                'switch_ip': '198.51.100.20',
                'site_id': 'site-1',
                'site_name': '测试站点',
                'port': 'GigabitEthernet1/0/1',
                'vlan': '10',
                'mac_type': 'dynamic',
                'is_uplink': False,
                'uplink_neighbors': [],
                'stop_reason': 'access_port_candidate',
                'observed_at': '2026-12-02T00:00:00+00:00',
                'address_space_id': 'space-1',
                'address_space_name': '办公网',
            },
            {
                'switch_id': 'dev-3',
                'switch_name': 'access-1',
                'switch_ip': '198.51.100.30',
                'site_id': 'site-1',
                'site_name': '测试站点',
                'port': 'GigabitEthernet1/0/24',
                'vlan': '10',
                'mac_type': 'dynamic',
                'is_uplink': True,
                'uplink_neighbors': [
                    {'neighbor_device_id': 'dev-2', 'neighbor_device_name': 'access-1', 'neighbor_port': 'Gi1/0/24'},
                ],
                'stop_reason': 'traced_to_downstream_switch',
                'observed_at': '2026-12-02T00:00:00+00:00',
                'address_space_id': 'space-1',
                'address_space_name': '办公网',
            },
        ],
        'searched_devices': {'arp': ['core-1'], 'mac': ['access-1', 'core-2'], 'lldp': []},
        'trace_steps': [
            {
                'step': 'fdb_lookup',
                'device_id': 'dev-2',
                'device_name': 'access-1',
                'port': 'GigabitEthernet1/0/1',
                'vlan': '10',
                'is_uplink': False,
                'neighbors': [],
                'stop_reason': 'access_port_candidate',
                'observed_at': '2026-12-02T00:00:00+00:00',
            },
        ],
        'elapsed_ms': 12,
        'message': '',
    }
    result.update(overrides)
    return result


class MacNormalizeTests(SimpleTestCase):
    def test_accepts_common_mac_formats(self):
        expected = 'aa:bb:cc:dd:ee:ff'
        for value in (
            'aa:bb:cc:dd:ee:ff',
            'AA-BB-CC-DD-EE-FF',
            'aabb.ccdd.eeff',
            'aabbccddeeff',
            ' aa:bb:cc:dd:ee:ff ',
        ):
            self.assertEqual(mac_locate_ops.normalize_mac(value), expected)

    def test_rejects_bad_mac_values(self):
        for value in (None, '', '   ', 'aa:bb:cc', 'zz:bb:cc:dd:ee:ff', 'a' * 65):
            with self.assertRaisesMessage(ValueError, 'mac'):
                mac_locate_ops.normalize_mac(value)


class AuthorizedDeviceTests(SimpleTestCase):
    def _scope(self, **kwargs):
        from netops.engine.services.rack_scope_service import RackScope

        return mock.patch(
            'netops.engine.services.rack_scope_service.allowed_resource_scope',
            return_value=RackScope(**kwargs),
        )

    def test_legacy_user_without_scope_rows_sees_all_devices(self):
        conn = FakeConn(rows=[{'id': 'dev-1'}, {'id': 'dev-2'}, {'id': ''}])
        with self._scope():
            allowed = mac_locate_ops.resolve_authorized_device_ids(conn, {'id': 'sx-tester'})
        self.assertEqual(allowed, ['dev-1', 'dev-2'])
        self.assertNotIn(' WHERE ', conn.sql)

    def test_restricted_user_without_grants_sees_nothing(self):
        conn = FakeConn(rows=[])
        with self._scope(site_ids=(), device_group_ids=()):
            allowed = mac_locate_ops.resolve_authorized_device_ids(conn, {'id': 'sx-tester'})
        self.assertEqual(allowed, [])
        self.assertIn('1 = 0', conn.sql)

    def test_site_scope_and_requested_site_are_both_applied(self):
        conn = FakeConn(rows=[{'id': 'dev-9'}])
        with self._scope(site_ids=('site-1',), device_group_ids=None):
            allowed = mac_locate_ops.resolve_authorized_device_ids(
                conn, {'id': 'sx-tester'}, 'site-1',
            )
        self.assertEqual(allowed, ['dev-9'])
        self.assertIn('d.site_id', conn.sql)
        self.assertEqual(conn.params.count('site-1'), 4)

    def test_tenant_scope_adds_tenant_filter(self):
        conn = FakeConn(rows=[{'id': 'dev-1'}])
        with self._scope(tenant_id='tenant-default'):
            mac_locate_ops.resolve_authorized_device_ids(conn, {'id': 'sx-tester'})
        self.assertIn('d.tenant_id = ?', conn.sql)
        self.assertIn('tenant-default', conn.params)

    def test_overlong_site_id_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'site_id'):
            mac_locate_ops.resolve_authorized_device_ids(
                FakeConn(), {'id': 'sx-tester'}, 's' * 200,
            )


class LocateOpsTests(SimpleTestCase):
    def _locate(self, result=None, authorized=None, user=None):
        with mock.patch.object(
            mac_locate_ops, 'resolve_authorized_device_ids',
            return_value=authorized if authorized is not None else ['dev-1', 'dev-2'],
        ), mock.patch.object(
            mac_locate_ops, '_service',
        ) as service:
            service.return_value.locate_mac_path.return_value = (
                result if result is not None else _engine_result()
            )
            payload = mac_locate_ops.locate(
                FakeConn(), user if user is not None else {'id': 'sx-tester'},
                'AA-BB-CC-DD-EE-FF',
            )
        return payload, service

    def test_response_is_whitelisted(self):
        payload, _service = self._locate()
        self.assertTrue(payload['found'])
        self.assertEqual(payload['mac'], 'aa:bb:cc:dd:ee:ff')
        self.assertEqual(payload['mac_display'], 'AA:BB:CC:DD:EE:FF')
        self.assertEqual(payload['scope'], {'site_id': '', 'authorized_device_count': 2})
        self.assertEqual(len(payload['locations']), 2)
        self.assertEqual(payload['locations'][0]['stop_reason_label'], '接入端口候选')
        self.assertEqual(payload['locations'][1]['stop_reason_label'], '已追踪到下游交换机')
        self.assertEqual(
            payload['locations'][1]['uplink_neighbors'][0]['neighbor_device_name'], 'access-1',
        )
        self.assertNotIn('switch_ip', payload['locations'][0])
        self.assertNotIn('device_ip', payload['arp_source'])
        self.assertEqual(payload['searched_devices'], {
            'arp': ['core-1'], 'mac': ['access-1', 'core-2'], 'lldp': [],
        })
        self.assertEqual(payload['trace_steps'][0]['stop_reason_label'], '接入端口候选')

    def test_engine_receives_normalized_mac_and_scope(self):
        payload, service = self._locate()
        args, kwargs = service.return_value.locate_mac_path.call_args
        self.assertEqual(args, ('aa:bb:cc:dd:ee:ff',))
        self.assertEqual(kwargs['site_id'], '')
        self.assertEqual(kwargs['authorized_device_ids'], ['dev-1', 'dev-2'])

    def test_requested_site_is_forwarded(self):
        with mock.patch.object(
            mac_locate_ops, 'resolve_authorized_device_ids', return_value=['dev-1'],
        ) as resolver, mock.patch.object(
            mac_locate_ops, '_service',
        ) as service:
            service.return_value.locate_mac_path.return_value = _engine_result()
            payload = mac_locate_ops.locate(
                FakeConn(), {'id': 'sx-tester'}, 'aa:bb:cc:dd:ee:ff', site_id='site-1',
            )
        self.assertEqual(resolver.call_args.args[2], 'site-1')
        self.assertEqual(payload['scope'], {'site_id': 'site-1', 'authorized_device_count': 1})
        self.assertEqual(
            service.return_value.locate_mac_path.call_args.kwargs['site_id'], 'site-1',
        )

    def test_empty_authorized_scope_skips_engine(self):
        with mock.patch.object(
            mac_locate_ops, 'resolve_authorized_device_ids', return_value=[],
        ), mock.patch.object(mac_locate_ops, '_service') as service:
            payload = mac_locate_ops.locate(FakeConn(), {'id': 'sx-tester'}, 'aa:bb:cc:dd:ee:ff')
        service.return_value.locate_mac_path.assert_not_called()
        self.assertFalse(payload['found'])
        self.assertEqual(payload['scope']['authorized_device_count'], 0)
        self.assertIn('没有可检索的设备', payload['message'])

    def test_missing_engine_payload_is_normalized(self):
        payload, _service = self._locate(result={})
        self.assertFalse(payload['found'])
        self.assertEqual(payload['locations'], [])
        self.assertEqual(payload['related_ips'], [])
        self.assertIsNone(payload['arp_source'])
        self.assertEqual(payload['elapsed_ms'], 0)

    def test_long_text_fields_are_truncated(self):
        payload, _service = self._locate(result=_engine_result(
            message='x' * 5000,
            locations=[{**_engine_result()['locations'][0], 'stop_reason': 'y' * 2000}],
        ))
        self.assertEqual(len(payload['message']), mac_locate_ops.MAX_REASON)
        self.assertEqual(len(payload['locations'][0]['stop_reason']), mac_locate_ops.MAX_REASON)
        self.assertEqual(payload['locations'][0]['stop_reason_label'], '')

    def test_engine_error_is_raised_for_view_translation(self):
        with mock.patch.object(
            mac_locate_ops, 'resolve_authorized_device_ids', return_value=['dev-1'],
        ), mock.patch.object(mac_locate_ops, '_service') as service:
            service.return_value.locate_mac_path.side_effect = RuntimeError('boom')
            with self.assertRaises(RuntimeError):
                mac_locate_ops.locate(FakeConn(), {'id': 'sx-tester'}, 'aa:bb:cc:dd:ee:ff')


class LocateMacActionTests(SimpleTestCase):
    def _request(self, data=None, params=None, method='POST'):
        return SimpleNamespace(
            method=method,
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def _connection(self):
        conn = mock.MagicMock()
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return mock.patch.object(
            network_views, 'engine_connection', return_value=manager,
        )

    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-ip-locator-locate-mac'),
            '/api/netops/ip-locator/locate-mac/',
        )

    def test_action_requires_locate_operate(self):
        self.assertEqual(
            IpLocatorViewSet.rbac_permissions['locate_mac'], 'netops.locate.operate',
        )

    def test_missing_mac_is_rejected(self):
        for request in (
            self._request({}),
            self._request({'mac': '   '}),
            self._request(method='GET', params={}),
        ):
            with self.assertRaisesMessage(ValidationError, 'mac 不能为空'):
                IpLocatorViewSet().locate_mac(request)

    def test_post_payload_is_forwarded(self):
        payload = {'mac': 'aa:bb:cc:dd:ee:ff', 'found': False, 'locations': [], 'related_ips': []}
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.mac_locate_ops, 'locate', return_value=payload,
        ) as located, self._connection() as connection, mock.patch.object(
            network_views, 'mirror_event',
        ) as mirrored:
            response = IpLocatorViewSet().locate_mac(
                self._request({'mac': 'AA-BB-CC-DD-EE-FF', 'site_id': 'site-1'}),
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(located.call_args.args[1], {'id': 'sx-tester'})
        self.assertEqual(located.call_args.args[2], 'AA-BB-CC-DD-EE-FF')
        self.assertEqual(located.call_args.kwargs['site_id'], 'site-1')
        connection.assert_called_once()
        self.assertEqual(mirrored.call_args.kwargs['action'], 'netops.locate.mac')
        self.assertEqual(mirrored.call_args.kwargs['metadata']['location_count'], 0)

    def test_get_query_params_are_forwarded(self):
        payload = {'mac': 'aa:bb:cc:dd:ee:ff', 'found': True, 'locations': [{}], 'related_ips': [{}]}
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.mac_locate_ops, 'locate', return_value=payload,
        ) as located, self._connection(), mock.patch.object(
            network_views, 'mirror_event',
        ):
            response = IpLocatorViewSet().locate_mac(
                self._request(method='GET', params={'mac': 'aa:bb:cc:dd:ee:ff', 'site_id': 'site-1'}),
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(located.call_args.args[2], 'aa:bb:cc:dd:ee:ff')
        self.assertEqual(located.call_args.kwargs['site_id'], 'site-1')

    def test_validation_error_is_translated(self):
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.mac_locate_ops, 'locate',
            side_effect=ValueError('mac 必须是 12 位十六进制地址。'),
        ), self._connection():
            with self.assertRaises(ValidationError):
                IpLocatorViewSet().locate_mac(self._request({'mac': 'zz'}))
