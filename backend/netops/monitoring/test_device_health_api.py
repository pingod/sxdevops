"""设备健康总览、历史与趋势接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import device_health_ops, device_health_views
from netops.monitoring.device_health_views import (
    DeviceHealthDetailView,
    DeviceHealthHistoryView,
    DeviceHealthOverviewView,
    DeviceHealthTrendView,
)

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
LOAD = 'netops.engine.services.device_health_service.load_devices_for_health'
ANNOTATE = 'netops.engine.services.device_health_service.annotate_devices_with_health'
OVERVIEW = 'netops.engine.services.device_health_service.build_health_overview'
HISTORY = 'netops.engine.services.device_health_service.fetch_device_health_history'
TREND = 'netops.engine.services.device_health_service.fetch_device_health_trend'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 前缀应答机架与告警查询。"""

    def __init__(self, rack=None, alerts=None):
        self.rack = rack
        self.alerts = alerts or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT R.*'):
            return _Result([self.rack] if self.rack else [])
        if text.startswith('SELECT ID, SEVERITY'):
            return _Result(self.alerts)
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _scope():
    return SimpleNamespace(
        tenant_id='tenant-1', site_ids=('site-1',), device_group_ids=None,
    )


def _request(params=None):
    request = SimpleNamespace(
        method='GET',
        query_params=params or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )
    return request


def _view(view_class, request):
    view = view_class()
    view.request = request
    return view


def _device(**overrides):
    payload = {
        'id': 'device-1',
        'tenant_id': 'tenant-1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
        'role': 'core',
        'site': 'site-1',
        'status': 'active',
        'availability_status': 'online',
        'collection_status': 'healthy',
        'collection_last_success_at': '2026-12-03T00:00:00+00:00',
        'data_confidence': 90,
        'health_score_available': 1,
        'health_status': 'healthy',
        'health_score': 92,
        'health_summary': '运行正常',
        'open_alert_count': 1,
        'critical_open_alerts': 0,
        'major_open_alerts': 0,
        'warning_open_alerts': 1,
        'fan_status': 1,
        'psu_status': 1,
        'interface_down_count': 0,
        'interface_flap_count': 0,
        'high_util_interface_count': 1,
        'interface_error_count': 0,
        'health_reasons': ['接口高利用率'],
        'health_reasons_json': '["接口高利用率"]',
        'collection_failures': [],
    }
    payload.update(overrides)
    return payload


def _overview_payload(device):
    return {
        'total_devices': 1,
        'average_score': 92.0,
        'healthy': 1,
        'warning': 0,
        'critical': 0,
        'unknown': 0,
        'health_evaluable_count': 1,
        'health_score_available': True,
        'online_devices': 1,
        'offline_devices': 0,
        'unknown_availability_devices': 0,
        'collection_anomaly_devices': 0,
        'last_collection_at': '2026-12-03T00:00:00+00:00',
        'data_confidence_avg': 90.0,
        'availability': {'online': 1},
        'collection': {'healthy': 1},
        'top_risky_devices': [device],
    }


class RouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        cases = {
            'netops-device-health-overview': (
                '/api/netops/device-health/overview/', {},
            ),
            'netops-device-health-history': (
                '/api/netops/device-health/history/', {},
            ),
            'netops-device-health-detail': (
                '/api/netops/device-health/devices/device-1/',
                {'device_id': 'device-1'},
            ),
            'netops-device-health-trend': (
                '/api/netops/device-health/devices/device-1/trend/',
                {'device_id': 'device-1'},
            ),
        }
        for name, (expected, kwargs) in cases.items():
            self.assertEqual(reverse(name, kwargs=kwargs), expected)

    def test_views_require_monitoring_view(self):
        for view_class in (
            DeviceHealthOverviewView, DeviceHealthHistoryView,
            DeviceHealthDetailView, DeviceHealthTrendView,
        ):
            self.assertEqual(
                view_class.required_permissions, ('netops.monitoring.view',),
            )


