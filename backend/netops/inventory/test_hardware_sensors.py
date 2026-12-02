"""设备 SNMP 硬件传感器与采集覆盖浏览的单元测试（不访问真实设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import hardware_sensor_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet


def _sensor(**overrides):
    row = {
        'sensor_key': 'cpu.1.utilization',
        'source_type': 'entity_mib',
        'data_origin': 'legacy_snmp',
        'component_class': 'processor',
        'measurement_type': 'utilization',
        'series_variant': '',
        'sensor_name': 'CPU 1',
        'entity_name': 'Chassis CPU',
        'group_name': 'processor',
        'unit': '%',
        'discovery_status': 'discovered',
        'lifecycle_status': 'active',
        'enabled': 1,
        'last_value': 12.5,
        'last_quality': 'good',
        'last_success': 1,
        'last_sample_at': '2026-01-01T00:00:00Z',
        'first_seen': '2025-12-01T00:00:00Z',
        'last_seen': '2026-01-01T00:00:00Z',
        'index': [1],
        'index_labels': {'entPhysicalIndex': 1},
        'states': {},
        'thresholds': {'high': 90},
        'metadata': {'rule': 'entity-cpu'},
        # 以下字段不应出现在响应里
        'snmp_community': 'must-not-leak',
        'ip_address': '192.0.2.10',
        'tenant_id': 'tenant-1',
    }
    row.update(overrides)
    return row


def _capability(**overrides):
    row = {
        'source_type': 'entity_mib',
        'component_class': 'temperature',
        'last_status': 'success',
        'coverage_complete': 1,
        'active_sensor_count': 4,
        'last_discovered_count': 4,
        'rule_version': 'v3',
        'last_attempt_at': '2026-01-01T00:00:00Z',
        'last_success_at': '2026-01-01T00:00:00Z',
        'reason_code': '',
        'reason': 'x' * (hardware_sensor_ops.MAX_REASON + 50),
        'credential_id': 'cred-1',
    }
    row.update(overrides)
    return row


def _run(**overrides):
    row = {
        'attempt_id': 'attempt-1',
        'source_type': 'entity_mib',
        'component_class': 'fan',
        'status': 'success',
        'coverage_complete': 1,
        'discovered_count': 6,
        'rule_version': 'v3',
        'reason_code': '',
        'reason': '',
        'started_at': '2026-01-01T00:00:00Z',
        'finished_at': '2026-01-01T00:00:05Z',
        'raw_payload': 'must-not-leak',
    }
    row.update(overrides)
    return row


def _service(sensors=None, capabilities=None, runs=None, error=None):
    fake = mock.Mock()
    if error is not None:
        fake.list_hardware_sensors.side_effect = error
        fake.list_hardware_capabilities.side_effect = error
        fake.list_hardware_discovery_runs.side_effect = error
    else:
        fake.list_hardware_sensors.return_value = sensors if sensors is not None else [_sensor()]
        fake.list_hardware_capabilities.return_value = (
            capabilities if capabilities is not None else [_capability()]
        )
        fake.list_hardware_discovery_runs.return_value = (
            runs if runs is not None else [_run()]
        )
    return fake


class HardwareSensorOpsTests(SimpleTestCase):
    def test_sensor_response_is_whitelisted(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service', return_value=_service(),
        ):
            payload = hardware_sensor_ops.list_sensors(None, 'dev-1')
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['device_id'], 'dev-1')
        self.assertEqual(payload['component_counts'], {'processor': 1})
        self.assertFalse(payload['include_retired'])
        item = payload['items'][0]
        self.assertEqual(item['sensor_name'], 'CPU 1')
        self.assertTrue(item['enabled'])
        self.assertEqual(item['index'], [1])
        self.assertEqual(item['index_labels'], {'entPhysicalIndex': 1})
        self.assertEqual(item['thresholds'], {'high': 90})
        for leaked in ('snmp_community', 'ip_address', 'tenant_id', 'index_json'):
            self.assertNotIn(leaked, item)

    def test_sensor_json_fields_are_normalized(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service',
            return_value=_service(sensors=[_sensor(
                index=None, index_labels=None, states=None,
                thresholds=None, metadata='not-a-dict', enabled='',
            )]),
        ):
            item = hardware_sensor_ops.list_sensors(None, 'dev-1')['items'][0]
        self.assertEqual(item['index'], [])
        self.assertEqual(item['index_labels'], {})
        self.assertEqual(item['states'], {})
        self.assertEqual(item['thresholds'], {})
        self.assertEqual(item['metadata'], {})
        self.assertFalse(item['enabled'])

    def test_component_filter_and_retired_flag_are_passed(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service', return_value=_service(),
        ) as service:
            hardware_sensor_ops.list_sensors(
                None, 'dev-1', {'component_class': 'temperature', 'include_retired': 'true'},
            )
        kwargs = service.return_value.list_hardware_sensors.call_args.kwargs
        self.assertEqual(kwargs['component_class'], 'temperature')
        self.assertTrue(kwargs['include_retired'])

    def test_component_class_rejects_uppercase_and_symbols(self):
        for value in ('CPU', 'optical-power', 'temp class', 'a' * 65):
            with self.assertRaisesMessage(ValueError, 'component_class'):
                hardware_sensor_ops.list_sensors(None, 'dev-1', {'component_class': value})

    def test_blank_device_id_is_rejected(self):
        for value in (None, '', '   '):
            with self.assertRaisesMessage(ValueError, 'device_id'):
                hardware_sensor_ops.list_sensors(None, value)

    def test_capabilities_are_whitelisted_and_reason_truncated(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service', return_value=_service(),
        ):
            payload = hardware_sensor_ops.list_capabilities(None, 'dev-1')
        item = payload['items'][0]
        self.assertTrue(item['coverage_complete'])
        self.assertEqual(len(item['reason']), hardware_sensor_ops.MAX_REASON)
        self.assertNotIn('credential_id', item)

    def test_discovery_runs_are_whitelisted(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service', return_value=_service(),
        ):
            payload = hardware_sensor_ops.list_discovery_runs(None, 'dev-1')
        self.assertEqual(payload['limit'], hardware_sensor_ops.DEFAULT_RUN_LIMIT)
        self.assertTrue(payload['items'][0]['coverage_complete'])
        self.assertNotIn('raw_payload', payload['items'][0])

    def test_discovery_run_limit_bounds(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service', return_value=_service(),
        ) as service:
            hardware_sensor_ops.list_discovery_runs(None, 'dev-1', {'limit': '500'})
        self.assertEqual(
            service.return_value.list_hardware_discovery_runs.call_args.kwargs['limit'],
            500,
        )
        for value in ('0', '501', '-1', 'abc'):
            with self.assertRaisesMessage(ValueError, 'limit'):
                hardware_sensor_ops.list_discovery_runs(None, 'dev-1', {'limit': value})

    def test_engine_error_is_raised_for_view_translation(self):
        with mock.patch.object(
            hardware_sensor_ops, '_service',
            return_value=_service(error=RuntimeError('boom')),
        ):
            with self.assertRaises(RuntimeError):
                hardware_sensor_ops.list_sensors(None, 'dev-1')


class HardwareSensorActionTests(SimpleTestCase):
    def _connection(self):
        conn = mock.MagicMock()
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return mock.patch.object(
            inventory_views, 'engine_connection', return_value=manager,
        )

    def _request(self, query=None):
        return SimpleNamespace(
            method='GET',
            data={},
            query_params=query or {},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-device-hardware-sensors', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/hardware-sensors/',
        )
        self.assertEqual(
            reverse('netops-device-hardware-capabilities', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/hardware-capabilities/',
        )
        self.assertEqual(
            reverse('netops-device-hardware-discovery-runs', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/hardware-discovery-runs/',
        )

    def test_actions_require_device_view(self):
        for action in (
            'hardware_sensors', 'hardware_capabilities', 'hardware_discovery_runs',
        ):
            self.assertEqual(
                DeviceViewSet.rbac_permissions[action], 'netops.device.view',
            )

    def test_missing_device_is_not_found(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered:
            filtered.return_value.exists.return_value = False
            for action in (
                DeviceViewSet().hardware_sensors,
                DeviceViewSet().hardware_capabilities,
                DeviceViewSet().hardware_discovery_runs,
            ):
                with self.assertRaisesMessage(NotFound, '设备不存在'):
                    action(self._request(), pk='missing')

    def test_sensors_action_passes_query_params(self):
        payload = {'device_id': 'dev-1', 'items': [], 'total': 0}
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_sensor_ops, 'list_sensors',
            return_value=payload,
        ) as listed, self._connection() as connection:
            filtered.return_value.exists.return_value = True
            response = DeviceViewSet().hardware_sensors(
                self._request({'component_class': 'processor'}), pk='dev-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(listed.call_args.args[1], 'dev-1')
        self.assertEqual(listed.call_args.args[2], {'component_class': 'processor'})
        connection.assert_called_once()

    def test_capabilities_action_returns_payload(self):
        payload = {'device_id': 'dev-1', 'items': [], 'total': 0}
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_sensor_ops, 'list_capabilities',
            return_value=payload,
        ) as listed, self._connection():
            filtered.return_value.exists.return_value = True
            response = DeviceViewSet().hardware_capabilities(self._request(), pk='dev-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(listed.call_args.args[1], 'dev-1')
        self.assertEqual(len(listed.call_args.args), 2)

    def test_validation_error_is_translated(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_sensor_ops, 'list_discovery_runs',
            side_effect=ValueError('limit 必须在 1 到 500 之间。'),
        ), self._connection():
            filtered.return_value.exists.return_value = True
            with self.assertRaises(ValidationError):
                DeviceViewSet().hardware_discovery_runs(self._request(), pk='dev-1')
