"""LibreNMS 固定规则探测的单元测试（不访问数据库，不连接设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import librenms_probe_ops
from netops.inventory.views import DeviceViewSet

DEVICE = {
    'id': 'device-1',
    'hostname': 'edge-' + 'sw',
    'ip_address': '192.0.2.10',
    'vendor': 'vendor-a',
    'platform': 'platform-a',
    'model': 'model-a',
    'role': 'access',
    'snmp_port': 161,
    'device_category': 'switch',
}

RULE = {
    'os_key': 'vendor-a-os',
    'vendor': 'vendor-a',
    'platform': 'platform-a',
    'source_path': 'resources/definitions/os_discovery/vendor-a-os.yaml',
    'source_commit': 'commit-a',
}

SENSOR = {
    'sensor_key': 'temperature.1',
    'sensor_name': 'Inlet',
    'component_class': 'temperature',
    'measurement_type': 'temperature',
    'unit': 'C',
    'value': 31,
    'status': 'ok',
    'source_type': 'librenms_yaml_rule',
    'target_ip': '192.0.2.10',
    'raw_response': 'secret-ish',
}

PROBE = {
    'status': 'success',
    'sensor_count': 1,
    'identity': {
        'sys_name': 'edge-sw',
        'sys_descr': 'vendor os 1.0',
        'os_key': 'vendor-a-os',
        'model': 'model-a',
    },
    'rule': RULE,
    'sensors': [SENSOR],
    'category_results': [
        {'source_type': 'librenms_yaml_rule', 'component_class': 'temperature',
         'status': 'success', 'sensor_count': 1, 'rule_version': 'commit-a'},
    ],
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, device=None):
        self.device = device
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()).upper(), tuple(params)))
        return _Result([self.device] if self.device else [])


def _patch_policy(trusted=True, verified=True):
    return [
        mock.patch(
            'netops.engine.services.librenms_source_policy.is_trusted_hardware_sensor',
            return_value=trusted,
        ),
        mock.patch(
            'netops.engine.services.librenms_source_policy.verify_bundled_rule',
            return_value=verified,
        ),
    ]


def _probe(probe=None, trusted=True, verified=True):
    with mock.patch(
        'netops.engine.services.snmp_hardware_poller_service.inspect_librenms_hardware_rules',
        new=mock.AsyncMock(return_value=probe or PROBE),
    ) as engine, _patch_policy(trusted, verified)[0], _patch_policy(trusted, verified)[1]:
        result = librenms_probe_ops.probe_rules(_Conn(DEVICE), 'device-1')
    return result, engine


class ProbeRulesTests(SimpleTestCase):
    def test_requires_device_id(self):
        with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
            librenms_probe_ops.probe_rules(_Conn(DEVICE), '  ')
        with self.assertRaisesMessage(ValueError, 'device_id 长度不能超过'):
            librenms_probe_ops.probe_rules(_Conn(DEVICE), 'x' * 200)

    def test_missing_device_raises_lookup(self):
        with mock.patch(
            'netops.engine.services.snmp_hardware_poller_service.inspect_librenms_hardware_rules',
        ) as engine:
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                librenms_probe_ops.probe_rules(_Conn(), 'device-x')
        engine.assert_not_called()

    def test_probe_returns_whitelisted_summary(self):
        result, engine = _probe()
        engine.assert_awaited_once()
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'success')
        self.assertEqual(result['hostname'], 'edge-sw')
        self.assertEqual(result['rule']['source_commit'], 'commit-a')
        self.assertEqual(result['sensor_count'], 1)
        self.assertEqual(result['sensors'][0]['sensor_key'], 'temperature.1')
        self.assertNotIn('target_ip', result['sensors'][0])
        self.assertNotIn('raw_response', result['sensors'][0])
        self.assertEqual(result['category_results'][0]['component_class'], 'temperature')
        self.assertNotIn('192.0.2.10', repr(result))
        self.assertFalse(result['truncated'])

    def test_unverified_rule_is_dropped(self):
        result, _engine = _probe(verified=False)
        self.assertFalse(result['success'])
        self.assertIsNone(result['rule'])

    def test_untrusted_sensor_is_dropped(self):
        result, _engine = _probe(trusted=False)
        self.assertEqual(result['sensors'], [])
        self.assertEqual(result['sensor_count'], 0)

    def test_probe_caps_sensor_and_category_counts(self):
        probe = {
            **PROBE,
            'sensors': [
                {**SENSOR, 'sensor_key': f'temp.{index}'} for index in range(150)
            ],
            'category_results': [
                {'component_class': 'temperature', 'sensor_count': 1}
                for _index in range(40)
            ],
        }
        result, _engine = _probe(probe)
        self.assertEqual(len(result['sensors']), 100)
        self.assertEqual(len(result['category_results']), 30)
        self.assertTrue(result['truncated'])

    def test_engine_error_propagates(self):
        with mock.patch(
            'netops.engine.services.snmp_hardware_poller_service.inspect_librenms_hardware_rules',
            new=mock.AsyncMock(side_effect=RuntimeError('snmp timeout')),
        ), _patch_policy()[0], _patch_policy()[1]:
            with self.assertRaisesMessage(RuntimeError, 'snmp timeout'):
                librenms_probe_ops.probe_rules(_Conn(DEVICE), 'device-1')


class ProbeRouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-device-librenms-rule-probe', args=['device-1']),
            '/api/netops/devices/device-1/librenms-rule-probe/',
        )

    def test_requires_device_view_permission(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['librenms_rule_probe'],
            'netops.device.view',
        )

    def test_view_mirrors_event(self):
        view = DeviceViewSet()
        request = SimpleNamespace(
            method='POST', query_params={}, data={},
            user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
        )
        view.request = request
        with mock.patch.object(
            librenms_probe_ops, 'probe_rules', return_value={
                'device_id': 'device-1', 'hostname': 'edge-sw', 'status': 'success',
                'success': True, 'sensor_count': 3, 'rule': {'source_commit': 'commit-a'},
            },
        ), mock.patch(
            'netops.inventory.views.engine_connection',
            return_value=_Context(_Conn(DEVICE)),
        ), mock.patch('netops.inventory.views.mirror_event') as event:
            response = view.librenms_rule_probe(request, pk='device-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['sensor_count'], 3)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.device.librenms_rule_probe',
        )
        self.assertEqual(event.call_args.kwargs['metadata']['sensor_count'], 3)

    def test_view_maps_missing_device_and_records_failure(self):
        view = DeviceViewSet()
        request = SimpleNamespace(
            method='POST', query_params={}, data={},
            user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
        )
        view.request = request
        with mock.patch.object(
            librenms_probe_ops, 'probe_rules',
            side_effect=LookupError('设备不存在。'),
        ), mock.patch(
            'netops.inventory.views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch('netops.inventory.views.mirror_failure') as failure:
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                view.librenms_rule_probe(request, pk='device-x')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.device.librenms_rule_probe',
        )


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False
