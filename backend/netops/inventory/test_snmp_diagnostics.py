"""设备 SNMP 系统信息与 LLDP 诊断的单元测试（不访问真实设备）。"""
import asyncio
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import snmp_diagnostics
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet

DEVICE_ROW = {
    'id': 'dev-1',
    'hostname': '{{HOSTNAME_uj5tyf3k}}',
    'ip_address': '192.0.2.10',
    'snmp_port': 161,
}

SCALAR_VALUES = {
    snmp_diagnostics.SYS_NAME: '{{HOSTNAME_uj5tyf3k}}',
    snmp_diagnostics.SYS_DESCR: 'EdgeOS 1.0',
    snmp_diagnostics.SYS_OBJECT_ID: '1.3.6.1.4.1.9999.1',
    snmp_diagnostics.SYS_UPTIME: '123456789 (123456789 ticks)',
    snmp_diagnostics.SYS_LOCATION: '机房 A',
    snmp_diagnostics.SYS_CONTACT: 'netops@example.com',
}


class FakeLldpResult(list):
    def __init__(self, items=None, collection_status='success', truncated_oids=None):
        super().__init__(items or [])
        self.collection_status = collection_status
        self.truncated_oids = list(truncated_oids or [])


def _profile(**overrides):
    profile = {
        'configured': True,
        'version': '2c',
        'server': '192.0.2.10',
        'community': 'test-community',
        'port': 161,
        'credential_type': '',
        'username': '',
        'security_level': 'authPriv',
        'auth_protocol': 'SHA',
        'auth_password': '',
        'priv_protocol': 'AES',
        'priv_password': '',
        'context_name': '',
        'configuration_error': '',
    }
    profile.update(overrides)
    return {'ssh': {}, 'snmp': profile}


class SnmpDiagnosticsRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-device-snmp-diagnostics', kwargs={'pk': 'dev-1'}),
            '/api/netops/devices/dev-1/snmp-diagnostics/',
        )

    def test_action_requires_device_view(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['snmp_diagnostics'],
            'netops.device.view',
        )


class SnmpTargetTests(SimpleTestCase):
    def test_v2c_target(self):
        with mock.patch(
            'netops.engine.services.vault_service.resolve_collector_credentials',
            return_value=_profile(),
        ):
            target = snmp_diagnostics.build_target(DEVICE_ROW)
        self.assertEqual(target, {
            'host': '192.0.2.10',
            'port': 161,
            'version': '2c',
            'transport': 'test-community',
        })

    def test_v3_target_keeps_transport_fields(self):
        profile = _profile(
            version='3', credential_type='snmpv3', username='snmpuser',
            auth_password='auth-secret', priv_password='priv-secret',
            context_name='ctx',
        )
        with mock.patch(
            'netops.engine.services.vault_service.resolve_collector_credentials',
            return_value=profile,
        ):
            target = snmp_diagnostics.build_target(DEVICE_ROW)
        self.assertEqual(target['version'], '3')
        self.assertEqual(target['transport']['username'], 'snmpuser')
        self.assertEqual(target['transport']['auth_password'], 'auth-secret')
        self.assertEqual(target['transport']['priv_password'], 'priv-secret')
        self.assertEqual(target['transport']['context_name'], 'ctx')

    def test_unconfigured_profile_returns_chinese_error(self):
        with mock.patch(
            'netops.engine.services.vault_service.resolve_collector_credentials',
            return_value=_profile(configured=False, configuration_error='username_missing'),
        ):
            with self.assertRaisesMessage(ValueError, 'SNMPv3 凭据缺少用户名'):
                snmp_diagnostics.build_target(DEVICE_ROW)

    def test_missing_host_returns_error(self):
        with mock.patch(
            'netops.engine.services.vault_service.resolve_collector_credentials',
            return_value=_profile(server=''),
        ):
            with self.assertRaisesMessage(ValueError, 'SNMP 目标地址'):
                snmp_diagnostics.build_target({'id': 'dev-1'})


class SnmpFormatTests(SimpleTestCase):
    def test_format_uptime(self):
        self.assertEqual(
            snmp_diagnostics.format_uptime(90061), '1 天 1 小时 1 分 1 秒',
        )
        self.assertIsNone(snmp_diagnostics.format_uptime(None))
        self.assertIsNone(snmp_diagnostics.format_uptime('bad'))


