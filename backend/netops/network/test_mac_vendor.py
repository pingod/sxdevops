"""MAC 厂商识别与 MAC 定位厂商字段的单元测试（不访问数据库与外部服务）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import mac_locate_ops, mac_vendor_ops
from netops.network.views import IpLocatorViewSet

ENGINE_RESULT = {
    'found': True,
    'ip': '',
    'related_ips': [],
    'arp_source': None,
    'locations': [],
    'trace_steps': [],
    'searched_devices': {'arp': [], 'mac': [], 'lldp': []},
    'elapsed_ms': 1,
    'message': '',
}


def _oui(value):
    return mock.patch(
        'netops.engine.services.oui_lookup.lookup_vendor', return_value=value,
    )


class MacVendorLookupTests(SimpleTestCase):
    def test_normalizes_common_mac_formats(self):
        for value in (
            'aa:bb:cc:dd:ee:ff',
            'AA-BB-CC-DD-EE-FF',
            'aabb.ccdd.eeff',
            'aabbccddeeff',
        ):
            with self.subTest(value=value):
                with _oui('Vendor-X') as lookup:
                    payload = mac_vendor_ops.lookup(value)
                self.assertEqual(payload['mac'], 'aa:bb:cc:dd:ee:ff')
                self.assertEqual(payload['mac_display'], 'AA:BB:CC:DD:EE:FF')
                self.assertEqual(payload['oui'], 'AABBCC')
                self.assertEqual(payload['vendor'], 'Vendor-X')
                self.assertTrue(payload['known'])
                lookup.assert_called_once_with('aabbccddeeff')

    def test_unknown_prefix_is_reported(self):
        with _oui(''):
            payload = mac_vendor_ops.lookup('aa-bb-cc-dd-ee-ff')
        self.assertEqual(payload['vendor'], '')
        self.assertFalse(payload['known'])

    def test_rejects_bad_mac_values(self):
        for value in (None, '', '   ', 'aa:bb:cc', 'zz:bb:cc:dd:ee:ff', 'a' * 65):
            with self.subTest(value=value):
                with self.assertRaisesMessage(ValueError, 'mac'):
                    mac_vendor_ops.lookup(value)

    def test_vendor_text_is_truncated(self):
        with _oui('V' * 200):
            payload = mac_vendor_ops.lookup('aa-bb-cc-dd-ee-ff')
        self.assertEqual(len(payload['vendor']), mac_vendor_ops.MAX_VENDOR_TEXT)


class MacLocateVendorTests(SimpleTestCase):
    def _locate(self, authorized=None, result=None):
        with mock.patch.object(
            mac_locate_ops, 'resolve_authorized_device_ids',
            return_value=['dev-1'] if authorized is None else authorized,
        ), mock.patch.object(mac_locate_ops, '_service') as service:
            service.return_value.locate_mac_path.return_value = (
                dict(ENGINE_RESULT) if result is None else result
            )
            return mac_locate_ops.locate(
                object(), {'id': 'sx-tester'}, 'AA-BB-CC-DD-EE-FF',
            )

    def test_locate_result_includes_vendor(self):
        with _oui('Vendor-X'):
            payload = self._locate(result={**ENGINE_RESULT, 'found': True})
        self.assertEqual(payload['vendor'], 'Vendor-X')
        self.assertEqual(payload['mac'], 'aa:bb:cc:dd:ee:ff')

    def test_locate_without_authorized_devices_still_reports_vendor(self):
        with _oui('Vendor-X'):
            payload = self._locate(authorized=[])
        self.assertFalse(payload['found'])
        self.assertEqual(payload['vendor'], 'Vendor-X')

    def test_locate_vendor_is_empty_when_prefix_is_unknown(self):
        with _oui(''):
            payload = self._locate()
        self.assertEqual(payload['vendor'], '')


class MacVendorActionTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-ip-locator-mac-vendor'),
            '/api/netops/ip-locator/mac-vendor/',
        )

    def test_requires_locate_view_permission(self):
        self.assertEqual(
            IpLocatorViewSet.rbac_permissions['mac_vendor'],
            'netops.locate.view',
        )

    def test_missing_mac_is_rejected(self):
        for params in ({}, {'mac': '   '}):
            request = SimpleNamespace(query_params=params, data={})
            with self.assertRaisesMessage(ValidationError, 'mac 不能为空'):
                IpLocatorViewSet().mac_vendor(request)

    def test_view_returns_lookup_payload(self):
        request = SimpleNamespace(
            query_params={'mac': 'AA-BB-CC-DD-EE-FF'}, data={},
        )
        payload = {
            'mac': 'aa:bb:cc:dd:ee:ff', 'mac_display': 'AA:BB:CC:DD:EE:FF',
            'oui': 'AABBCC', 'vendor': 'Vendor-X', 'known': True,
        }
        with mock.patch.object(
            mac_vendor_ops, 'lookup', return_value=payload,
        ) as lookup:
            response = IpLocatorViewSet().mac_vendor(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['vendor'], 'Vendor-X')
        lookup.assert_called_once_with('AA-BB-CC-DD-EE-FF')