class RangeHoursTests(SimpleTestCase):
    def test_default_and_valid_range(self):
        self.assertEqual(device_health_ops.range_hours({}), 24)
        self.assertEqual(
            device_health_ops.range_hours({'range_hours': '6'}), 6,
        )
        self.assertEqual(
            device_health_ops.range_hours({'range_hours': '720'}), 720,
        )

    def test_rejects_out_of_range(self):
        for value in ('0', '721', 'abc'):
            with self.assertRaisesMessage(ValueError, 'range_hours'):
                device_health_ops.range_hours({'range_hours': value})


class OverviewTests(SimpleTestCase):
    def test_projects_summary_without_sensitive_fields(self):
        device = _device()
        with mock.patch(SCOPE, return_value=_scope()) as scope, mock.patch(
            LOAD, return_value=[device],
        ) as load, mock.patch(
            ANNOTATE, return_value=[device],
        ), mock.patch(
            OVERVIEW, return_value=_overview_payload(device),
        ):
            payload = device_health_ops.overview(_Conn(), {'username': 'tester'})
        self.assertEqual(load.call_args.kwargs['tenant_id'], 'tenant-1')
        self.assertEqual(load.call_args.kwargs['site_ids'], ('site-1',))
        self.assertTrue(payload['scope_limited'])
        self.assertEqual(payload['summary']['total_devices'], 1)
        self.assertEqual(payload['summary']['average_score'], 92.0)
        self.assertEqual(payload['top_risky_devices'][0]['health_score'], 92)
        self.assertNotIn('items', payload)
        self.assertNotIn('tenant_id', payload['top_risky_devices'][0])
        self.assertNotIn('health_reasons_json', payload['top_risky_devices'][0])
        scope.assert_called_once()

    def test_rack_filter_returns_items(self):
        device = _device()
        conn = _Conn(rack={'id': 'rack-1', 'site_id': 'site-1'})
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            LOAD, return_value=[device],
        ) as load, mock.patch(
            ANNOTATE, return_value=[device],
        ), mock.patch(
            OVERVIEW, return_value=_overview_payload(device),
        ), mock.patch(
            'netops.engine.services.rack_scope_service.enforce_loaded_rack',
        ) as enforce:
            payload = device_health_ops.overview(
                conn, {'username': 'tester'}, {'rack_id': 'rack-1'},
            )
        self.assertEqual(load.call_args.kwargs['rack_id'], 'rack-1')
        self.assertEqual(payload['rack_id'], 'rack-1')
        self.assertEqual(payload['items'][0]['id'], 'device-1')
        enforce.assert_called_once()

    def test_missing_rack_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '机架不存在'):
            device_health_ops.overview(
                _Conn(), {'username': 'tester'}, {'rack_id': 'rack-x'},
            )


class HistoryTests(SimpleTestCase):
    def test_projects_series_with_numbers(self):
        payload = {
            'range_hours': 6,
            'sample_count': 1,
            'new_alerts': 2,
            'recovered_alerts': 1,
            'avg_mttr_minutes': 12.5,
            'series': [{
                'ts': '2026-12-03T00:00:00+00:00',
                'average_score': '91.5',
                'total_devices': '4',
                'healthy': 3,
                'warning': 1,
                'critical': 0,
                'unknown': 0,
                'online_devices': 4,
                'collection_healthy_devices': 3,
                'collection_anomaly_devices': 1,
                'open_alerts': 2,
                'critical_open_alerts': 0,
                'online_rate': '100.0',
                'collection_success_rate': '75.0',
                'tenant_id': 'tenant-1',
            }],
        }
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            HISTORY, return_value=payload,
        ) as fetch:
            result = device_health_ops.history(
                _Conn(), {'username': 'tester'}, {'range_hours': '6'},
            )
        self.assertEqual(fetch.call_args.kwargs['tenant_id'], 'tenant-1')
        self.assertEqual(result['sample_count'], 1)
        self.assertEqual(result['avg_mttr_minutes'], 12.5)
        point = result['series'][0]
        self.assertEqual(point['average_score'], 91.5)
        self.assertEqual(point['total_devices'], 4)
        self.assertEqual(point['collection_success_rate'], 75.0)
        self.assertNotIn('tenant_id', point)

    def test_empty_history_does_not_sample(self):
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            HISTORY, return_value={
                'range_hours': 24, 'sample_count': 0, 'series': [],
            },
        ) as fetch, mock.patch(
            'netops.engine.services.device_health_service.record_device_health_snapshot',
        ) as record:
            result = device_health_ops.history(_Conn(), {'username': 'tester'})
        self.assertEqual(result['sample_count'], 0)
        self.assertEqual(result['series'], [])
        record.assert_not_called()
        fetch.assert_called_once()


