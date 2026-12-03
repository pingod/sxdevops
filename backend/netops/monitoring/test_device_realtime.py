"""设备实时流量与硬件状态接口的单元测试（不访问 nexora 数据库）。"""
import json
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import device_health_views, device_realtime_ops
from netops.monitoring.device_health_views import DeviceRealtimeView

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
LOAD = 'netops.engine.services.device_health_service.load_devices_for_health'
COMPONENTS = (
    'netops.engine.services.snmp_hardware_status_service'
    '.current_hardware_component_statuses'
)


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 关键字应答设备采样、接口采样与计数器快照。"""

    def __init__(self, telemetry=None, interfaces=None, counters=None):
        self.telemetry = telemetry or []
        self.interfaces = interfaces or []
        self.counters = counters
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'DEVICE_TELEMETRY_SAMPLES' in text:
            return _Result(self.telemetry)
        if 'INTERFACE_TELEMETRY_RAW' in text:
            return _Result(self.interfaces)
        if 'SNMP_INTERFACE_COUNTER_SAMPLES' in text:
            return _Result([self.counters] if self.counters else [])
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _scope():
    return SimpleNamespace(
        tenant_id='tenant-1', site_ids=None, device_group_ids=None,
    )


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


def _view(view_class, request):
    view = view_class()
    view.request = request
    return view


def _device(**overrides):
    payload = {
        'id': 'device-1',
        'asset_id': 'asset-1',
        'tenant_id': 'tenant-1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
        'device_category': 'switch',
        'status': 'active',
        'cpu_usage': 91,
        'memory_usage': 88,
        'temp': 55,
        'fan_status': 'ok',
        'psu_status': 'redundant',
        'username': 'admin',
        'password': 'should-not-leak',
        'snmp_community': 'private',
    }
    payload.update(overrides)
    return payload


def _server_device(**overrides):
    return _device(platform='linux', device_category='server', **overrides)


def _load(device):
    return mock.patch(LOAD, return_value=[device])


def _patched(device, conn, hardware=None, components=None):
    """组合范围、设备加载、硬件状态与指标后端。"""
    hardware = hardware if hardware is not None else {}
    components = components if components is not None else {
        'fan_status': None, 'psu_status': None,
    }
    return [
        mock.patch(SCOPE, return_value=_scope()),
        _load(device),
        mock.patch(COMPONENTS, return_value=components),
        mock.patch.object(device_realtime_ops, '_hardware_values', return_value=hardware),
    ]


def _enter(patches):
    for patch in patches:
        patch.start()
    return patches


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse(
                'netops-monitoring-device-realtime',
                kwargs={'device_id': 'device-1'},
            ),
            '/api/netops/monitoring/device/device-1/realtime/',
        )

    def test_view_requires_monitoring_view(self):
        self.assertEqual(
            DeviceRealtimeView.required_permissions, ('netops.monitoring.view',),
        )

    def test_router_prefix_set_unchanged(self):
        from netops.monitoring.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertNotIn('device', prefixes)
        self.assertIn('monitoring', prefixes)


class BoundsTests(SimpleTestCase):
    def test_window_minutes_default_and_bounds(self):
        self.assertEqual(device_realtime_ops.window_minutes({}), 15)
        self.assertEqual(
            device_realtime_ops.window_minutes({'window_minutes': '180'}), 180,
        )
        for value in ('0', '181', 'abc'):
            with self.assertRaisesMessage(ValueError, 'window_minutes'):
                device_realtime_ops.window_minutes({'window_minutes': value})

    def test_limit_default_and_bounds(self):
        self.assertEqual(device_realtime_ops.sample_limit({}), 600)
        self.assertEqual(device_realtime_ops.sample_limit({'limit': '50'}), 50)
        for value in ('49', '2001', 'x'):
            with self.assertRaisesMessage(ValueError, 'limit'):
                device_realtime_ops.sample_limit({'limit': value})

    def test_provider_mode(self):
        self.assertIsNone(device_realtime_ops.provider_mode({}))
        self.assertEqual(
            device_realtime_ops.provider_mode({'provider': 'SHADOW'}), 'shadow',
        )
        with self.assertRaisesMessage(ValueError, 'provider'):
            device_realtime_ops.provider_mode({'provider': 'prometheus'})


class ServerRealtimeTests(SimpleTestCase):
    def _telemetry(self):
        return [
            {
                'ts': '2026-12-03T10:00:00+00:00', 'cpu_load': 1.2,
                'cpu_util': 31.5, 'mem_avail': 2048.0, 'swap_util': 0.5,
                'io_wait': 2.0, 'io_latency': 1.1, 'disk_util': 40.0,
                'inode_util': 12.0, 'tcp_conns': 120, 'tcp_retrans': 1.0,
                'tcp_estab': 100, 'tcp_time_wait': 5, 'tcp_close_wait': 1,
                'tcp_syn_recv': 0, 'tcp_listen': 8, 'process_health': 1,
                'service_sshd': 1, 'service_crond': 1, 'service_docker': 0,
                'tenant_id': 'tenant-1',
            },
            {
                'ts': '2026-12-03T10:01:00+00:00', 'cpu_load': 1.4,
                'cpu_util': 33.0, 'mem_avail': 2000.0, 'swap_util': 0.5,
                'io_wait': 2.1, 'io_latency': 1.2, 'disk_util': 41.0,
                'inode_util': 12.0, 'tcp_conns': 121, 'tcp_retrans': 1.0,
                'tcp_estab': 101, 'tcp_time_wait': 5, 'tcp_close_wait': 1,
                'tcp_syn_recv': 0, 'tcp_listen': 8, 'process_health': 1,
                'service_sshd': 1, 'service_crond': 1, 'service_docker': 0,
            },
        ]

    def test_server_branch_projects_samples(self):
        conn = _Conn(telemetry=self._telemetry())
        patches = _enter(_patched(
            _server_device(), conn,
            hardware={'cpu_usage': 31.5, 'memory_usage': 60.0,
                      'temp': 42.0, 'uptime_seconds': 3600},
        ))
        try:
            payload = device_realtime_ops.realtime(conn, {}, 'device-1', {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertTrue(payload['is_server'])
        self.assertEqual(payload['window_minutes'], 15)
        self.assertEqual(payload['limit'], 600)
        self.assertEqual(payload['device']['cpu_usage'], 31.5)
        self.assertEqual(payload['device']['uptime_seconds'], 3600)
        self.assertEqual(len(payload['series']), 2)
        self.assertEqual(payload['series'][1]['tcp_conns'], 121)
        self.assertNotIn('tenant_id', payload['series'][0])
        self.assertNotIn('password', payload['device'])
        self.assertNotIn('snmp_community', payload['device'])
        self.assertNotIn('username', payload['device'])
        self.assertNotIn('latest_interfaces', payload)

    def test_missing_device_raises_lookup(self):
        conn = _Conn()
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            LOAD, return_value=[],
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                device_realtime_ops.realtime(conn, {}, 'missing', {})

    def test_hardware_provider_failure_keeps_flow(self):
        conn = _Conn(telemetry=self._telemetry())
        patches = [
            mock.patch(SCOPE, return_value=_scope()),
            _load(_server_device()),
            mock.patch(COMPONENTS, return_value={
                'fan_status': 'failed', 'psu_status': 'ok',
            }),
            mock.patch.object(
                device_realtime_ops, '_hardware_values',
                side_effect=RuntimeError('provider down'),
            ),
        ]
        _enter(patches)
        try:
            payload = device_realtime_ops.realtime(conn, {}, 'device-1', {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertIsNone(payload['device']['cpu_usage'])
        self.assertEqual(payload['device']['fan_status'], 'failed')
        self.assertEqual(payload['device']['psu_status'], 'ok')
        self.assertEqual(len(payload['series']), 2)


class SwitchRealtimeTests(SimpleTestCase):
    def _interfaces(self):
        return [
            {
                'ts': '2026-12-03T10:01:00+00:00', 'interface_name': 'Gi0/1',
                'status': 'up', 'speed_mbps': 1000.0, 'in_bps': 1000.0,
                'out_bps': 2000.0, 'bw_in_pct': 10.0, 'bw_out_pct': 20.0,
                'in_pkts': 100, 'out_pkts': 200, 'in_errors': 1, 'out_errors': 2,
                'in_discards': 3, 'out_discards': 4, 'fcs_errors': 5,
                'frame_too_long_errors': 0, 'mac_rx_errors': 0,
                'symbol_errors': 0, 'packet_counter_source': 'snmp',
                'fcs_source': 'snmp',
            },
            {
                'ts': '2026-12-03T10:00:00+00:00', 'interface_name': 'Gi0/1',
                'status': 'up', 'speed_mbps': 1000.0, 'in_bps': 900.0,
                'out_bps': 1800.0, 'bw_in_pct': 9.0, 'bw_out_pct': 18.0,
                'in_pkts': 90, 'out_pkts': 180, 'in_errors': 1, 'out_errors': 2,
                'in_discards': 3, 'out_discards': 4, 'fcs_errors': 5,
                'frame_too_long_errors': 0, 'mac_rx_errors': 0,
                'symbol_errors': 0, 'packet_counter_source': 'snmp',
                'fcs_source': 'snmp',
            },
            {
                'ts': '2026-12-03T10:01:00+00:00', 'interface_name': 'Gi0/2',
                'status': 'down', 'speed_mbps': 1000.0, 'in_bps': 0.0,
                'out_bps': 0.0, 'bw_in_pct': 0.0, 'bw_out_pct': 0.0,
                'in_pkts': 0, 'out_pkts': 0, 'in_errors': 0, 'out_errors': 0,
                'in_discards': 0, 'out_discards': 0, 'fcs_errors': 0,
                'frame_too_long_errors': 0, 'mac_rx_errors': 0,
                'symbol_errors': 0, 'packet_counter_source': None,
                'fcs_source': None,
            },
            {
                'ts': '2026-12-03T10:01:00+00:00', 'interface_name': 'Vlan10',
                'status': 'up', 'speed_mbps': 1000.0, 'in_bps': 9999.0,
                'out_bps': 9999.0, 'bw_in_pct': 99.0, 'bw_out_pct': 99.0,
                'in_pkts': 1, 'out_pkts': 1, 'in_errors': 0, 'out_errors': 0,
                'in_discards': 0, 'out_discards': 0, 'fcs_errors': 0,
                'frame_too_long_errors': 0, 'mac_rx_errors': 0,
                'symbol_errors': 0, 'packet_counter_source': None,
                'fcs_source': None,
            },
            {
                'ts': '2026-12-03T10:01:00+00:00',
                'interface_name': 'GigabitEthernet1/0/1.100',
                'status': 'up', 'speed_mbps': 1000.0, 'in_bps': 8888.0,
                'out_bps': 8888.0, 'bw_in_pct': 88.0, 'bw_out_pct': 88.0,
                'in_pkts': 1, 'out_pkts': 1, 'in_errors': 0, 'out_errors': 0,
                'in_discards': 0, 'out_discards': 0, 'fcs_errors': 0,
                'frame_too_long_errors': 0, 'mac_rx_errors': 0,
                'symbol_errors': 0, 'packet_counter_source': None,
                'fcs_source': None,
            },
        ]

    def _counters(self):
        return {
            'values_json': json.dumps({
                'Gi0/1': {
                    'name': 'Gi0/1', 'in_octets': 123456, 'out_octets': 654321,
                    'counter_width': 64, 'counter_source': 'ifHCInOctets',
                    'counter_mode': 'hc', 'counter_quality': 'good',
                    'counter_quality_reason': 'trusted',
                    'in_packets_total': 1000, 'out_packets_total': 2000,
                    'fcs_errors': 7, 'fcs_source': 'snmp',
                },
            }),
            'sampled_at': '2026-12-03T10:01:00+00:00',
        }

    def test_switch_branch_filters_virtual_and_aggregates(self):
        conn = _Conn(interfaces=self._interfaces(), counters=self._counters())
        patches = _enter(_patched(_device(), conn))
        try:
            payload = device_realtime_ops.realtime(conn, {}, 'device-1', {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertFalse(payload['is_server'])
        names = [item['interface_name'] for item in payload['latest_interfaces']]
        self.assertEqual(names, ['Gi0/1'])
        latest = payload['latest_interfaces'][0]
        self.assertEqual(latest['in_bps'], 1000.0)
        self.assertEqual(latest['in_octets'], 123456)
        self.assertEqual(latest['counter_width'], 64)
        self.assertEqual(latest['counter_quality'], 'good')
        self.assertEqual(latest['counter_sampled_at'], '2026-12-03T10:01:00+00:00')
        self.assertEqual(latest['fcs_errors'], 7)
        self.assertNotIn('id', latest)
        summary = payload['summary']
        self.assertEqual(summary['in_bps'], 1000.0)
        self.assertEqual(summary['out_bps'], 2000.0)
        self.assertEqual(summary['errors'], 3)
        self.assertEqual(summary['drops'], 7)
        self.assertEqual(summary['crc_errors'], 7)
        self.assertEqual(len(payload['series']), 2)
        self.assertEqual(payload['series'][-1]['ts'], '2026-12-03T10:01:00+00:00')
        self.assertEqual(payload['series'][-1]['in_bps'], 1000.0)

    def test_switch_without_counter_snapshot(self):
        conn = _Conn(interfaces=self._interfaces())
        patches = _enter(_patched(_device(), conn))
        try:
            payload = device_realtime_ops.realtime(conn, {}, 'device-1', {})
        finally:
            for patch in patches:
                patch.stop()
        latest = payload['latest_interfaces'][0]
        self.assertIsNone(latest['in_octets'])
        self.assertIsNone(latest['counter_width'])
        self.assertEqual(latest['in_pkts'], 100)

    def test_virtual_only_device_returns_empty(self):
        rows = [row for row in self._interfaces() if row['interface_name'] == 'Vlan10']
        conn = _Conn(interfaces=rows)
        patches = _enter(_patched(_device(), conn))
        try:
            payload = device_realtime_ops.realtime(conn, {}, 'device-1', {})
        finally:
            for patch in patches:
                patch.stop()
        self.assertEqual(payload['latest_interfaces'], [])
        self.assertEqual(payload['series'], [])
        self.assertEqual(payload['summary']['in_bps'], 0.0)


class DeviceRealtimeViewTests(SimpleTestCase):
    def test_view_returns_payload(self):
        payload = {'device': {'id': 'device-1'}, 'is_server': False}
        request = _request()
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            device_realtime_ops, 'realtime', return_value=payload,
        ):
            response = _view(DeviceRealtimeView, request).get(
                request, device_id='device-1',
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)

    def test_view_translates_missing_device(self):
        request = _request()
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch(SCOPE, return_value=_scope()), mock.patch(
            LOAD, return_value=[],
        ):
            with self.assertRaises(NotFound):
                _view(DeviceRealtimeView, request).get(
                    request, device_id='device-x',
                )

    def test_view_translates_invalid_window(self):
        request = _request({'window_minutes': '0'})
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            with self.assertRaisesMessage(ValidationError, 'window_minutes'):
                _view(DeviceRealtimeView, request).get(
                    request, device_id='device-1',
                )
