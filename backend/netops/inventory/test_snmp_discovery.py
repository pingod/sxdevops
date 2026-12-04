"""设备 SNMP 硬件发现交接状态的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import snmp_discovery_ops
from netops.inventory.views import DeviceViewSet

DEVICE_ID = 'dev-1'
URL = f'/api/netops/devices/{DEVICE_ID}/snmp-discovery/'


def _device(**overrides):
    payload = {
        'id': DEVICE_ID,
        'vendor': ' huawei ',
        'platform': 'huawei_vrp',
        'model': 'S5731',
        'serial_number': 'SN123',
        'sn': 'SN-OLD',
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def _discover(device):
    with mock.patch.object(snmp_discovery_ops, 'Device') as model:
        model.objects.filter.return_value.first.return_value = device
        return snmp_discovery_ops.discover(DEVICE_ID)


class RouteTests(SimpleTestCase):
    def test_snmp_discovery_route_reverses(self):
        self.assertEqual(
            reverse('netops-device-snmp-discovery', args=[DEVICE_ID]),
            URL,
        )

    def test_snmp_discovery_requires_device_view(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['snmp_discovery'],
            'netops.device.view',
        )


class DiscoverTests(SimpleTestCase):
    def test_missing_device_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '设备不存在。'):
            _discover(None)

    def test_returns_delegated_status_and_identity(self):
        payload = _discover(_device())
        self.assertEqual(payload, {
            'device_id': DEVICE_ID,
            'status': 'delegated_to_librenms',
            'reason': '硬件发现与轮询由绑定的 LibreNMS 运行时负责',
            'identity': {
                'vendor': 'huawei',
                'platform': 'huawei_vrp',
                'model': 'S5731',
            },
            'serial_number': 'SN123',
            'metrics': {},
            'interface': {},
            'exporter_module': {},
        })

    def test_serial_number_falls_back_to_sn(self):
        payload = _discover(_device(serial_number='', sn=' SN-ONLY '))
        self.assertEqual(payload['serial_number'], 'SN-ONLY')

    def test_missing_identity_fields_become_empty_strings(self):
        payload = _discover(_device(vendor='', platform='', model='', serial_number='', sn=''))
        self.assertEqual(payload['identity'], {'vendor': '', 'platform': '', 'model': ''})
        self.assertEqual(payload['serial_number'], '')

    def test_does_not_expose_credentials_or_addresses(self):
        payload = _discover(_device(
            ip_address='192.0.2.10',
            credential_id='cred-1',
            snmp_credential_id='cred-2',
        ))
        self.assertEqual(
            sorted(payload),
            [
                'device_id', 'exporter_module', 'identity', 'interface',
                'metrics', 'reason', 'serial_number', 'status',
            ],
        )


class ViewTests(SimpleTestCase):
    def _call(self, result=None, error=None):
        view = DeviceViewSet()
        view.request = SimpleNamespace(method='GET', query_params={})
        with mock.patch.object(
            snmp_discovery_ops, 'discover',
            return_value=result,
            side_effect=error,
        ) as discover_call:
            response = view.snmp_discovery(view.request, pk=DEVICE_ID)
        return response, discover_call

    def test_view_returns_payload(self):
        payload = {'device_id': DEVICE_ID, 'status': 'delegated_to_librenms'}
        response, call = self._call(result=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        call.assert_called_once_with(DEVICE_ID)

    def test_view_maps_missing_device_to_404(self):
        with self.assertRaisesMessage(NotFound, '设备不存在。'):
            self._call(error=LookupError('设备不存在。'))

    def test_view_maps_unexpected_error_to_engine_error(self):
        response_error = RuntimeError('boom')
        with self.assertRaises(Exception) as ctx:
            self._call(error=response_error)
        self.assertEqual(ctx.exception.status_code, 502)
