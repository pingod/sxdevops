"""单设备流量趋势接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import device_health_views, device_trend_ops
from netops.monitoring.device_health_views import DeviceTrendView

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
LOAD = 'netops.engine.services.device_health_service.load_devices_for_health'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, samples=None, hourly=None, raw=None, minute=None):
        self.samples = samples or []
        self.hourly = hourly or []
        self.raw = raw or []
        self.minute = minute or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'DEVICE_TELEMETRY_SAMPLES' in text:
            return _Result(self.samples)
        if 'DEVICE_TELEMETRY_HOURLY' in text:
            return _Result(self.hourly)
        if 'INTERFACE_TELEMETRY_RAW' in text:
            return _Result(self.raw)
        if 'INTERFACE_TELEMETRY_1M' in text:
            return _Result(self.minute)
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


def _device(**overrides):
    payload = {
        'id': 'device-1',
        'hostname': 'edge-r1',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
        'device_category': 'switch',
        'status': 'online',
        'tenant_id': 'tenant-1',
        'username': 'admin',
        'snmp_community': 'private',
    }
    payload.update(overrides)
    return payload


def _server_device(**overrides):
    return _device(platform='linux', device_category='server', **overrides)


def _patch(device, conn):
    return [
        mock.patch(SCOPE, return_value=_scope()),
        mock.patch(LOAD, return_value=[device]),
        mock.patch.object(device_health_views, 'engine_connection', lambda: _connection(conn)),
    ]


def _enter(patches):
    for patch in patches:
        patch.start()


def _exit(patches):
    for patch in patches:
        patch.stop()


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-device-trend', kwargs={'device_id': 'device-1'}),
            '/api/netops/monitoring/device/device-1/trend/',
        )

    def test_view_requires_monitoring_view(self):
        self.assertEqual(
            DeviceTrendView.required_permissions, ('netops.monitoring.view',),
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


class ParamTests(SimpleTestCase):
    def test_range_hours_bounds(self):
        self.assertEqual(device_trend_ops.range_hours({}), 24)
        self.assertEqual(device_trend_ops.range_hours({'range_hours': '720'}), 720)
        for value in ('0', '721', 'abc'):
            with self.assertRaisesMessage(ValueError, 'range_hours'):
                device_trend_ops.range_hours({'range_hours': value})

    def test_resolution_enum(self):
        self.assertEqual(device_trend_ops.resolution({}), 'auto')
        self.assertEqual(device_trend_ops.resolution({'resolution': '5M'}), '5m')
        with self.assertRaisesMessage(ValueError, 'resolution'):
            device_trend_ops.resolution({'resolution': '1h'})

    def test_provider_only_native(self):
        self.assertEqual(device_trend_ops.provider({}), 'native')
        for value in ('victoriametrics', 'shadow'):
            with self.assertRaisesMessage(ValueError, 'provider'):
                device_trend_ops.provider({'provider': value})

    def test_interface_name(self):
        self.assertIsNone(device_trend_ops.interface_name({}))
        self.assertIsNone(device_trend_ops.interface_name({'interface_name': '  '}))
        self.assertEqual(
            device_trend_ops.interface_name({'interface_name': ' Gi0/1 '}),
            'Gi0/1',
        )

    def test_time_window_defaults_and_validation(self):
        start, end = device_trend_ops.time_window({'range_hours': '2'})
        self.assertEqual((end - start).total_seconds(), 7200)
        start, end = device_trend_ops.time_window({
            'start_time': '2026-12-01T00:00:00Z',
            'end_time': '2026-12-01T06:00:00+00:00',
        })
        self.assertEqual(start.isoformat(), '2026-12-01T00:00:00+00:00')
        self.assertEqual(end.isoformat(), '2026-12-01T06:00:00+00:00')
        with self.assertRaisesMessage(ValueError, 'start_time'):
            device_trend_ops.time_window({
                'start_time': '2026-12-01T06:00:00',
                'end_time': '2026-12-01T06:00:00',
            })
        with self.assertRaisesMessage(ValueError, 'end_time'):
            device_trend_ops.time_window({'end_time': 'not-a-time'})


class BucketTests(SimpleTestCase):
    def test_fill_missing_buckets(self):
        start = device_trend_ops._parse_ts('2026-12-01T00:00:00Z', 't')
        end = device_trend_ops._parse_ts('2026-12-01T00:02:00Z', 't')
        rows = [{
            'ts_minute': '2026-12-01T00:01:00+00:00',
            'total_in_bps': 10.0,
        }]
        filled = device_trend_ops.fill_missing_buckets(rows, start, end, 60)
        self.assertEqual(len(filled), 3)
        self.assertIsNone(filled[0]['total_in_bps'])
        self.assertEqual(filled[1]['total_in_bps'], 10.0)
        self.assertIn('total_crc_errors', filled[0])

    def test_downsample_aggregates(self):
        rows = [
            {'ts_minute': '2026-12-01T00:00:00+00:00', 'total_in_bps': 10.0,
             'total_out_bps': 20.0, 'peak_bw_in_pct': 5.0, 'peak_bw_out_pct': 6.0,
             'total_in_pkts': 1, 'total_out_pkts': 2, 'total_errors': 0,
             'total_drops': 0, 'total_crc_errors': 0},
            {'ts_minute': '2026-12-01T00:01:00+00:00', 'total_in_bps': 30.0,
             'total_out_bps': 40.0, 'peak_bw_in_pct': 9.0, 'peak_bw_out_pct': 4.0,
             'total_in_pkts': 3, 'total_out_pkts': 4, 'total_errors': 1,
             'total_drops': 1, 'total_crc_errors': 2},
        ]
        result = device_trend_ops.downsample(rows, 300)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['total_in_bps'], 20.0)
        self.assertEqual(result[0]['peak_bw_in_pct'], 9.0)
        self.assertEqual(result[0]['total_in_pkts'], 4)
        self.assertEqual(result[0]['total_crc_errors'], 2)


class TrendTests(SimpleTestCase):
    def test_device_missing_raises_lookup(self):
        conn = _Conn()
        patches = [
            mock.patch(SCOPE, return_value=_scope()),
            mock.patch(LOAD, return_value=[]),
        ]
        _enter(patches)
        try:
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                device_trend_ops.trend(
                    conn, {'username': 'tester'}, 'device-1', {},
                )
        finally:
            _exit(patches)

    def test_network_default_uses_raw_series(self):
        conn = _Conn(raw=[{
            'ts_minute': '2026-12-01T00:00:00+00:00',
            'total_in_bps': '100', 'total_out_bps': '200',
            'peak_bw_in_pct': '1.5', 'peak_bw_out_pct': '2.5',
            'total_in_pkts': '10', 'total_out_pkts': '20',
            'total_errors': '0', 'total_drops': '0', 'total_crc_errors': '0',
        }])
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '6'},
            )
        finally:
            _exit(patches)
        self.assertFalse(payload['is_server'])
        self.assertEqual(payload['resolution'], '5s')
        self.assertEqual(payload['device']['id'], 'device-1')
        self.assertNotIn('snmp_community', payload['device'])
        item = payload['series'][0]
        self.assertEqual(
            set(item),
            {'ts_minute'} | set(device_trend_ops.INTERFACE_METRIC_KEYS),
        )
        self.assertEqual(item['total_in_bps'], 100.0)
        self.assertEqual(item['total_in_pkts'], 10)
        self.assertTrue(any('INTERFACE_TELEMETRY_RAW' in sql for sql, _ in conn.calls))

    def test_interface_filter_is_parameterized(self):
        conn = _Conn(raw=[])
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '6', 'interface_name': 'Gi0/1'},
            )
        finally:
            _exit(patches)
        sql, params = conn.calls[-1]
        self.assertIn('INTERFACE_NAME = ?', sql)
        self.assertEqual(params[-1], 'Gi0/1')

    def test_auto_long_window_uses_minute_buckets(self):
        conn = _Conn(minute=[])
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '48'},
            )
        finally:
            _exit(patches)
        self.assertEqual(payload['resolution'], '1m')
        self.assertTrue(any('INTERFACE_TELEMETRY_1M' in sql for sql, _ in conn.calls))

    def test_explicit_five_minute_downsampled(self):
        conn = _Conn(minute=[{
            'ts_minute': '2026-12-01T00:00:00+00:00',
            'total_in_bps': 10, 'total_out_bps': 20,
            'peak_bw_in_pct': 1, 'peak_bw_out_pct': 2,
            'total_in_pkts': 1, 'total_out_pkts': 1,
            'total_errors': 0, 'total_drops': 0, 'total_crc_errors': 0,
        }])
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '6', 'resolution': '5m'},
            )
        finally:
            _exit(patches)
        self.assertEqual(payload['resolution'], '5m')
        self.assertTrue(any('INTERFACE_TELEMETRY_1M' in sql for sql, _ in conn.calls))

    def test_server_short_window_uses_samples(self):
        conn = _Conn(samples=[{
            'ts_minute': '2026-12-01T00:00:00+00:00',
            'cpu_util': '42.5', 'mem_avail': '1024', 'tcp_conns': '8',
            'service_sshd': '1',
        }])
        patches = _patch(_server_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '6'},
            )
        finally:
            _exit(patches)
        self.assertTrue(payload['is_server'])
        self.assertEqual(payload['resolution'], '1m')
        item = payload['series'][0]
        self.assertEqual(set(item), set(device_trend_ops.SERVER_SAMPLE_FIELDS))
        self.assertEqual(item['cpu_util'], 42.5)
        self.assertEqual(item['tcp_conns'], 8)
        self.assertEqual(item['service_sshd'], 1)
        self.assertTrue(any('DEVICE_TELEMETRY_SAMPLES' in sql for sql, _ in conn.calls))

    def test_server_long_window_uses_hourly(self):
        conn = _Conn(hourly=[])
        patches = _patch(_server_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {'range_hours': '72'},
            )
        finally:
            _exit(patches)
        self.assertEqual(payload['resolution'], '5m')
        self.assertTrue(any('DEVICE_TELEMETRY_HOURLY' in sql for sql, _ in conn.calls))

    def test_time_window_echoed(self):
        conn = _Conn(raw=[])
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            payload = device_trend_ops.trend(
                conn, {'username': 'tester'}, 'device-1',
                {
                    'start_time': '2026-12-01T00:00:00Z',
                    'end_time': '2026-12-01T03:00:00Z',
                },
            )
        finally:
            _exit(patches)
        self.assertEqual(payload['start_time'], '2026-12-01T00:00:00+00:00')
        self.assertEqual(payload['end_time'], '2026-12-01T03:00:00+00:00')

    def test_invalid_resolution_raises_value_error(self):
        conn = _Conn()
        patches = _patch(_device(), conn)
        _enter(patches)
        try:
            with self.assertRaisesMessage(ValueError, 'resolution'):
                device_trend_ops.trend(
                    conn, {'username': 'tester'}, 'device-1',
                    {'resolution': '1h'},
                )
        finally:
            _exit(patches)


class ViewTests(SimpleTestCase):
    def test_success_returns_payload(self):
        payload = {'device': {'id': 'device-1'}, 'series': []}
        with mock.patch.object(device_health_views, '_run', return_value=payload) as run, \
                mock.patch.object(
                    device_health_views, 'engine_connection',
                    return_value=_connection(_Conn()),
                ), mock.patch.object(DeviceTrendView, 'netops_user', return_value={}):
            response = DeviceTrendView().get(
                _request({'range_hours': '6'}), device_id='device-1',
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(run.call_args.args[3], 'device-1')

    def test_missing_device_maps_to_404(self):
        with mock.patch.object(
            device_health_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            DeviceTrendView, 'netops_user', return_value={},
        ), mock.patch.object(
            device_trend_ops, 'trend',
            side_effect=LookupError('设备不存在。'),
        ):
            with self.assertRaises(NotFound):
                DeviceTrendView().get(_request(), device_id='device-1')

    def test_invalid_resolution_maps_to_400(self):
        with mock.patch.object(
            device_health_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            DeviceTrendView, 'netops_user', return_value={},
        ), mock.patch.object(
            device_trend_ops, 'trend',
            side_effect=ValueError('resolution 仅支持 auto、5s、1m 或 5m。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'resolution'):
                DeviceTrendView().get(_request(), device_id='device-1')
