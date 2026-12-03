"""设备硬件发现诊断的单元测试（不访问真实设备与数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import hardware_diagnostic_ops as ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet


def _sensor(**overrides):
    row = {
        'sensor_id': 'fan.1.state',
        'sensor_class': 'fan',
        'poller_type': 'nexora_snmp',
        'source': 'librenms_rule',
        'source_type': 'librenms_rule',
        'rule_version': 'v8',
        'data_origin': 'snmp',
        'sensor_type': 'component_state',
        'sensor_descr': 'Fan 1',
        'group': 'fan',
        'sensor_current': 0,
        'unit': '',
        'states': {'0': 'ok', '1': 'failed'},
        'thresholds': {},
        'quality': 'good',
        'value_status': 'available',
        'freshness': 'fresh',
        'sample_age_seconds': 30.0,
        'observed_at': '2026-01-01T00:00:00+00:00',
        'poll_interval_seconds': 300,
        'registered_poll_interval_seconds': 300,
        'enabled': True,
        'lifecycle_status': 'active',
        'discovery_status': 'present',
        'missing_success_count': 0,
        'presence_status': 'present',
        'first_seen': '2025-12-01T00:00:00+00:00',
        'last_seen': '2026-01-01T00:00:00+00:00',
        'active': True,
        # 以下字段不应出现在响应里
        'raw_value': 'must-not-leak',
        'sensor_oid': '1.3.6.1.4.1.9999.1',
        'source_path': 'resources/hidden.yaml',
        'source_commit': 'deadbeef',
        'device_id': 'device-1',
    }
    row.update(overrides)
    return row


def _engine_result(**overrides):
    result = {
        'source': 'nexora_snmp',
        'state': 'available',
        'message': '已读取 Nexora 本地 LibreNMS 规则驱动的 SNMP 硬件库存',
        'generated_at': '2026-01-01T00:00:00+00:00',
        'matched_device_id': 'device-1',
        'matched_hostname': '192.0.2.10',
        'binding': {'instance_id': 'libre-1'},
        'identity': {
            'hostname': 'sw-1',
            'display': 'sw-1',
            'os': 'ios_xe',
            'version': '17.3',
            'hardware': 'C9300',
            'sysObjectID': '1.3.6.1.4.1.9',
        },
        'collection': {
            'engine_status': 'local',
            'sample_status': 'available',
            'export_status': 'unverified',
            'sync_status': 'not_applicable',
            'last_discovered': '2026-01-01T00:00:00+00:00',
            'last_polled': '2026-01-01T00:05:00+00:00',
            'poll_interval_seconds': 300,
            'stale_after_seconds': 900,
            'secret_token': 'must-not-leak',
        },
        'capabilities': [{
            'source_type': 'librenms_rule',
            'component_class': 'fan',
            'status': 'success',
            'last_status': 'success',
            'coverage_complete': True,
            'active_sensor_count': 1,
            'last_discovered_count': 1,
            'rule_version': 'v8',
            'source_commit': 'abc123',
            'discovery_version': 'nexora-librenms-rules-hardware-v8',
            'artifact_version': 'v8',
            'source_path': 'resources/rule.yaml',
            'last_attempt_at': '2026-01-01T00:00:00+00:00',
            'last_success_at': '2026-01-01T00:00:00+00:00',
            'reason_code': '',
            'reason': 'ok',
            'credential_id': 'must-not-leak',
        }],
        'metric_summary': [{
            'key': 'librenms_rule:fan',
            'source': 'librenms_rule',
            'source_type': 'librenms_rule',
            'component_class': 'fan',
            'measurement_type': 'component_state',
            'unit': '',
            'entity_count': 1,
            'enabled_count': 1,
            'active_count': 1,
            'value_count': 1,
            'fresh_count': 1,
            'latest_sample_at': '2026-01-01T00:00:00+00:00',
            'poll_interval_seconds': 300,
            'status': 'available',
        }],
        'hardware_sensors': [_sensor()],
        'processor_sensors': [_sensor(
            sensor_id='cpu.1', sensor_class='processor', sensor_descr='CPU 1',
            sensor_type='utilization', sensor_current=12.5,
        )],
        'memory_pools': [_sensor(
            sensor_id='mem.1', sensor_class='memory_pool', sensor_descr='MEM 1',
            sensor_type='utilization', sensor_current=41.0,
        )],
        'wireless_sensors': [_sensor()],
        'sensor_count': 3,
        'active_sensor_count': 3,
        'omitted_sensor_count': 0,
        'engine': {'name': 'Nexora SNMP collector', 'health_state': 'unknown'},
        'background_snapshot_status': 'available',
    }
    result.update(overrides)
    return result


def _fake_engine(result=None, error=None, captured=None):
    async def diagnose(device):
        if captured is not None:
            captured.append(device)
        if error is not None:
            raise error
        return result if result is not None else _engine_result()

    return SimpleNamespace(diagnose_librenms_hardware=diagnose)


def _device_row(**overrides):
    row = {
        'id': 'device-1',
        'hostname': 'sw-1',
        'platform': 'ios_xe',
        'model': 'C9300',
        'vendor': 'cisco',
        'sn': 'SN-1',
        'ip_address': '192.0.2.10',
        'credential_id': 'cred-1',
        'snmp_credential_id': 'snmp-cred-1',
    }
    row.update(overrides)
    return row


class HardwareDiagnosticOpsTests(SimpleTestCase):
    def _patch(self, result=None, error=None, captured=None, row=None):
        device_patch = mock.patch.object(
            ops, '_load_device',
            return_value=row if row is not None else _device_row(),
        )
        engine_patch = mock.patch.object(
            ops, '_engine', return_value=_fake_engine(result, error, captured),
        )
        return device_patch, engine_patch

    def test_payload_is_whitelisted(self):
        device_patch, engine_patch = self._patch()
        with device_patch, engine_patch:
            payload = ops.diagnose(None, 'device-1')
        self.assertEqual(payload['device_id'], 'device-1')
        self.assertEqual(payload['state'], 'available')
        self.assertEqual(payload['state_label'], '可用')
        self.assertTrue(payload['has_data'])
        self.assertTrue(payload['read_only'])
        self.assertEqual(payload['identity']['hostname'], 'sw-1')
        self.assertNotIn('sysObjectID', payload['identity'])
        self.assertNotIn('secret_token', payload['collection'])
        self.assertEqual(len(payload['capabilities']), 1)
        self.assertNotIn('credential_id', payload['capabilities'][0])
        self.assertEqual(len(payload['groups']), 1)
        sensor = payload['sensors'][0]
        for leaked in ('raw_value', 'sensor_oid', 'source_path', 'source_commit', 'device_id'):
            self.assertNotIn(leaked, sensor)
        self.assertEqual(sensor['freshness'], 'fresh')
        for leaked in ('matched_hostname', 'binding', 'source', 'engine', 'background_snapshot_status'):
            self.assertNotIn(leaked, payload)

    def test_processor_and_memory_sensors_are_merged_without_wireless_duplicates(self):
        device_patch, engine_patch = self._patch()
        with device_patch, engine_patch:
            payload = ops.diagnose(None, 'device-1')
        classes = [item['sensor_class'] for item in payload['sensors']]
        self.assertEqual(classes, ['fan', 'processor', 'memory_pool'])
        self.assertEqual(payload['sensor_count'], 3)
        self.assertEqual(payload['active_sensor_count'], 3)

    def test_engine_receives_no_address_or_credentials(self):
        captured = []
        device_patch, engine_patch = self._patch(captured=captured)
        with device_patch, engine_patch:
            ops.diagnose(None, 'device-1')
        self.assertEqual(len(captured), 1)
        device = captured[0]
        self.assertEqual(device['id'], 'device-1')
        for leaked in ('ip_address', 'credential_id', 'snmp_credential_id'):
            self.assertNotIn(leaked, device)

    def test_hostname_never_falls_back_to_address(self):
        result = _engine_result(identity={'hostname': '', 'display': '', 'os': '', 'version': '', 'hardware': ''})
        device_patch, engine_patch = self._patch(result=result, row=_device_row(hostname=''))
        with device_patch, engine_patch:
            payload = ops.diagnose(None, 'device-1')
        self.assertEqual(payload['identity']['hostname'], '')
        self.assertNotIn('192.0.2.10', str(payload))

    def test_empty_inventory_keeps_pending_state(self):
        result = _engine_result(
            state='pending',
            message='尚无本地 SNMP 硬件发现记录；此诊断只读取已保存库存，不触发即时采集',
            hardware_sensors=[], processor_sensors=[], memory_pools=[],
            wireless_sensors=[], metric_summary=[], capabilities=[],
            sensor_count=0, active_sensor_count=0,
        )
        device_patch, engine_patch = self._patch(result=result)
        with device_patch, engine_patch:
            payload = ops.diagnose(None, 'device-1')
        self.assertEqual(payload['state_label'], '待采集')
        self.assertFalse(payload['has_data'])
        self.assertEqual(payload['sensors'], [])
        self.assertIn('不触发即时采集', payload['message'])

    def test_non_dict_engine_result_is_tolerated(self):
        device_patch, engine_patch = self._patch(result=None)
        with device_patch as load, engine_patch as engine:
            async def _none(device):
                return None
            engine.return_value.diagnose_librenms_hardware = _none
            payload = ops.diagnose(None, 'device-1')
        self.assertEqual(payload['state'], 'unavailable')
        self.assertFalse(payload['has_data'])

    def test_blank_and_oversized_device_id_are_rejected(self):
        for value in (None, '', '   '):
            with self.assertRaisesMessage(ValueError, 'device_id'):
                ops.diagnose(None, value)
        with self.assertRaisesMessage(ValueError, 'device_id'):
            ops.diagnose(None, 'd' * (ops.MAX_DEVICE_ID + 1))

    def test_missing_device_is_lookup_error(self):
        conn = mock.MagicMock()
        conn.execute.return_value.fetchone.return_value = None
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            ops.diagnose(conn, 'missing')

    def test_engine_error_is_raised_for_view_translation(self):
        device_patch, engine_patch = self._patch(error=RuntimeError('boom'))
        with device_patch, engine_patch:
            with self.assertRaises(RuntimeError):
                ops.diagnose(None, 'device-1')


class HardwareDiagnosticActionTests(SimpleTestCase):
    def _connection(self):
        conn = mock.MagicMock()
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return mock.patch.object(
            inventory_views, 'engine_connection', return_value=manager,
        )

    def _request(self):
        return SimpleNamespace(
            method='GET',
            data={},
            query_params={},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-device-hardware-diagnostic', kwargs={'pk': 'device-1'}),
            '/api/netops/devices/device-1/hardware-diagnostic/',
        )

    def test_action_requires_device_view(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['hardware_diagnostic'], 'netops.device.view',
        )

    def test_missing_device_is_not_found(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered:
            filtered.return_value.exists.return_value = False
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().hardware_diagnostic(self._request(), pk='missing')

    def test_action_returns_payload(self):
        payload = {'device_id': 'device-1', 'state': 'pending', 'sensors': []}
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_diagnostic_ops, 'diagnose',
            return_value=payload,
        ) as called, self._connection() as connection:
            filtered.return_value.exists.return_value = True
            response = DeviceViewSet().hardware_diagnostic(self._request(), pk='device-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[1], 'device-1')
        connection.assert_called_once()

    def test_validation_error_is_translated(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_diagnostic_ops, 'diagnose',
            side_effect=ValueError('device_id 不能为空。'),
        ), self._connection():
            filtered.return_value.exists.return_value = True
            with self.assertRaises(ValidationError):
                DeviceViewSet().hardware_diagnostic(self._request(), pk='device-1')
