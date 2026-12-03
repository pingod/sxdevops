"""监控指标下钻设备集接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import device_health_views, health_devices_ops
from netops.monitoring.device_health_views import HealthDevicesView

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
LOAD = 'netops.engine.services.device_health_service.load_devices_for_health'
ANNOTATE = 'netops.engine.services.device_health_service.annotate_devices_with_health'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()).upper(), tuple(params)))
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _scope(site_ids=None, device_group_ids=None):
    return SimpleNamespace(
        tenant_id='tenant-1', site_ids=site_ids, device_group_ids=device_group_ids,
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
        'tenant_id': 'tenant-1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
        'role': 'core',
        'site': 'Site-A',
        'status': 'active',
        'availability_status': 'online',
        'collection_status': 'healthy',
        'collection_last_success_at': '2026-12-03T00:00:00+00:00',
        'data_confidence': 90,
        'health_score_available': True,
        'health_status': 'healthy',
        'health_score': 92,
        'health_summary': 'No active health issues detected',
        'health_reasons': [],
        'collection_failures': [],
        'health_findings': [{'severity': 'info', 'message': 'x'}],
        'health_reasons_json': '[]',
        'open_alert_count': 0,
        'critical_open_alerts': 0,
        'major_open_alerts': 0,
        'warning_open_alerts': 0,
    }
    payload.update(overrides)
    return payload


def _evaluated(devices):
    return mock.patch(ANNOTATE, side_effect=lambda conn, items: list(items))


def _run(devices, params=None, scope=None):
    with mock.patch(SCOPE, return_value=scope or _scope()), mock.patch(
        LOAD, return_value=list(devices),
    ), _evaluated(devices):
        return health_devices_ops.health_devices(
            _Conn(), {'username': 'tester'}, params or {},
        )


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-health-devices'),
            '/api/netops/monitoring/health-devices/',
        )

    def test_view_requires_monitoring_view(self):
        self.assertEqual(
            HealthDevicesView.required_permissions, ('netops.monitoring.view',),
        )

    def test_router_prefix_set_unchanged(self):
        from netops.monitoring.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertNotIn('health-devices', prefixes)
        self.assertIn('monitoring', prefixes)


class PaginationTests(SimpleTestCase):
    def test_defaults(self):
        payload = _run([_device()])
        self.assertEqual(payload['limit'], 100)
        self.assertEqual(payload['offset'], 0)

    def test_bounds(self):
        self.assertEqual(_run([_device()], {'limit': '1'})['limit'], 1)
        self.assertEqual(_run([_device()], {'limit': '500'})['limit'], 500)
        self.assertEqual(_run([_device()], {'offset': '5'})['offset'], 5)
        for params in ({'limit': '0'}, {'limit': '501'}, {'limit': 'x'}):
            with self.assertRaisesMessage(ValueError, 'limit'):
                _run([_device()], params)
        for params in ({'offset': '-1'}, {'offset': 'abc'}):
            with self.assertRaisesMessage(ValueError, 'offset'):
                _run([_device()], params)


class FilterTests(SimpleTestCase):
    def test_filters_are_lowercased_and_echoed(self):
        payload = _run(
            [_device()],
            {'health_status': 'HEALTHY', 'site': 'site-a', 'role': 'CORE'},
        )
        self.assertEqual(payload['filters']['health_status'], 'healthy')
        self.assertEqual(payload['filters']['site'], 'site-a')
        self.assertEqual(payload['filters']['role'], 'core')
        self.assertEqual(payload['filters']['severity'], 'all')
        self.assertEqual(payload['total'], 1)

    def test_invalid_severity(self):
        with self.assertRaisesMessage(ValueError, 'severity'):
            _run([_device()], {'severity': 'info'})

    def test_health_availability_collection_filters(self):
        devices = [
            _device(id='d1', health_status='critical'),
            _device(id='d2', health_status='healthy'),
            _device(id='d3', health_status='healthy', availability_status='offline'),
            _device(id='d4', health_status='healthy', collection_status='failed'),
        ]
        self.assertEqual(
            [item['id'] for item in _run(devices, {'health_status': 'critical'})['items']],
            ['d1'],
        )
        self.assertEqual(
            [
                item['id']
                for item in _run(devices, {'availability_status': 'offline'})['items']
            ],
            ['d3'],
        )
        self.assertEqual(
            [
                item['id']
                for item in _run(devices, {'collection_status': 'failed'})['items']
            ],
            ['d4'],
        )

    def test_site_and_role_filters_ignore_case(self):
        devices = [
            _device(id='d1', site='Site-A', role='core'),
            _device(id='d2', site='Site-B', role='access'),
        ]
        self.assertEqual(
            [item['id'] for item in _run(devices, {'site': 'SITE-B'})['items']],
            ['d2'],
        )
        self.assertEqual(
            [item['id'] for item in _run(devices, {'role': 'Core'})['items']],
            ['d1'],
        )

    def test_severity_filter_uses_open_alert_counts(self):
        devices = [
            _device(id='d1', critical_open_alerts=2, open_alert_count=2),
            _device(id='d2', major_open_alerts=1, open_alert_count=1),
            _device(id='d3', warning_open_alerts=3, open_alert_count=3),
            _device(id='d4'),
        ]
        self.assertEqual(
            [item['id'] for item in _run(devices, {'severity': 'critical'})['items']],
            ['d1'],
        )
        self.assertEqual(
            [item['id'] for item in _run(devices, {'severity': 'major'})['items']],
            ['d2'],
        )
        self.assertEqual(
            [item['id'] for item in _run(devices, {'severity': 'warning'})['items']],
            ['d3'],
        )

    def test_problem_type_searches_reasons_failures_and_summary(self):
        devices = [
            _device(id='d1', health_reasons=['CPU usage is 95%']),
            _device(
                id='d2',
                collection_failures=[
                    {'collector': 'snmp', 'status': 'failed', 'message': 'timeout'},
                ],
            ),
            _device(id='d3', health_summary='Fan status indicates a hardware failure'),
            _device(id='d4'),
        ]
        result = _run(devices, {'problem_type': 'FAILURE'})
        self.assertEqual([item['id'] for item in result['items']], ['d3'])
        result = _run(devices, {'problem_type': 'timeout'})
        self.assertEqual([item['id'] for item in result['items']], ['d2'])
        result = _run(devices, {'problem_type': 'cpu'})
        self.assertEqual([item['id'] for item in result['items']], ['d1'])


class SortAndPageTests(SimpleTestCase):
    def test_sort_by_health_rank_then_hostname(self):
        devices = [
            _device(id='d1', hostname='b-host', health_status='healthy'),
            _device(id='d2', hostname='a-host', health_status='unknown'),
            _device(id='d3', hostname='c-host', health_status='warning'),
            _device(id='d4', hostname='a-host', health_status='critical'),
            _device(id='d5', hostname='a-host', health_status='healthy'),
        ]
        payload = _run(devices)
        self.assertEqual(
            [item['id'] for item in payload['items']], ['d4', 'd3', 'd2', 'd5', 'd1'],
        )

    def test_total_counts_filtered_set_while_items_are_paged(self):
        devices = [
            _device(id=f'd{index}', hostname=f'host-{index}')
            for index in range(5)
        ]
        payload = _run(devices, {'limit': '2', 'offset': '1'})
        self.assertEqual(payload['total'], 5)
        self.assertEqual(len(payload['items']), 2)
        self.assertEqual(payload['offset'], 1)
        self.assertEqual(payload['items'][0]['id'], 'd1')

    def test_offset_beyond_total_returns_empty(self):
        payload = _run([_device()], {'offset': '10'})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 1)


class ProjectionTests(SimpleTestCase):
    def test_projection_drops_internal_fields(self):
        device = _device(
            health_reasons=['CPU usage is 95%', ''],
            collection_failures=[{'collector': 'snmp', 'message': 'timeout'}],
        )
        payload = _run([device])
        item = payload['items'][0]
        self.assertEqual(item['id'], 'device-1')
        self.assertEqual(item['health_reasons'], ['CPU usage is 95%'])
        for key in (
            'tenant_id', 'health_findings', 'health_reasons_json',
            'collection_failures', 'fan_status', 'psu_status',
        ):
            self.assertNotIn(key, item)
        self.assertEqual(payload['items'][0]['health_score'], 92)

    def test_unknown_statuses_default_and_score_none(self):
        device = _device(
            health_status=None, availability_status=None, collection_status=None,
            health_score=None, health_score_available=None,
        )
        item = _run([device])['items'][0]
        self.assertEqual(item['health_status'], 'unknown')
        self.assertEqual(item['availability_status'], 'unknown')
        self.assertEqual(item['collection_status'], 'unknown')
        self.assertIsNone(item['health_score'])
        self.assertIsNone(item['health_score_available'])

    def test_scope_limited_flag(self):
        payload = _run([_device()], scope=_scope(site_ids=('site-1',)))
        self.assertTrue(payload['scope_limited'])
        payload = _run([_device()])
        self.assertFalse(payload['scope_limited'])


class ViewTests(SimpleTestCase):
    def test_view_returns_payload(self):
        payload = {'items': [], 'total': 0, 'limit': 100, 'offset': 0}
        request = _request()
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch.object(
            health_devices_ops, 'health_devices', return_value=payload,
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            response = _view(HealthDevicesView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)

    def test_view_translates_invalid_params(self):
        request = _request({'limit': '0'})
        with mock.patch.object(
            device_health_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            with self.assertRaisesMessage(ValidationError, 'limit'):
                _view(HealthDevicesView, request).get(request)
