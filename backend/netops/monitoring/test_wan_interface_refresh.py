"""WAN 链路按设备刷新接口清单的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import (
    NotFound, PermissionDenied, ValidationError,
)

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict, NetopsEngineError
from netops.engine.services.interface_collection_service import (
    InterfaceInventorySyncError,
)
from netops.monitoring import views as monitoring_views
from netops.monitoring import wan_interface_ops
from netops.monitoring.views import WanLinkViewSet

ROUTE_NAME = 'netops-wan-link-options-devices-interfaces-refresh'


def _request(params=None):
    return SimpleNamespace(
        method='POST',
        query_params=params or {},
        data={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


def _device(**overrides):
    payload = {
        'id': 'd1',
        'hostname': 'edge-r1',
        'ip_address': '192.0.2.20',
        'platform': 'ios',
        'role': 'router',
        'device_category': 'router',
        'site_id': 'site-1',
        'site_name': 'Site-A',
        'snmp_community': 'community-should-not-leak',
    }
    payload.update(overrides)
    return payload


def _interface(**overrides):
    payload = {
        'id': 'i1',
        'device_id': 'd1',
        'interface_name': 'GigabitEthernet0/1',
        'if_index': 2,
        'description': 'WAN uplink',
        'speed': '1000',
        'oper_status': 'up',
        'credential_id': 'cred-should-not-leak',
        'tenant_id': 'tenant-should-not-leak',
    }
    payload.update(overrides)
    return payload


def _lister(inventories):
    calls = []

    def lister(**kwargs):
        calls.append(kwargs)
        index = min(len(calls) - 1, len(inventories) - 1)
        return inventories[index]

    lister.calls = calls
    return lister


def _refresh(device_id='d1', action='create', inventories=None, runner=None):
    inventories = inventories or [
        {'devices': [_device()], 'interfaces': []},
        {'devices': [_device()], 'interfaces': [_interface()]},
    ]
    runner = runner or (lambda _device_id: {
        'device_id': 'd1', 'interface_count': 2, 'updated_count': 1,
    })
    return wan_interface_ops.refresh(
        device_id,
        action=action,
        lister=_lister(inventories),
        refresh_runner=runner,
    )


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse(ROUTE_NAME, kwargs={'device_id': 'd1'}),
            '/api/netops/wan-links/options/devices/d1/interfaces/refresh/',
        )

    def test_router_prefix_set_unchanged(self):
        from netops.monitoring.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'monitoring', 'alerts', 'incidents', 'topology', 'wan-links',
                'wan-correlations', 'wan-link-groups', 'wan-reports',
                'outbound-probes', 'metrics', 'collection-plans', 'capacity',
                'telemetry', 'alert-config', 'notification-channels',
                'alert-email-profiles',
            },
        )

    def test_action_registered_for_rbac_surface(self):
        self.assertIn(
            'refresh_device_interfaces', WanLinkViewSet.rbac_permissions,
        )


class PermissionTests(SimpleTestCase):
    def test_requires_wan_manage(self):
        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanLinkViewSet().refresh_device_interfaces(_request(), device_id='d1')
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')


class ValidationTests(SimpleTestCase):
    def test_device_id_is_required(self):
        for value in ('', '   ', None):
            with self.assertRaisesMessage(ValueError, 'device_id'):
                wan_interface_ops.normalize_device_id(value)

    def test_device_id_length(self):
        with self.assertRaisesMessage(ValueError, 'device_id'):
            wan_interface_ops.normalize_device_id('x' * 129)
        self.assertEqual(wan_interface_ops.normalize_device_id(' d1 '), 'd1')

    def test_action_enum(self):
        self.assertEqual(wan_interface_ops.normalize_action(''), 'create')
        self.assertEqual(wan_interface_ops.normalize_action('UPDATE'), 'update')
        with self.assertRaisesMessage(ValueError, 'action'):
            wan_interface_ops.normalize_action('delete')


class RefreshTests(SimpleTestCase):
    def test_success_projection_and_counts(self):
        payload = _refresh()
        self.assertTrue(payload['success'])
        self.assertEqual(payload['interface_count'], 1)
        self.assertEqual(
            payload['refresh'],
            {
                'device_id': 'd1',
                'action': 'create',
                'interface_count': 2,
                'updated_count': 1,
            },
        )
        self.assertEqual(payload['device']['hostname'], 'edge-r1')
        self.assertNotIn('snmp_community', payload['device'])
        self.assertEqual(
            set(payload['interfaces'][0]),
            {
                'id', 'device_id', 'interface_name', 'if_index', 'description',
                'speed', 'oper_status',
            },
        )
        self.assertNotIn('credential_id', payload['interfaces'][0])
        self.assertNotIn('tenant_id', payload['interfaces'][0])

    def test_action_is_echoed(self):
        payload = _refresh(action='update')
        self.assertEqual(payload['refresh']['action'], 'update')

    def test_lister_is_called_twice_with_device_id(self):
        inventories = [
            {'devices': [_device()], 'interfaces': []},
            {'devices': [_device()], 'interfaces': [_interface()]},
        ]
        lister = _lister(inventories)
        wan_interface_ops.refresh(
            'd1', lister=lister, refresh_runner=lambda _id: {},
        )
        self.assertEqual(len(lister.calls), 2)
        self.assertEqual(lister.calls[0], {'tenant_id': '', 'device_id': 'd1'})

    def test_device_missing_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            _refresh(inventories=[{'devices': [], 'interfaces': []}])

    def test_device_outside_options_raises_lookup_error(self):
        inventories = [{'devices': [_device(id='other')], 'interfaces': []}]
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            _refresh(inventories=inventories)

    def test_conflict_codes_map_to_conflict(self):
        for code in sorted(wan_interface_ops.CONFLICT_CODES):
            def runner(_device_id, code=code):
                raise InterfaceInventorySyncError(code, 'SNMP 不可用')

            with self.assertRaises(wan_interface_ops.InterfaceRefreshError) as ctx:
                _refresh(runner=runner)
            self.assertTrue(ctx.exception.conflict)
            self.assertEqual(str(ctx.exception), 'SNMP 不可用')

    def test_read_failure_is_not_conflict(self):
        def runner(_device_id):
            raise InterfaceInventorySyncError(
                'snmp_interface_read_failed', '读取设备端口失败。',
            )

        with self.assertRaises(wan_interface_ops.InterfaceRefreshError) as ctx:
            _refresh(runner=runner)
        self.assertFalse(ctx.exception.conflict)

    def test_empty_interfaces_after_refresh_raises(self):
        inventories = [
            {'devices': [_device()], 'interfaces': []},
            {'devices': [_device()], 'interfaces': []},
        ]
        with self.assertRaisesMessage(
            wan_interface_ops.InterfaceRefreshError, '没有返回可用于专线监控的端口',
        ):
            _refresh(inventories=inventories)


class ViewTests(SimpleTestCase):
    def test_success_returns_payload_and_mirrors_event(self):
        payload = {
            'success': True,
            'device': {'id': 'd1', 'hostname': 'edge-r1'},
            'refresh': {'action': 'create', 'updated_count': 1},
            'interface_count': 2,
            'interfaces': [],
        }
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views.wan_interface_ops, 'refresh',
                    return_value=payload,
                ) as refreshed, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanLinkViewSet().refresh_device_interfaces(
                _request({'action': 'create'}), device_id='d1',
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(refreshed.call_args.kwargs['action'], 'create')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.wan.interface_refresh',
        )

    def test_conflict_maps_to_409(self):
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views.wan_interface_ops, 'refresh',
                    side_effect=wan_interface_ops.InterfaceRefreshError(
                        'SNMP 不可用', conflict=True,
                    ),
                ):
            with self.assertRaisesMessage(NetopsConflict, 'SNMP 不可用'):
                WanLinkViewSet().refresh_device_interfaces(_request(), device_id='d1')

    def test_failure_maps_to_502(self):
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views.wan_interface_ops, 'refresh',
                    side_effect=wan_interface_ops.InterfaceRefreshError(
                        '读取设备端口失败。',
                    ),
                ):
            with self.assertRaisesMessage(NetopsEngineError, '读取设备端口失败'):
                WanLinkViewSet().refresh_device_interfaces(_request(), device_id='d1')

    def test_missing_device_maps_to_404(self):
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views.wan_interface_ops, 'refresh',
                    side_effect=LookupError('设备不存在或不在 WAN 链路可选范围内。'),
                ):
            with self.assertRaises(NotFound):
                WanLinkViewSet().refresh_device_interfaces(_request(), device_id='d1')

    def test_invalid_action_maps_to_400(self):
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views.wan_interface_ops, 'refresh',
                    side_effect=ValueError('action 仅支持 create 或 update。'),
                ):
            with self.assertRaisesMessage(ValidationError, 'action'):
                WanLinkViewSet().refresh_device_interfaces(_request(), device_id='d1')
