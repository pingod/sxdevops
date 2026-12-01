"""设备健康快照采样、覆盖统计、接口与调度注册的单元测试。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.urls import resolve, reverse
from rest_framework.test import APIRequestFactory

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.management.commands.netops_scheduler import Command
from netops.monitoring import health_samples, views as monitoring_views
from netops.monitoring.views import HealthSampleView


class FakeCursor:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class FakeConn:
    def __init__(self, summary=None, recent=None):
        self.summary = summary if summary is not None else {
            'total_samples': 120,
            'devices_sampled': 6,
            'latest_ts': '2026-12-01T00:00:00+00:00',
        }
        self.recent = recent if recent is not None else {'samples_24h': 60}
        self.calls = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split())
        self.calls.append((normalized, params))
        if 'COUNT(DISTINCT' in normalized:
            return FakeCursor(self.summary)
        return FakeCursor(self.recent)


class _FakeHealthService:
    def __init__(self, result=None):
        self.result = result
        self.calls = 0

    def record_device_health_snapshot(self):
        self.calls += 1
        return self.result


class HealthSampleIntervalTests(SimpleTestCase):
    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS=45)
    def test_interval_reads_settings(self):
        self.assertEqual(health_samples.sample_interval(), 45)

    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS=5)
    def test_interval_clamps_low_value(self):
        self.assertEqual(
            health_samples.sample_interval(),
            health_samples.MIN_INTERVAL_SECONDS,
        )

    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS=99999)
    def test_interval_clamps_high_value(self):
        self.assertEqual(
            health_samples.sample_interval(),
            health_samples.MAX_INTERVAL_SECONDS,
        )

    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS='bad')
    def test_interval_falls_back_on_invalid_value(self):
        self.assertEqual(
            health_samples.sample_interval(),
            health_samples.DEFAULT_INTERVAL_SECONDS,
        )


class HealthSampleSamplingTests(SimpleTestCase):
    def test_sample_once_delegates_and_normalizes(self):
        fake = _FakeHealthService({
            'ts': '2026-12-01T00:00:00+00:00', 'sample_count': 6,
        })
        with mock.patch.object(health_samples, '_service', return_value=fake):
            payload = health_samples.sample_once()
        self.assertEqual(fake.calls, 1)
        self.assertEqual(payload['sample_count'], 6)
        self.assertEqual(payload['ts'], '2026-12-01T00:00:00+00:00')

    def test_sample_once_handles_empty_result(self):
        fake = _FakeHealthService(None)
        with mock.patch.object(health_samples, '_service', return_value=fake):
            payload = health_samples.sample_once()
        self.assertEqual(payload, {'ts': '', 'sample_count': 0})


class HealthSampleCoverageTests(SimpleTestCase):
    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS=90)
    def test_coverage_reads_summary_and_recent_window(self):
        conn = FakeConn()
        payload = health_samples.coverage(conn)
        self.assertEqual(payload['total_samples'], 120)
        self.assertEqual(payload['devices_sampled'], 6)
        self.assertEqual(payload['samples_24h'], 60)
        self.assertEqual(payload['latest_ts'], '2026-12-01T00:00:00+00:00')
        self.assertEqual(payload['retention_days'], 30)
        self.assertEqual(payload['sample_interval_seconds'], 90)
        self.assertEqual(len(conn.calls), 2)
        self.assertIn('WHERE ts >= ?', conn.calls[1][0])
        self.assertIn('generated_at', payload)

    def test_coverage_handles_empty_table(self):
        conn = FakeConn(summary={}, recent={})
        payload = health_samples.coverage(conn)
        self.assertIsNone(payload['latest_ts'])
        self.assertEqual(payload['total_samples'], 0)
        self.assertEqual(payload['devices_sampled'], 0)
        self.assertEqual(payload['samples_24h'], 0)


class HealthSampleRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-health-samples'),
            '/api/netops/monitoring/health-samples/',
        )

    def test_route_resolves_to_view(self):
        match = resolve('/api/netops/monitoring/health-samples/')
        self.assertIs(match.func.view_class, HealthSampleView)


class HealthSamplePermissionTests(SimpleTestCase):
    def _codes(self, method):
        view = HealthSampleView()
        view.request = APIRequestFactory().generic(
            method, '/api/netops/monitoring/health-samples/',
        )
        permissions = view.get_permissions()
        return permissions[-1].required_permissions

    def test_get_requires_view(self):
        self.assertEqual(self._codes('GET'), ('netops.monitoring.view',))

    def test_post_requires_manage(self):
        self.assertEqual(self._codes('POST'), ('netops.monitoring.manage',))


class HealthSampleViewTests(SimpleTestCase):
    def _request(self):
        return SimpleNamespace(method='GET')

    def test_get_returns_coverage(self):
        payload = {'latest_ts': None, 'total_samples': 0}
        conn = FakeConn()

        @contextmanager
        def fake_connection():
            yield conn

        with mock.patch.object(
            monitoring_views, 'engine_connection', fake_connection,
        ), mock.patch.object(
            monitoring_views.health_samples, 'coverage', return_value=payload,
        ) as coverage:
            response = HealthSampleView().get(self._request())
        self.assertEqual(response.data, payload)
        coverage.assert_called_once_with(conn)

    def test_post_mirrors_event(self):
        payload = {'ts': '2026-12-01T00:00:00+00:00', 'sample_count': 6}
        request = SimpleNamespace(method='POST')
        with mock.patch.object(
            monitoring_views.health_samples, 'sample_once', return_value=payload,
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = HealthSampleView().post(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.monitoring.health_sample',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['sample_count'], 6)


class _FakeScheduler:
    def __init__(self):
        self.jobs = []

    def add_job(self, func, trigger, **kwargs):
        self.jobs.append((func, trigger, kwargs))


class SchedulerRegistrationTests(SimpleTestCase):
    @override_settings(NETOPS_HEALTH_SAMPLE_SECONDS=45)
    def test_device_health_sampler_is_registered(self):
        scheduler = _FakeScheduler()
        Command()._register_device_health_sampler(scheduler)
        self.assertEqual(len(scheduler.jobs), 1)
        func, trigger, kwargs = scheduler.jobs[0]
        self.assertIs(func, health_samples.sample_once)
        self.assertEqual(trigger, 'interval')
        self.assertEqual(kwargs['seconds'], 45)
        self.assertEqual(kwargs['id'], 'netops_device_health_sampler')
        self.assertEqual(kwargs['max_instances'], 1)
        self.assertTrue(kwargs['coalesce'])