"""设备接口清单/状态按需 SNMP 刷新的单元测试（不访问真实设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.inventory import interface_refresh_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet


class _SyncError(RuntimeError):
    """模拟引擎的 InterfaceInventorySyncError（带稳定错误码）。"""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _service(inventory=None, status=None, inventory_error=None, status_error=None):
    fake = mock.Mock()
    if inventory_error is not None:
        fake.refresh_snmp_interface_inventory.side_effect = inventory_error
    else:
        fake.refresh_snmp_interface_inventory.return_value = inventory or {
            'device_id': 'dev-1', 'interface_count': 24, 'updated_count': 24,
        }
    if status_error is not None:
        fake.refresh_snmp_interface_status.side_effect = status_error
    else:
        fake.refresh_snmp_interface_status.return_value = status or {
            'device_id': 'dev-1',
            'hostname': 'edge-sw',
            'interface_count': 24,
            'updated_count': 24,
            'mac_count': 20,
            'mac_complete': True,
            'skipped_interfaces': ['Vlan-interface1'],
            'community': 'must-not-leak',
            'ip_address': '192.0.2.10',
        }
    return fake


class InterfaceRefreshOpsTests(SimpleTestCase):
    def test_inventory_response_is_whitelisted(self):
        with mock.patch.object(
            interface_refresh_ops, '_service', return_value=_service(),
        ):
            payload = interface_refresh_ops.refresh_inventory('dev-1')
        self.assertEqual(payload, {
            'device_id': 'dev-1', 'mode': 'inventory',
            'interface_count': 24, 'updated_count': 24,
        })

    def test_status_response_is_whitelisted_and_truncated(self):
        skipped = [f'Port-{index}' for index in range(30)]
        with mock.patch.object(
            interface_refresh_ops, '_service',
            return_value=_service(status={
                'device_id': 'dev-1', 'hostname': 'sw-core-01',
                'interface_count': 30, 'updated_count': 28,
                'mac_count': 25, 'mac_complete': False,
                'skipped_interfaces': skipped,
                'community': 'must-not-leak',
            }),
        ):
            payload = interface_refresh_ops.refresh_status('dev-1')
        self.assertEqual(payload['mode'], 'status')
        self.assertEqual(payload['mac_count'], 25)
        self.assertFalse(payload['mac_complete'])
        self.assertEqual(len(payload['skipped_interfaces']), interface_refresh_ops.MAX_SKIPPED)
        self.assertNotIn('community', payload)

    def test_blank_device_id_is_rejected(self):
        for value in (None, '', '   '):
            with self.assertRaisesMessage(ValueError, 'device_id'):
                interface_refresh_ops.refresh_inventory(value)

    def test_configuration_errors_become_value_errors(self):
        for code in ('snmp_collection_disabled', 'snmp_not_configured', 'device_ip_missing'):
            with mock.patch.object(
                interface_refresh_ops, '_service',
                return_value=_service(
                    status_error=_SyncError(code, '该设备尚未配置可用的 SNMP 只读凭据。'),
                ),
            ):
                with self.assertRaises(ValueError) as caught:
                    interface_refresh_ops.refresh_status('dev-1')
            self.assertIn('SNMP', str(caught.exception))

    def test_unknown_device_is_not_found(self):
        with mock.patch.object(
            interface_refresh_ops, '_service',
            return_value=_service(
                inventory_error=_SyncError('device_missing', '设备不存在'),
            ),
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                interface_refresh_ops.refresh_inventory('missing')

    def test_read_failure_hides_engine_detail(self):
        with mock.patch.object(
            interface_refresh_ops, '_service',
            return_value=_service(
                inventory_error=_SyncError(
                    'snmp_interface_read_failed', '读取设备端口失败，community=public 192.0.2.10',
                ),
            ),
        ):
            with self.assertRaises(RuntimeError) as caught:
                interface_refresh_ops.refresh_inventory('dev-1')
        self.assertNotIn('community', str(caught.exception))
        self.assertNotIn('192.0.2.10', str(caught.exception))

    def test_connection_failure_becomes_runtime_error(self):
        with mock.patch.object(
            interface_refresh_ops, '_service',
            return_value=_service(inventory_error=TimeoutError('timed out')),
        ):
            with self.assertRaisesMessage(RuntimeError, '读取设备端口失败'):
                interface_refresh_ops.refresh_inventory('dev-1')

    def test_non_dict_payload_is_rejected(self):
        fake = mock.Mock()
        fake.refresh_snmp_interface_inventory.return_value = ['not-a-dict']
        with mock.patch.object(
            interface_refresh_ops, '_service', return_value=fake,
        ):
            with self.assertRaisesMessage(RuntimeError, '结构不合法'):
                interface_refresh_ops.refresh_inventory('dev-1')


class InterfaceRefreshActionTests(SimpleTestCase):
    def _request(self):
        return SimpleNamespace(
            method='POST',
            data={},
            query_params={},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-device-refresh-interface-inventory', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/interfaces/refresh-inventory/',
        )
        self.assertEqual(
            reverse('netops-device-refresh-interface-status', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/interfaces/refresh-status/',
        )

    def test_actions_require_device_manage(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['refresh_interface_inventory'],
            'netops.device.manage',
        )
        self.assertEqual(
            DeviceViewSet.rbac_permissions['refresh_interface_status'],
            'netops.device.manage',
        )

    def test_inventory_action_mirrors_event(self):
        payload = {'device_id': 'dev-1', 'mode': 'inventory', 'interface_count': 24, 'updated_count': 24}
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.interface_refresh_ops, 'refresh_inventory', return_value=payload,
        ) as refreshed, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            filtered.return_value.first.return_value = SimpleNamespace(
                id='dev-1', hostname='sw-core-01', ip_address='192.0.2.10',
            )
            response = DeviceViewSet().refresh_interface_inventory(
                self._request(), pk='dev-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(refreshed.call_args.args, ('dev-1',))
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.interface_inventory_refresh')

    def test_status_action_mirrors_failure_and_raises_engine_error(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.interface_refresh_ops, 'refresh_status',
            side_effect=RuntimeError('读取设备端口失败，请检查 SNMP 连通性与只读视图后重试。'),
        ), mock.patch.object(inventory_views, 'mirror_failure') as failure:
            filtered.return_value.first.return_value = SimpleNamespace(
                id='dev-1', hostname='sw-core-01', ip_address='192.0.2.10',
            )
            with self.assertRaises(NetopsEngineError):
                DeviceViewSet().refresh_interface_status(self._request(), pk='dev-1')
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.device.interface_status_refresh')

    def test_status_action_surfaces_validation_error(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered, mock.patch.object(
            inventory_views.interface_refresh_ops, 'refresh_status',
            side_effect=ValueError('该设备尚未配置可用的 SNMP 只读凭据。'),
        ), mock.patch.object(inventory_views, 'mirror_failure'):
            filtered.return_value.first.return_value = SimpleNamespace(
                id='dev-1', hostname='sw-core-01', ip_address='192.0.2.10',
            )
            with self.assertRaises(ValidationError):
                DeviceViewSet().refresh_interface_status(self._request(), pk='dev-1')

    def test_missing_device_is_not_found(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filtered:
            filtered.return_value.first.return_value = None
            with self.assertRaises(NotFound):
                DeviceViewSet().refresh_interface_inventory(self._request(), pk='missing')