class DetailTests(SimpleTestCase):
    def test_detail_projects_device_and_alerts(self):
        device = _device()
        conn = _Conn(alerts=[{
            'id': 'alert-1',
            'severity': 'warning',
            'title': '接口异常',
            'message': 'Gi0/1 连接中断',
            'interface_name': 'Gi0/1',
            'created_at': '2026-12-03T00:00:00+00:00',
        }])
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            LOAD, return_value=[device],
        ) as load, mock.patch(ANNOTATE, return_value=[device]):
            payload = device_health_ops.detail(
                conn, {'username': 'tester'}, 'device-1',
            )
        self.assertEqual(load.call_args.kwargs['device_id'], 'device-1')
        self.assertEqual(payload['device']['health_score'], 92)
        self.assertEqual(payload['recent_open_alerts'][0]['title'], '接口异常')
        self.assertNotIn('tenant_id', payload['device'])

    def test_missing_or_out_of_scope_device(self):
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            LOAD, return_value=[],
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                device_health_ops.detail(
                    _Conn(), {'username': 'tester'}, 'device-x',
                )


class TrendTests(SimpleTestCase):
    def test_trend_projects_series(self):
        payload = {
            'device': {
                'id': 'device-1',
                'hostname': 'edge-sw',
                'ip_address': '192.0.2.10',
                'platform': 'ios',
                'role': 'core',
                'site': 'site-1',
                'serial_number': 'SN-1',
            },
            'range_hours': 24,
            'sample_count': 1,
            'series': [{
                'ts': '2026-12-03T00:00:00+00:00',
                'status': 'active',
                'availability_status': 'online',
                'collection_status': 'healthy',
                'data_confidence': '90',
                'health_score_available': 1,
                'health_status': 'healthy',
                'health_score': '92',
                'open_alert_count': '1',
                'critical_open_alerts': 0,
                'major_open_alerts': 0,
                'warning_open_alerts': 1,
                'interface_down_count': 0,
                'interface_flap_count': 0,
                'high_util_interface_count': 1,
                'interface_error_count': 0,
                'health_summary': '运行正常',
                'health_reasons': ['接口高利用率'],
                'health_reasons_json': '["接口高利用率"]',
            }],
        }
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            TREND, return_value=payload,
        ) as fetch:
            result = device_health_ops.trend(
                _Conn(), {'username': 'tester'}, 'device-1',
                {'range_hours': '24'},
            )
        self.assertEqual(fetch.call_args.args[1], 'device-1')
        self.assertEqual(result['device']['id'], 'device-1')
        self.assertNotIn('serial_number', result['device'])
        point = result['series'][0]
        self.assertEqual(point['health_score'], 92)
        self.assertEqual(point['health_reasons'], ['接口高利用率'])
        self.assertNotIn('health_reasons_json', point)

    def test_trend_missing_device(self):
        with mock.patch(SCOPE, return_value=_scope()), mock.patch(
            TREND, return_value={'device': None, 'sample_count': 0, 'series': []},
        ):
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                device_health_ops.trend(
                    _Conn(), {'username': 'tester'}, 'device-x',
                )


class ViewTests(SimpleTestCase):
    def test_overview_view_returns_payload(self):
        request = _request()
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch.object(
            device_health_ops, 'overview', return_value={'summary': {}},
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            response = _view(DeviceHealthOverviewView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'summary': {}})

    def test_history_view_translates_range_error(self):
        request = _request({'range_hours': '0'})
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            with self.assertRaisesMessage(ValidationError, 'range_hours'):
                _view(DeviceHealthHistoryView, request).get(request)

    def test_detail_view_translates_missing_device(self):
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
                _view(DeviceHealthDetailView, request).get(
                    request, device_id='device-x',
                )
