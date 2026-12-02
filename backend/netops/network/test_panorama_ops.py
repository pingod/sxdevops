"""设备全息视图：参数校验、列表裁剪、路由与视图单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import panorama_ops
from netops.network import views as network_views
from netops.network.views import DevicePanoramaView


def _preview():
    return {
        'arp': [{'ip': '192.0.2.20', 'mac': '0000-0000-0001', 'interface': 'Gi0/1', 'vlan': '10', 'observed_at': '2026-12-02T00:00:00+00:00'}],
        'arp_total': 1,
        'arp_page': 1,
        'arp_page_size': 10,
        'arp_total_pages': 1,
        'mac': [{'mac': '0000-0000-0002', 'interface': 'Gi0/2', 'vlan': '20', 'type': 'dynamic', 'last_updated': '2026-12-02T00:00:00+00:00'}],
        'mac_total': 1,
        'mac_page': 1,
        'mac_page_size': 10,
        'mac_total_pages': 1,
        'limit': 10,
    }


def _panorama(l3_count=2, neighbor_count=1):
    return {
        'asset_identity': {
            'device_id': 'd1',
            'hostname': 'edge-sw',
            'canonical_mgmt_ip': '192.0.2.10',
            'site_name': '测试站点',
        },
        'l3_interfaces': [
            {
                'interface_name': f'Vlan{index}',
                'ip_address': f'192.0.2.{index}',
                'prefix_length': 24,
                'vrf': 'default',
                'admin_status': 'up',
                'oper_status': 'up',
                'description': '',
                'source': 'interfaces',
            }
            for index in range(l3_count)
        ],
        'target_port_diagnostics': {
            'interface_name': 'Gi0/1',
            'admin_status': 'up',
            'oper_status': 'up',
            'speed_bps': 1000000000,
        },
        'arp_mac_preview': _preview(),
        'topology_neighbors': [
            {
                'local_port': 'Gi0/1',
                'peer_device_id': f'peer-{index}',
                'peer_hostname': f'peer-{index}',
                'peer_port': 'Gi0/2',
                'protocol': 'lldp',
                'last_seen': '2026-12-02T00:00:00+00:00',
            }
            for index in range(neighbor_count)
        ],
    }


class _FakeService:
    def __init__(self, result=None):
        self.result = result if result is not None else _panorama()
        self.calls = []

    def get_device_holographic_panorama(self, device_id, **kwargs):
        self.calls.append((device_id, kwargs))
        return self.result


def _call(fake, device_id='d1', params=None):
    with mock.patch.object(
        panorama_ops, 'engine_connection',
    ) as connection, mock.patch.object(
        panorama_ops, '_service', return_value=fake,
    ):
        connection.return_value.__enter__.return_value = SimpleNamespace()
        return panorama_ops.get_device_panorama(device_id, params or {})


class PanoramaOpsTests(SimpleTestCase):
    def test_defaults_are_passed_to_engine(self):
        fake = _FakeService()
        payload = _call(fake)
        device_id, kwargs = fake.calls[0]
        self.assertEqual(device_id, 'd1')
        self.assertEqual(kwargs['highlight_port'], '')
        self.assertEqual(kwargs['arp_mac_filter'], '')
        self.assertEqual(kwargs['arp_page'], 1)
        self.assertEqual(kwargs['arp_page_size'], 10)
        self.assertEqual(kwargs['mac_page'], 1)
        self.assertEqual(kwargs['mac_page_size'], 10)
        self.assertIn('conn', kwargs)
        self.assertTrue(payload['asset_identity']['hostname'])

    def test_custom_params_are_passed(self):
        fake = _FakeService()
        _call(fake, params={
            'highlight_port': 'Gi0/1',
            'q': '0000-0000',
            'arp_page': '2',
            'arp_page_size': '50',
            'mac_page': '3',
            'mac_page_size': '20',
        })
        kwargs = fake.calls[0][1]
        self.assertEqual(kwargs['highlight_port'], 'Gi0/1')
        self.assertEqual(kwargs['arp_mac_filter'], '0000-0000')
        self.assertEqual(kwargs['arp_page'], 2)
        self.assertEqual(kwargs['arp_page_size'], 50)
        self.assertEqual(kwargs['mac_page'], 3)
        self.assertEqual(kwargs['mac_page_size'], 20)

    def test_rejects_invalid_paging(self):
        with self.assertRaisesMessage(ValueError, 'ARP 页码必须是整数'):
            _call(_FakeService(), params={'arp_page': 'x'})
        with self.assertRaisesMessage(ValueError, 'ARP 每页条数必须在'):
            _call(_FakeService(), params={'arp_page_size': 500})
        with self.assertRaisesMessage(ValueError, 'MAC 页码必须在'):
            _call(_FakeService(), params={'mac_page': 0})
        with self.assertRaisesMessage(ValueError, 'MAC 每页条数必须在'):
            _call(_FakeService(), params={'mac_page_size': 0})

    def test_missing_device_raises_lookup(self):
        fake = _FakeService()
        fake.result = None
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            _call(fake)

    def test_caps_l3_interfaces(self):
        fake = _FakeService(_panorama(l3_count=1005))
        payload = _call(fake)
        self.assertEqual(len(payload['l3_interfaces']), panorama_ops.MAX_L3_INTERFACES)
        self.assertEqual(payload['l3_total'], 1005)
        self.assertTrue(payload['l3_truncated'])

    def test_caps_neighbors(self):
        fake = _FakeService(_panorama(neighbor_count=150))
        payload = _call(fake)
        self.assertEqual(
            len(payload['topology_neighbors']), panorama_ops.MAX_NEIGHBORS,
        )

    def test_payload_contract(self):
        payload = _call(_FakeService())
        self.assertEqual(
            set(payload),
            {
                'asset_identity', 'l3_interfaces', 'l3_total', 'l3_truncated',
                'target_port_diagnostics', 'arp_mac_preview', 'topology_neighbors',
            },
        )
        preview = payload['arp_mac_preview']
        for key in (
            'arp', 'arp_total', 'arp_page', 'arp_page_size', 'arp_total_pages',
            'mac', 'mac_total', 'mac_page', 'mac_page_size', 'mac_total_pages',
            'limit',
        ):
            self.assertIn(key, preview)
        self.assertEqual(payload['target_port_diagnostics']['interface_name'], 'Gi0/1')


class PanoramaRouteTests(SimpleTestCase):
    def test_route_is_registered(self):
        self.assertEqual(
            reverse('netops-ipam-device-panorama', args=['d1']),
            '/api/netops/ipam/device-panorama/d1/',
        )
        match = resolve('/api/netops/ipam/device-panorama/d1/')
        self.assertIs(match.func.cls, DevicePanoramaView)

    def test_permission(self):
        self.assertEqual(DevicePanoramaView.required_permissions, ('netops.locate.view',))
        self.assertEqual(DevicePanoramaView.netops_module, 'ipam')


class PanoramaViewTests(SimpleTestCase):
    def _request(self, params=None):
        return SimpleNamespace(query_params=params or {}, data={})

    def test_view_returns_payload(self):
        payload = {'asset_identity': {'device_id': 'd1'}}
        with mock.patch.object(
            network_views.panorama_ops, 'get_device_panorama', return_value=payload,
        ) as get:
            response = DevicePanoramaView().get(
                self._request({'arp_page': '2'}), device_id='d1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(get.call_args.args[0], 'd1')
        self.assertEqual(get.call_args.args[1]['arp_page'], '2')

    def test_view_translates_missing_device(self):
        with mock.patch.object(
            network_views.panorama_ops, 'get_device_panorama',
            side_effect=LookupError('设备不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DevicePanoramaView().get(self._request(), device_id='d1')