class SnmpCollectTests(SimpleTestCase):
    def test_collects_system_values_and_neighbors(self):
        async def fake_get(host, transport, oid, port, version):
            return SCALAR_VALUES.get(oid)

        neighbor = {
            'local_interface': 'Gi0/1',
            'neighbor_name': 'access-sw-02',
            'neighbor_interface': 'Gi1/0/1',
            'mgmt_address': '192.0.2.11',
            'chassis_id': 'aa:bb:cc:dd:ee:ff',
            'neighbor_platform': 'edgeos',
        }
        with mock.patch(
            'netops.engine.services.snmp_service._snmp_get_versioned',
            new=mock.AsyncMock(side_effect=fake_get),
        ), mock.patch(
            'netops.engine.services.snmp_service.collect_snmp_lldp_neighbors',
            new=mock.AsyncMock(return_value=FakeLldpResult([neighbor])),
        ):
            result = asyncio.run(
                snmp_diagnostics.collect_system_and_lldp(
                    '192.0.2.10', 'test-community', '2c', 161,
                )
            )
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['system_info']['sys_name'], '{{HOSTNAME_uj5tyf3k}}')
        self.assertEqual(result['system_info']['uptime_seconds'], 1234567.89)
        self.assertEqual(result['system_info']['uptime'], '14 天 6 小时 56 分 7 秒')
        self.assertEqual(result['lldp']['status'], 'success')
        self.assertEqual(len(result['lldp']['neighbors']), 1)

    def test_partial_system_values(self):
        async def fake_get(host, transport, oid, port, version):
            if oid == snmp_diagnostics.SYS_DESCR:
                raise TimeoutError('scalar timeout')
            return SCALAR_VALUES.get(oid)

        with mock.patch(
            'netops.engine.services.snmp_service._snmp_get_versioned',
            new=mock.AsyncMock(side_effect=fake_get),
        ), mock.patch(
            'netops.engine.services.snmp_service.collect_snmp_lldp_neighbors',
            new=mock.AsyncMock(return_value=FakeLldpResult([])),
        ):
            result = asyncio.run(
                snmp_diagnostics.collect_system_and_lldp(
                    '192.0.2.10', 'test-community', '2c', 161,
                )
            )
        self.assertEqual(result['status'], 'partial')
        self.assertIsNone(result['system_info']['sys_descr'])
        self.assertEqual(result['lldp']['status'], 'success')

    def test_lldp_timeout_is_reported(self):
        async def fake_get(host, transport, oid, port, version):
            return SCALAR_VALUES.get(oid)

        with mock.patch(
            'netops.engine.services.snmp_service._snmp_get_versioned',
            new=mock.AsyncMock(side_effect=fake_get),
        ), mock.patch(
            'netops.engine.services.snmp_service.collect_snmp_lldp_neighbors',
            new=mock.AsyncMock(side_effect=asyncio.TimeoutError()),
        ):
            result = asyncio.run(
                snmp_diagnostics.collect_system_and_lldp(
                    '192.0.2.10', 'test-community', '2c', 161,
                )
            )
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['lldp']['status'], 'failed')
        self.assertEqual(result['lldp']['message'], 'LLDP 采集超时。')


class SnmpProbeTests(SimpleTestCase):
    def test_unconfigured_profile_is_unsupported(self):
        with mock.patch.object(
            snmp_diagnostics, 'build_target',
            side_effect=ValueError('设备未绑定可用的 SNMP 凭据。'),
        ):
            result = snmp_diagnostics.probe(DEVICE_ROW)
        self.assertEqual(result['status'], 'unsupported')
        self.assertEqual(result['message'], '设备未绑定可用的 SNMP 凭据。')
        self.assertEqual(result['lldp']['status'], 'unsupported')

    def test_probe_returns_collector_result(self):
        collected = {
            'status': 'success',
            'system_info': {**snmp_diagnostics.empty_system_info(), 'sys_name': '{{HOSTNAME_uj5tyf3k}}'},
            'lldp': {'status': 'success', 'neighbors': [], 'truncated_oids': [], 'message': ''},
        }
        with mock.patch.object(
            snmp_diagnostics, 'build_target',
            return_value={
                'host': '192.0.2.10', 'port': 161, 'version': '2c',
                'transport': 'test-community',
            },
        ), mock.patch.object(
            snmp_diagnostics, 'collect_system_and_lldp',
            new=mock.AsyncMock(return_value=collected),
        ) as collector:
            result = snmp_diagnostics.probe(DEVICE_ROW)
        collector.assert_awaited_once()
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['host'], '192.0.2.10')
        self.assertEqual(result['version'], '2c')
        self.assertEqual(result['system_info']['sys_name'], '{{HOSTNAME_uj5tyf3k}}')
        self.assertTrue(result['checked_at'].endswith('Z'))

    def test_probe_masks_collector_exception(self):
        with mock.patch.object(
            snmp_diagnostics, 'build_target',
            return_value={
                'host': '192.0.2.10', 'port': 161, 'version': '2c',
                'transport': 'test-community',
            },
        ), mock.patch.object(
            snmp_diagnostics, 'collect_system_and_lldp',
            new=mock.AsyncMock(side_effect=RuntimeError('secret transport detail')),
        ):
            result = snmp_diagnostics.probe(DEVICE_ROW)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['message'], 'SNMP 诊断执行失败。')
        self.assertNotIn('secret', result['message'])


class SnmpDiagnosticsViewTests(SimpleTestCase):
    def _device(self):
        return SimpleNamespace(
            id='dev-1', hostname='edge-sw-01', ip_address='192.0.2.10',
        )

    def test_missing_device_returns_404(self):
        view = DeviceViewSet()
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filter_call:
            filter_call.return_value.first.return_value = None
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                view.snmp_diagnostics(SimpleNamespace(), 'dev-1')

    def test_diagnostics_mirrors_event(self):
        view = DeviceViewSet()
        result = {
            'device_id': 'dev-1', 'hostname': '{{HOSTNAME_uj5tyf3k}}', 'host': '192.0.2.10',
            'version': '2c', 'status': 'success', 'message': '',
            'system_info': {}, 'lldp': {
                'status': 'success', 'neighbors': [{'neighbor_name': 'sw2'}],
                'truncated_oids': [],
            },
        }
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
        ) as filter_call, mock.patch.object(
            inventory_views, '_device_row', return_value=DEVICE_ROW,
        ), mock.patch.object(
            inventory_views.snmp_diagnostics, 'probe', return_value=result,
        ), mock.patch.object(
            inventory_views, 'mirror_event',
        ) as mirror:
            filter_call.return_value.first.return_value = self._device()
            response = view.snmp_diagnostics(SimpleNamespace(), 'dev-1')
        self.assertEqual(response.data['status'], 'success')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.device.snmp_diagnostics',
        )
        self.assertEqual(mirror.call_args.kwargs['result'], 'success')
        self.assertEqual(mirror.call_args.kwargs['metadata']['neighbor_count'], 1)
