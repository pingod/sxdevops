"""宿主机资源采样、阈值与接口单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import host_resources, views as monitoring_views
from netops.monitoring.views import (
    HostResourceRecordView,
    HostResourceView,
    _host_range_hours,
)


class FakeCursor:
    def __init__(self, fetchone_value=None, fetchall_value=None):
        self._fetchone = fetchone_value
        self._fetchall = fetchall_value

    def fetchone(self):
        return self._fetchone

    def fetchall(self):
        return self._fetchall or []


class FakeConn:
    """按 SQL 首词路由结果，记录所有调用。"""

    def __init__(self, rows_by_keyword=None, sample_rows=None):
        self.calls = []
        self.committed = False
        self.rows_by_keyword = rows_by_keyword or {}
        self.sample_rows = list(sample_rows or [])

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()), params))
        normalized = ' '.join(sql.split()).upper()
        for keyword, result in self.rows_by_keyword.items():
            if keyword.upper() in normalized:
                if isinstance(result, Exception):
                    raise result
                if callable(result):
                    return result(params)
                return result
        if normalized.startswith('SELECT 1'):
            return FakeCursor(fetchone_value=(1,))
        if normalized.startswith('SELECT'):
            if 'HOST_RESOURCE_SAMPLES' in normalized:
                return FakeCursor(fetchone_value=self.sample_rows[-1] if self.sample_rows else None)
            return FakeCursor()
        return FakeCursor()

    def commit(self):
        self.committed = True


def _sample_row(**overrides):
    row = {
        'ts': '2026-12-01T00:00:00Z',
        'status': 'healthy',
        'cpu_percent': 12.5,
        'memory_percent': 40.0,
        'disk_percent': 55.5,
        'load_1m': 0.8,
        'process_memory_mb': 256.0,
        'process_cpu_percent': 3.5,
        'memory_used_gb': 6.4,
        'memory_total_gb': 16.0,
        'disk_used_gb': 111.0,
        'disk_total_gb': 200.0,
        'disk_free_gb': 89.0,
        'uptime_hours': 120.5,
        'database_ok': 1,
        'database_status': 'connected',
    }
    row.update(overrides)
    return row


def _snapshot(**overrides):
    snapshot = {
        'metrics_available': True,
        'cpu_percent': 10.0,
        'memory_percent': 20.0,
        'memory_used_gb': 3.2,
        'memory_total_gb': 16.0,
        'disk_percent': 30.0,
        'disk_used_gb': 60.0,
        'disk_total_gb': 200.0,
        'disk_free_gb': 140.0,
        'load_1m': 0.5,
        'process_memory_mb': 200.0,
        'process_cpu_percent': 2.0,
        'uptime_hours': 12.0,
        'database_ok': True,
        'database_status': 'connected',
        'hostname': '{{HOSTNAME_hosttest01}}',
        'platform': 'posix',
        'updated_at': '2026-12-01T00:00:00Z',
        'status': 'healthy',
    }
    snapshot.update(overrides)
    return snapshot


class HostResourceRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-host-resource'),
            '/api/netops/monitoring/host-resources/',
        )
        self.assertEqual(
            reverse('netops-monitoring-host-resource-record'),
            '/api/netops/monitoring/host-resources/record/',
        )

    def test_host_resource_routes_resolve_before_monitoring_detail(self):
        self.assertIs(
            resolve('/api/netops/monitoring/host-resources/').func.view_class,
            HostResourceView,
        )
        self.assertIs(
            resolve('/api/netops/monitoring/host-resources/record/').func.view_class,
            HostResourceRecordView,
        )

    def test_permissions(self):
        self.assertEqual(HostResourceView.required_permissions, ('netops.monitoring.view',))
        self.assertEqual(HostResourceRecordView.required_permissions, ('netops.monitoring.manage',))


class ThresholdTests(SimpleTestCase):
    def test_defaults_when_no_rules(self):
        conn = FakeConn()
        thresholds = host_resources.load_thresholds(conn)
        self.assertEqual(thresholds['cpu_percent']['warn'], 75.0)
        self.assertEqual(thresholds['cpu_percent']['critical'], 90.0)
        self.assertTrue(thresholds['disk_percent']['enabled'])

    def test_merges_enabled_rules(self):
        def execute(sql, params=()):
            metric = params[1]
            rows = {
                'host_cpu': [
                    {'threshold': 95.0, 'severity': 'critical', 'enabled': 1},
                    {'threshold': 70.0, 'severity': 'major', 'enabled': 1},
                    {'threshold': 10.0, 'severity': 'major', 'enabled': 0},
                ],
                'host_memory': [],
                'host_disk': [{'threshold': 85.0, 'severity': 'major', 'enabled': 1}],
            }[metric]
            return FakeCursor(fetchall_value=rows)

        conn = mock.MagicMock()
        conn.execute.side_effect = execute
        thresholds = host_resources.load_thresholds(conn)
        self.assertEqual(thresholds['cpu_percent']['warn'], 70.0)
        self.assertEqual(thresholds['cpu_percent']['critical'], 95.0)
        self.assertEqual(thresholds['memory_percent']['warn'], 80.0)
        self.assertEqual(thresholds['memory_percent']['critical'], 90.0)
        self.assertEqual(thresholds['disk_percent']['warn'], 85.0)
        self.assertIsNone(thresholds['disk_percent']['critical'])

    def test_evaluate_status(self):
        thresholds = {
            'cpu_percent': {'warn': 70.0, 'critical': 90.0, 'enabled': True},
            'memory_percent': {'warn': 80.0, 'critical': 95.0, 'enabled': True},
            'disk_percent': {'warn': 85.0, 'critical': 95.0, 'enabled': True},
        }
        self.assertEqual(
            host_resources.evaluate_status(_snapshot(cpu_percent=75.0), thresholds),
            'degraded',
        )
        self.assertEqual(
            host_resources.evaluate_status(_snapshot(memory_percent=96.0), thresholds),
            'critical',
        )
        self.assertEqual(
            host_resources.evaluate_status(_snapshot(database_ok=False), thresholds),
            'critical',
        )
        self.assertEqual(host_resources.evaluate_status(_snapshot(), thresholds), 'healthy')


class CollectSnapshotTests(SimpleTestCase):
    def _patch_metrics(self, **overrides):
        return mock.patch.multiple(
            host_resources,
            collect_host_metrics=mock.Mock(return_value={
                'metrics_available': True,
                'cpu_percent': overrides.get('cpu_percent', 10.0),
                'memory_percent': overrides.get('memory_percent', 20.0),
                'memory_used_gb': 3.2,
                'memory_total_gb': 16.0,
                'load_1m': 0.5,
                'process_memory_mb': 200.0,
                'process_cpu_percent': 2.0,
                'uptime_hours': 12.0,
            }),
            _disk_usage=mock.Mock(return_value={
                'disk_total_gb': 200.0,
                'disk_used_gb': 60.0,
                'disk_free_gb': 140.0,
                'disk_percent': overrides.get('disk_percent', 30.0),
            }),
            load_thresholds=mock.Mock(return_value={
                'cpu_percent': {'warn': 70.0, 'critical': 90.0, 'enabled': True, 'title': 'CPU'},
                'memory_percent': {'warn': 80.0, 'critical': 95.0, 'enabled': True, 'title': '内存'},
                'disk_percent': {'warn': 85.0, 'critical': 95.0, 'enabled': True, 'title': '磁盘'},
            }),
        )

    def test_marks_degraded_and_builds_alerts(self):
        conn = FakeConn()
        with self._patch_metrics(cpu_percent=72.0):
            snapshot = host_resources.collect_snapshot(conn)
        self.assertEqual(snapshot['status'], 'degraded')
        self.assertEqual(snapshot['database_ok'], True)
        self.assertEqual(snapshot['active_alert_count'], 1)
        self.assertEqual(snapshot['active_alerts'][0]['metric_key'], 'cpu_percent')
        self.assertEqual(snapshot['active_alerts'][0]['severity'], 'major')

    def test_database_failure_is_critical(self):
        conn = FakeConn(rows_by_keyword={'SELECT 1': RuntimeError('db down')})
        with self._patch_metrics():
            snapshot = host_resources.collect_snapshot(conn)
        self.assertFalse(snapshot['database_ok'])
        self.assertEqual(snapshot['database_status'], 'unavailable')
        self.assertEqual(snapshot['status'], 'critical')
        self.assertIn('database_status', [item['metric_key'] for item in snapshot['active_alerts']])

    def test_without_psutil_skips_cpu_and_memory(self):
        with mock.patch.object(host_resources, '_psutil_module', return_value=None):
            metrics = host_resources.collect_host_metrics()
        self.assertFalse(metrics['metrics_available'])
        self.assertIsNone(metrics['cpu_percent'])
        self.assertIsNone(metrics['memory_percent'])


class RecordSnapshotTests(SimpleTestCase):
    def test_inserts_prunes_and_commits(self):
        conn = FakeConn()
        snapshot = _snapshot()
        result = host_resources.record_snapshot(conn, snapshot=snapshot)
        self.assertIs(result, snapshot)
        statements = [call[0] for call in conn.calls]
        self.assertTrue(any(sql.startswith('INSERT INTO host_resource_samples') for sql in statements))
        self.assertTrue(any(sql.startswith('DELETE FROM host_resource_samples') for sql in statements))
        insert = next(call for call in conn.calls if call[0].startswith('INSERT INTO host_resource_samples'))
        self.assertEqual(len(insert[1]), 16)
        self.assertEqual(insert[1][0], '2026-12-01T00:00:00Z')
        self.assertTrue(conn.committed)

    def test_collects_when_snapshot_missing(self):
        conn = FakeConn()
        with mock.patch.object(host_resources, 'collect_snapshot', return_value=_snapshot()) as collector:
            host_resources.record_snapshot(conn)
        collector.assert_called_once_with(conn)


class LatestAndPayloadTests(SimpleTestCase):
    def test_latest_normalizes_row(self):
        conn = FakeConn(sample_rows=[_sample_row()])
        with mock.patch.object(host_resources, 'load_thresholds', return_value={}):
            sample = host_resources.latest(conn)
        self.assertTrue(sample['database_ok'])
        self.assertEqual(sample['cpu_percent'], 12.5)
        self.assertEqual(sample['active_alert_count'], 0)
        self.assertIsInstance(sample['sample_age_seconds'], int)

    def test_latest_returns_none_without_samples(self):
        self.assertIsNone(host_resources.latest(FakeConn()))

    def test_payload_backfills_missing_samples(self):
        conn = FakeConn()
        current = _snapshot(thresholds={}, active_alerts=[], active_alert_count=0)
        series = [host_resources._normalize_sample(_sample_row())]
        with mock.patch.object(
            host_resources, 'latest', side_effect=[None, current],
        ), mock.patch.object(
            host_resources, '_load_series', return_value=series,
        ), mock.patch.object(
            host_resources, 'record_snapshot',
        ) as recorder, mock.patch.object(
            host_resources, 'recent_alerts', return_value=[],
        ):
            payload = host_resources.payload(conn, 24)
        recorder.assert_called_once_with(conn)
        self.assertEqual(payload['sample_count'], 1)
        self.assertEqual(payload['resolution_hint'], '5m')
        self.assertEqual(payload['range_hours'], 24)
        self.assertEqual(payload['series'][0]['ts'], '2026-12-01T00:00:00Z')

    def test_recent_alerts_are_normalized(self):
        conn = mock.MagicMock()
        conn.execute.return_value.fetchall.return_value = [{
            'id': 'alert-1', 'severity': 'major', 'title': 'CPU',
            'message': 'CPU 使用率过高', 'metric_key': 'cpu_percent',
            'created_at': '2026-12-01T00:00:00Z', 'resolved_at': None,
        }]
        alerts = host_resources.recent_alerts(conn, 24)
        self.assertEqual(alerts[0]['id'], 'alert-1')
        self.assertEqual(alerts[0]['metric_key'], 'cpu_percent')


class DownsampleTests(SimpleTestCase):
    def test_downsample_limits_points_and_keeps_worst_status(self):
        rows = [
            {
                'ts': f'2026-12-01T00:{index // 60:02d}:{index % 60:02d}Z',
                'status': 'critical' if index == 150 else 'healthy',
                'database_ok': True,
                'database_status': 'connected',
                'cpu_percent': 10.0,
                'memory_percent': 20.0,
                'disk_percent': 30.0,
                'load_1m': 0.5,
                'process_memory_mb': 100.0,
                'process_cpu_percent': 1.0,
                'memory_used_gb': 3.0,
                'memory_total_gb': 16.0,
                'disk_used_gb': 60.0,
                'disk_total_gb': 200.0,
                'disk_free_gb': 140.0,
                'uptime_hours': 10.0,
            }
            for index in range(300)
        ]
        result = host_resources.downsample(rows, 240)
        self.assertLessEqual(len(result), 240)
        self.assertIn('critical', [point['status'] for point in result])
        self.assertAlmostEqual(result[0]['cpu_percent'], 10.0)


class RangeAndViewTests(SimpleTestCase):
    def test_range_validation(self):
        self.assertEqual(_host_range_hours(SimpleNamespace(query_params={})), 24)
        self.assertEqual(
            _host_range_hours(SimpleNamespace(query_params={'range_hours': '168'})), 168,
        )
        with self.assertRaisesMessage(ValidationError, '1–168'):
            _host_range_hours(SimpleNamespace(query_params={'range_hours': '0'}))
        with self.assertRaisesMessage(ValidationError, '1–168'):
            _host_range_hours(SimpleNamespace(query_params={'range_hours': 'abc'}))

    def test_view_returns_payload(self):
        payload = {'current': None, 'series': [], 'alerts': []}
        view = HostResourceView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=_fake_connection(FakeConn()),
        ), mock.patch.object(
            monitoring_views.host_resources, 'payload', return_value=payload,
        ):
            response = view.get(SimpleNamespace(query_params={}))
        self.assertEqual(response.data, payload)

    def test_record_view_mirrors_event(self):
        snapshot = _snapshot()
        view = HostResourceRecordView()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=_fake_connection(FakeConn()),
        ), mock.patch.object(
            monitoring_views.host_resources, 'record_snapshot', return_value=snapshot,
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = view.post(SimpleNamespace())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['status'], 'healthy')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.monitoring.host_resource_record',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['status'], 'healthy')


@contextmanager
def _fake_connection(conn):
    yield conn