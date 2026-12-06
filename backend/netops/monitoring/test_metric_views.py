"""原生指标查询接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import metric_views
from netops.monitoring.metric_views import MetricViewSet


class _FakeProvider:
    name = 'native'

    def __init__(self):
        self.calls = []

    def latest(self, *, asset_id, metric_key):
        self.calls.append(('latest', asset_id, metric_key))
        return {'provider': self.name, 'metric_key': metric_key, 'data': [{'value': 1.0}]}

    def batch_instant(self, items):
        self.calls.append(('batch', tuple(items)))
        return [
            {'provider': self.name, 'metric_key': key, 'data': []}
            for _query, _asset, key in items
        ]

    def availability(self, *, asset_id, metric_key, window_seconds=300):
        self.calls.append(('availability', asset_id, metric_key, window_seconds))
        return {'available': True, 'sample_count': 3, 'provider': self.name}

    def range(self, **kwargs):
        self.calls.append(('range', kwargs))
        return {'provider': self.name, 'data': []}


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class MetricRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-metric-list'), '/api/netops/metrics/')
        self.assertEqual(
            reverse('netops-metric-availability'), '/api/netops/metrics/availability/',
        )
        self.assertEqual(reverse('netops-metric-latest'), '/api/netops/metrics/latest/')
        self.assertEqual(reverse('netops-metric-range'), '/api/netops/metrics/range/')
        self.assertEqual(
            reverse('netops-metric-shadow-compare'),
            '/api/netops/metrics/shadow-compare/',
        )


class MetricQueryTests(SimpleTestCase):
    def test_list_without_metric_returns_catalog(self):
        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            response = MetricViewSet().list(_request())
        self.assertEqual(response.data['provider'], 'native')
        self.assertIn('cpu_usage_percent', response.data['metrics'])

    def test_list_rejects_unknown_metric(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            with self.assertRaises(ValidationError):
                MetricViewSet().list(_request({'metric_key': 'bogus_metric', 'asset_id': 'd1'}))

    def test_list_requires_asset_id(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            with self.assertRaises(ValidationError):
                MetricViewSet().list(_request({'metric_key': 'cpu_usage_percent'}))

    def test_list_returns_latest_value(self):
        provider = _FakeProvider()
        with mock.patch.object(metric_views, '_provider', return_value=provider):
            response = MetricViewSet().list(
                _request({'metric_key': 'cpu_usage_percent', 'asset_id': 'd1'}),
            )
        self.assertEqual(response.data['data'][0]['value'], 1.0)
        self.assertEqual(provider.calls[0], ('latest', 'd1', 'cpu_usage_percent'))

    def test_availability_clamps_window(self):
        provider = _FakeProvider()
        with mock.patch.object(metric_views, '_provider', return_value=provider):
            MetricViewSet().availability(_request({
                'metric_key': 'cpu_usage_percent', 'asset_id': 'd1', 'window_seconds': '999999',
            }))
        self.assertEqual(provider.calls[0][3], 86400)

    def test_latest_splits_metric_keys(self):
        provider = _FakeProvider()
        with mock.patch.object(metric_views, '_provider', return_value=provider):
            response = MetricViewSet().latest(_request({
                'asset_id': 'd1',
                'metric_keys': 'cpu_usage_percent, memory_usage_percent',
            }))
        self.assertEqual(len(response.data['items']), 2)
        self.assertEqual(provider.calls[0][1][0], ('cpu_usage_percent', 'd1', 'cpu_usage_percent'))

    def test_latest_rejects_unknown_metric(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            with self.assertRaises(ValidationError):
                MetricViewSet().latest(_request({
                    'asset_id': 'd1', 'metric_keys': 'cpu_usage_percent,bogus',
                }))

    def test_range_rejects_reversed_window(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            with self.assertRaises(ValidationError):
                MetricViewSet().range(_request({
                    'asset_id': 'd1',
                    'metric_key': 'cpu_usage_percent',
                    'start': '2026-12-02T10:00:00Z',
                    'end': '2026-12-02T09:00:00Z',
                }))

    def test_range_rejects_span_over_seven_days(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(metric_views, '_provider', return_value=_FakeProvider()):
            with self.assertRaises(ValidationError):
                MetricViewSet().range(_request({
                    'asset_id': 'd1',
                    'metric_key': 'cpu_usage_percent',
                    'start': '2026-11-01T00:00:00Z',
                    'end': '2026-12-02T00:00:00Z',
                }))

    def test_range_passes_step_and_window(self):
        provider = _FakeProvider()
        with mock.patch.object(metric_views, '_provider', return_value=provider):
            response = MetricViewSet().range(_request({
                'asset_id': 'd1',
                'metric_key': 'interface_rx_bps',
                'start': '2026-12-01T00:00:00Z',
                'end': '2026-12-01T06:00:00Z',
                'step_seconds': '300',
            }))
        self.assertEqual(response.data['provider'], 'native')
        call = provider.calls[0][1]
        self.assertEqual(call['step_seconds'], 300)
        self.assertEqual(call['metric_key'], 'interface_rx_bps')

    def test_range_defaults_to_last_hours(self):
        provider = _FakeProvider()
        with mock.patch.object(metric_views, '_provider', return_value=provider):
            MetricViewSet().range(_request({
                'asset_id': 'd1', 'metric_key': 'cpu_usage_percent', 'hours': '3',
            }))
        call = provider.calls[0][1]
        self.assertLess(call['start'], call['end'])

    def test_provider_failure_maps_to_503(self):
        with mock.patch.object(
            metric_views, '_provider', side_effect=metric_views.MetricProviderUnavailable(),
        ):
            with self.assertRaises(metric_views.MetricProviderUnavailable) as ctx:
                MetricViewSet().list(_request())
        self.assertEqual(ctx.exception.status_code, 503)


class _FakeShadow:
    tolerance = 0.05

    def __init__(self, results):
        self.results = results
        self.calls = []

    def instant(self, *, query, asset_id, metric_key):
        self.calls.append(metric_key)
        return self.results[metric_key]


def _comparison(metric_key, *, native, vm, status):
    return {
        'asset_id': 'd1',
        'metric_key': metric_key,
        'native_value': native,
        'vm_value': vm,
        'delta': None if native is None or vm is None else abs(native - vm),
        'tolerance': 0.05,
        'status': status,
        'sampled_at': '2026-12-06T00:00:00Z',
    }


class MetricShadowCompareTests(SimpleTestCase):
    def _call(self, params, shadow):
        with mock.patch.object(metric_views, '_shadow_provider', return_value=shadow):
            return MetricViewSet().shadow_compare(_request(params))

    def test_returns_side_by_side_counts_and_coverage(self):
        shadow = _FakeShadow({
            'cpu_usage_percent': {'shadow': _comparison(
                'cpu_usage_percent', native=10.0, vm=10.2, status='MATCH',
            )},
            'memory_usage_percent': {'shadow': _comparison(
                'memory_usage_percent', native=40.0, vm=55.0, status='MISMATCH',
            )},
        })
        response = self._call(
            {'asset_id': 'd1', 'metric_keys': 'cpu_usage_percent,memory_usage_percent'},
            shadow,
        )
        self.assertEqual(response.data['compared_count'], 2)
        self.assertEqual(response.data['match_count'], 1)
        self.assertEqual(response.data['mismatch_count'], 1)
        self.assertEqual(response.data['coverage'], 1.0)
        self.assertTrue(response.data['redacted'])
        self.assertEqual(response.data['unavailable'], [])

    def test_unavailable_vm_samples_are_reported_not_counted(self):
        shadow = _FakeShadow({
            'cpu_usage_percent': {'shadow': _comparison(
                'cpu_usage_percent', native=10.0, vm=10.0, status='MATCH',
            )},
            'interface_rx_bps': {'shadow': _comparison(
                'interface_rx_bps', native=100.0, vm=None, status='MISMATCH',
            )},
        })
        response = self._call(
            {'asset_id': 'd1', 'metric_keys': 'cpu_usage_percent,interface_rx_bps'},
            shadow,
        )
        self.assertEqual(response.data['compared_count'], 1)
        self.assertEqual(response.data['coverage'], 0.5)
        self.assertEqual(
            response.data['unavailable'],
            [{'metric_key': 'interface_rx_bps', 'reason': 'VictoriaMetrics 暂无可比数据'}],
        )

    def test_all_unavailable_returns_503(self):
        shadow = _FakeShadow({
            'cpu_usage_percent': {'shadow': _comparison(
                'cpu_usage_percent', native=None, vm=None, status='MISMATCH',
            )},
        })
        with self.assertRaises(metric_views.MetricProviderUnavailable) as ctx:
            self._call({'asset_id': 'd1', 'metric_keys': 'cpu_usage_percent'}, shadow)
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn('VictoriaMetrics', str(ctx.exception.detail))

    def test_provider_construction_failure_returns_503(self):
        with mock.patch.object(
            metric_views, '_shadow_provider',
            side_effect=metric_views.MetricProviderUnavailable(),
        ):
            with self.assertRaises(metric_views.MetricProviderUnavailable) as ctx:
                MetricViewSet().shadow_compare(_request({'asset_id': 'd1'}))
        self.assertEqual(ctx.exception.status_code, 503)

    def test_requires_asset_and_known_metrics(self):
        from rest_framework.exceptions import ValidationError

        shadow = _FakeShadow({})
        with self.assertRaisesMessage(ValidationError, 'asset_id 不能为空'):
            self._call({}, shadow)
        with self.assertRaises(ValidationError):
            self._call({'asset_id': 'd1', 'metric_keys': 'bogus_metric'}, shadow)
