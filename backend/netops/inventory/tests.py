"""Wave 1 凭据/设备接口的单元测试（不访问 nexora 数据库）。"""
from types import SimpleNamespace

from django.test import SimpleTestCase

from netops.inventory.urls import router
from netops.inventory.views import (
    CREDENTIAL_FIELDS,
    DEVICE_ORDERING,
    DEVICE_WRITE_FIELDS,
    _device_payload,
    _payload_fields,
)


class InventoryRouterTests(SimpleTestCase):
    def test_wave1_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'credentials', 'devices', 'tags'})


class PayloadWhitelistTests(SimpleTestCase):
    def test_credential_payload_drops_unknown_fields(self):
        fields = _payload_fields(
            {'credential_name': 'core', 'password': 'x', 'is_admin': True},
            CREDENTIAL_FIELDS,
        )
        self.assertEqual(fields, {'credential_name': 'core', 'password': 'x'})

    def test_device_payload_drops_unknown_fields(self):
        fields = _payload_fields(
            {'hostname': 'sw1', 'ip_address': '10.0.0.1', 'current_config': 'secret'},
            DEVICE_WRITE_FIELDS,
        )
        self.assertEqual(fields, {'hostname': 'sw1', 'ip_address': '10.0.0.1'})

    def test_device_ordering_is_whitelisted(self):
        self.assertIn('hostname', DEVICE_ORDERING)
        self.assertNotIn('current_config', DEVICE_ORDERING)


class DevicePayloadTests(SimpleTestCase):
    def _device(self, **overrides):
        values = {
            'id': 'dev-1', 'hostname': 'sw1', 'ip_address': '10.0.0.1',
            'platform': 'cisco_ios', 'platform_profile_id': '', 'vendor': 'cisco', 'model': 'C9300',
            'sn': 'SN1', 'serial_number': '', 'status': 'online', 'role': 'core',
            'site': 'A', 'site_id': '', 'rack_id': '', 'device_type_id': '',
            'device_category': 'network', 'function': '', 'zone': 'Unknown',
            'lifecycle_status': 'production', 'criticality': 'P1',
            'management_port': 22, 'snmp_port': 161,
            'credential_id': 'cred-1', 'admin_credential_id': '',
            'snmp_credential_id': '', 'monitoring_enabled': 1,
            'config_backup_enabled': 1, 'last_discovered': '',
            'source_type': 'manual', 'onboarding_status': 'active',
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def test_device_payload_exposes_credential_reference_not_secret(self):
        payload = _device_payload(self._device())
        self.assertEqual(payload['credential_id'], 'cred-1')
        self.assertNotIn('password', payload)
        self.assertNotIn('current_config', payload)
        self.assertTrue(payload['monitoring_enabled'])
        self.assertEqual(payload['platform_profile_id'], '')

    def test_device_payload_normalizes_flags_to_boolean(self):
        payload = _device_payload(self._device(monitoring_enabled=0))
        self.assertFalse(payload['monitoring_enabled'])
        self.assertTrue(payload['config_backup_enabled'])