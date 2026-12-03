"""设备硬件部件状态摘要的单元测试（不访问真实设备与数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import hardware_status_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet


def _status_service(statuses=None, error=None):
    fake = mock.Mock()
    if error is not None:
        fake.current_hardware_component_statuses.side_effect = error
    else:
        fake.current_hardware_component_statuses.return_value = (
            statuses if statuses is not None else {'fan_status': 'ok', 'psu_status': 'warning'}
        )
    return fake


def _inventory_service(counts=None, error=None):
    fake = mock.Mock()

    def _list(conn, device_id, component_class=None, include_retired=True):
        if error is not None:
            raise error
        return [{}] * (counts or {}).get(component_class, 0)

    fake.list_hardware_sensors.side_effect = _list
    return fake


class HardwareStatusOpsTests(SimpleTestCase):
    def _patch(self, statuses=None, counts=None, status_error=None, inventory_error=None):
        return (
            mock.patch.object(
                hardware_status_ops, '_service',
                return_value=_status_service(statuses, status_error),
            ),
            mock.patch.object(
                hardware_status_ops, '_inventory_service',
                return_value=_inventory_service(counts, inventory_error),
            ),
        )

    def test_status_payload_is_whitelisted(self):
        status_patch, inventory_patch = self._patch(
            statuses={'fan_status': 'ok', 'psu_status': 'failed'},
            counts={'fan_state': 2, 'power_supply_state': 1},
        )
        with status_patch, inventory_patch:
            payload = hardware_status_ops.get_status(None, 'device-1')
        self.assertEqual(payload['device_id'], 'device-1')
        self.assertEqual(payload['fan_status'], 'ok')
        self.assertEqual(payload['psu_status'], 'failed')
        self.assertTrue(payload['has_data'])
        self.assertEqual(len(payload['components']), 2)
        fan, psu = payload['components']
        self.assertEqual(fan['key'], 'fan')
        self.assertEqual(fan['label'], '正常')
        self.assertEqual(fan['active_sensors'], 2)
        self.assertTrue(fan['has_data'])
        self.assertEqual(psu['label'], '故障')
        self.assertEqual(psu['active_sensors'], 1)
        self.assertEqual(payload['summary'], '已按新鲜可信样本给出风扇与电源状态。')
        for leaked in ('conn', 'credential_id', 'ip_address', 'raw', 'sensors'):
            self.assertNotIn(leaked, payload)

    def test_missing_samples_do_not_infer_health(self):
        status_patch, inventory_patch = self._patch(
            statuses={'fan_status': None, 'psu_status': None},
            counts={},
        )
        with status_patch, inventory_patch:
            payload = hardware_status_ops.get_status(None, 'device-1')
        self.assertIsNone(payload['fan_status'])
        self.assertIsNone(payload['psu_status'])
        self.assertFalse(payload['has_data'])
        self.assertEqual(payload['summary'], '暂无新鲜可信的风扇/电源状态样本，不对部件健康做推断。')
        for item in payload['components']:
            self.assertFalse(item['has_data'])
            self.assertEqual(item['label'], '未采集')
            self.assertIn('未发现该部件的在用传感器', item['detail'])

    def test_active_sensors_without_samples_explain_why(self):
        status_patch, inventory_patch = self._patch(
            statuses={'fan_status': None, 'psu_status': None},
            counts={'fan_state': 3, 'fan': 1},
        )
        with status_patch, inventory_patch:
            payload = hardware_status_ops.get_status(None, 'device-1')
        fan = payload['components'][0]
        self.assertEqual(fan['active_sensors'], 4)
        self.assertFalse(fan['has_data'])
        self.assertIn('缺少新鲜可信的状态样本', fan['detail'])

    def test_inventory_count_failure_does_not_break_summary(self):
        status_patch, inventory_patch = self._patch(
            statuses={'fan_status': 'ok', 'psu_status': 'unknown'},
            inventory_error=RuntimeError('inventory boom'),
        )
        with status_patch, inventory_patch:
            payload = hardware_status_ops.get_status(None, 'device-1')
        self.assertEqual(payload['fan_status'], 'ok')
        self.assertEqual(payload['psu_status'], 'unknown')
        self.assertEqual(payload['components'][0]['active_sensors'], 0)
        self.assertEqual(payload['components'][1]['label'], '未知')

    def test_non_dict_engine_result_is_treated_as_empty(self):
        status_patch, inventory_patch = self._patch(statuses=None)
        with status_patch as service, inventory_patch:
            service.return_value.current_hardware_component_statuses.return_value = None
            payload = hardware_status_ops.get_status(None, 'device-1')
        self.assertFalse(payload['has_data'])
        self.assertIsNone(payload['fan_status'])

    def test_blank_and_oversized_device_id_are_rejected(self):
        for value in (None, '', '   '):
            with self.assertRaisesMessage(ValueError, 'device_id'):
                hardware_status_ops.get_status(None, value)
        with self.assertRaisesMessage(ValueError, 'device_id'):
            hardware_status_ops.get_status(None, 'd' * (hardware_status_ops.MAX_DEVICE_ID + 1))

    def test_engine_error_is_raised_for_view_translation(self):
        status_patch, inventory_patch = self._patch(
            status_error=RuntimeError('boom'),
        )
        with status_patch, inventory_patch:
            with self.assertRaises(RuntimeError):
                hardware_status_ops.get_status(None, 'device-1')


class HardwareStatusActionTests(SimpleTestCase):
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
            reverse('netops-device-hardware-status', kwargs={'pk': 'device-1'}),
            '/api/netops/devices/device-1/hardware-status/',
        )

    def test_action_requires_device_view(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['hardware_status'], 'netops.device.view',
        )

    def test_missing_device_is_not_found(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered:
            filtered.return_value.exists.return_value = False
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().hardware_status(self._request(), pk='missing')

    def test_action_returns_whitelisted_payload(self):
        payload = {
            'device_id': 'device-1',
            'fan_status': 'ok',
            'psu_status': None,
            'has_data': True,
            'components': [],
            'summary': '已按新鲜可信样本给出风扇与电源状态。',
        }
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_status_ops, 'get_status',
            return_value=payload,
        ) as called, self._connection() as connection:
            filtered.return_value.exists.return_value = True
            response = DeviceViewSet().hardware_status(self._request(), pk='device-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(called.call_args.args[1], 'device-1')
        connection.assert_called_once()

    def test_validation_error_is_translated(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.hardware_status_ops, 'get_status',
            side_effect=ValueError('device_id 不能为空。'),
        ), self._connection():
            filtered.return_value.exists.return_value = True
            with self.assertRaises(ValidationError):
                DeviceViewSet().hardware_status(self._request(), pk='device-1')
