"""监控网络设备清单与选择器搜索单元测试（不访问真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import network_device_views, network_devices_ops
from netops.monitoring.network_device_views import (
    NetworkDevicesView,
    NetworkDeviceSearchView,
    SearchDevicesView,
)

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, status_row=None, site_rows=None, device_rows=None):
        self.status_row = status_row
        self.site_rows = list(site_rows or [])
        self.device_rows = list(device_rows or [])
        self.calls = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split())
        self.calls.append((normalized, tuple(params)))
        if 'SUM(CASE' in normalized:
            return _Result([self.status_row] if self.status_row else [])
        if 'GROUP BY' in normalized:
            return _Result(self.site_rows)
        return _Result(self.device_rows)


@contextmanager
def _connection(conn):
    yield conn


def _scope(site_ids=None, device_group_ids=None, tenant_id='tenant-1'):
    return SimpleNamespace(
        tenant_id=tenant_id,
        site_ids=site_ids,
        device_group_ids=device_group_ids,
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
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
        'status': 'online',
        'compliance': 'compliant',
        'role': 'core',
        'device_category': 'switch',
        'model': 'C9300',
        'version': '17.9',
        'sys_name': 'edge-sw.example',
        'site_id': 'site-1',
        'site': 'Site-A',
        'tenant_id': 'tenant-secret',
        'password': 'secret',
        'snmp_community': 'public-secret',
        'credential_id': 'cred-secret',
    }
    payload.update(overrides)
    return payload


def _run(conn=None, params=None, scope=None):
    conn = conn or _Conn(
        status_row={'online_count': 3, 'offline_count': 2},
        site_rows=[{'id': 'site-1', 'name': 'Site-A', 'device_count': 3}],
        device_rows=[_device()],
    )
    with mock.patch(SCOPE, return_value=scope or _scope()):
        return network_devices_ops.network_devices(
            conn, {'username': 'tester'}, {} if params is None else params,
        )


def _run_search(conn=None, params=None, scope=None):
    conn = conn or _Conn(device_rows=[_device()])
    with mock.patch(SCOPE, return_value=scope or _scope()):
        return network_devices_ops.network_device_search(
            conn, {'username': 'tester'},
            {'q': 'edge'} if params is None else params,
        )


def _run_online(conn=None, params=None, scope=None):
    conn = conn or _Conn(device_rows=[_device()])
    with mock.patch(SCOPE, return_value=scope or _scope()):
        return network_devices_ops.search_devices(
            conn, {'username': 'tester'},
            {'q': 'edge'} if params is None else params,
        )


class RouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-monitoring-network-devices'),
            '/api/netops/monitoring/network-devices/',
        )
        self.assertEqual(
            reverse('netops-monitoring-network-device-search'),
            '/api/netops/monitoring/network-device-search/',
        )
        self.assertEqual(
            reverse('netops-monitoring-search-devices'),
            '/api/netops/monitoring/search-devices/',
        )

    def test_views_require_monitoring_view(self):
        for view_class in (NetworkDevicesView, NetworkDeviceSearchView, SearchDevicesView):
            self.assertEqual(
                view_class.required_permissions, ('netops.monitoring.view',),
            )

    def test_router_prefix_set_unchanged(self):
        from netops.monitoring.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertNotIn('network-devices', prefixes)
        self.assertNotIn('network-device-search', prefixes)
        self.assertNotIn('search-devices', prefixes)
        self.assertIn('monitoring', prefixes)


class ValidationTests(SimpleTestCase):
    def test_page_bounds(self):
        for params in ({'page': '0'}, {'page': '100001'}, {'page': 'x'}):
            with self.assertRaisesMessage(ValueError, 'page'):
                _run(params=params)

    def test_page_size_bounds(self):
        for params in ({'page_size': '9'}, {'page_size': '101'}, {'page_size': 'x'}):
            with self.assertRaisesMessage(ValueError, 'page_size'):
                _run(params=params)

    def test_status_enum(self):
        with self.assertRaisesMessage(ValueError, 'status'):
            _run(params={'status': 'up'})

    def test_query_length(self):
        with self.assertRaisesMessage(ValueError, 'q'):
            _run(params={'q': 'x' * 121})

    def test_site_length(self):
        with self.assertRaisesMessage(ValueError, 'site_id'):
            _run(params={'site_id': 'x' * 121})

    def test_search_limit_bounds(self):
        for params in (
            {'q': 'edge', 'limit': '9'},
            {'q': 'edge', 'limit': '201'},
            {'q': 'edge', 'limit': 'x'},
        ):
            with self.assertRaisesMessage(ValueError, 'limit'):
                _run_search(params=params)

    def test_search_requires_query(self):
        for params in ({}, {'q': '   '}):
            with self.assertRaisesMessage(ValueError, 'q'):
                _run_search(params=params)

    def test_online_search_limit_bounds(self):
        for params in ({'q': 'edge', 'limit': '0'}, {'q': 'edge', 'limit': '51'}):
            with self.assertRaisesMessage(ValueError, 'limit'):
                _run_online(params=params)


class DefaultsAndCountsTests(SimpleTestCase):
    def test_defaults_and_echo(self):
        payload = _run()
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], 30)
        self.assertEqual(payload['status'], 'all')
        self.assertEqual(payload['site_id'], 'all')
        self.assertEqual(payload['query'], '')

    def test_counts_total_and_pages(self):
        payload = _run(params={'page_size': '10'})
        self.assertEqual(payload['status_counts'], {'online': 3, 'offline': 2})
        self.assertEqual(payload['total'], 5)
        self.assertEqual(payload['pages'], 1)

    def test_status_filter_uses_matching_count(self):
        self.assertEqual(_run(params={'status': 'online'})['total'], 3)
        self.assertEqual(_run(params={'status': 'offline'})['total'], 2)

    def test_zero_total_has_zero_pages(self):
        payload = _run(conn=_Conn(status_row={'online_count': 0, 'offline_count': 0}))
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['pages'], 0)
        self.assertEqual(payload['items'], [])

    def test_page_beyond_total_returns_empty_items(self):
        conn = _Conn(
            status_row={'online_count': 1, 'offline_count': 0},
            device_rows=[],
        )
        payload = _run(conn=conn, params={'page': '5'})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 1)

    def test_offset_follows_page(self):
        conn = _Conn(
            status_row={'online_count': 1, 'offline_count': 0},
            device_rows=[_device()],
        )
        _run(conn=conn, params={'page': '3', 'page_size': '20'})
        item_call = conn.calls[-1]
        self.assertIn('LIMIT ? OFFSET ?', item_call[0])
        self.assertEqual(item_call[1][-2:], (20, 40))

    def test_site_options_projection_skips_empty_ids(self):
        payload = _run(conn=_Conn(
            status_row={'online_count': 2, 'offline_count': 0},
            site_rows=[
                {'id': 'site-1', 'name': 'Site-A', 'device_count': 2},
                {'id': '', 'name': '', 'device_count': 4},
            ],
            device_rows=[_device()],
        ))
        self.assertEqual(
            payload['site_options'],
            [{'id': 'site-1', 'name': 'Site-A', 'device_count': 2}],
        )

    def test_item_projection_drops_internal_fields(self):
        item = _run()['items'][0]
        self.assertEqual(item['id'], 'device-1')
        self.assertEqual(item['site_id'], 'site-1')
        for key in ('tenant_id', 'password', 'snmp_community', 'credential_id'):
            self.assertNotIn(key, item)


class SqlTests(SimpleTestCase):
    def _item_sql(self, conn):
        return conn.calls[-1][0]

    def test_network_predicate_excludes_servers(self):
        conn = _Conn(
            status_row={'online_count': 0, 'offline_count': 0},
            device_rows=[],
        )
        _run(conn=conn)
        for sql, _params in conn.calls:
            self.assertIn('NOT LIKE', sql)
            for marker in ('linux', 'ubuntu', 'centos', 'debian', 'redhat', 'rocky', 'alma'):
                self.assertIn(marker, sql)
            self.assertIn("LOWER(COALESCE(d.device_category, '')) NOT LIKE '%server%'", sql)
            self.assertIn("LOWER(COALESCE(d.role, '')) NOT LIKE '%server%'", sql)
            self.assertIn("LOWER(COALESCE(pa.asset_type, '')) NOT LIKE '%server%'", sql)

    def test_query_and_site_filters_are_parameterized(self):
        conn = _Conn(
            status_row={'online_count': 0, 'offline_count': 0},
            device_rows=[],
        )
        _run(conn=conn, params={'q': 'edge', 'site_id': 'site-1'})
        item_sql, item_params = conn.calls[-1]
        self.assertIn("LOWER(COALESCE(d.hostname, '')) LIKE LOWER(?)", item_sql)
        self.assertIn("COALESCE(NULLIF(d.site_id, ''), NULLIF(d.site, ''), '') = ?", item_sql)
        self.assertIn('%edge%', item_params)
        self.assertIn('site-1', item_params)

    def test_scope_predicate_and_tenant_applied(self):
        conn = _Conn(
            status_row={'online_count': 1, 'offline_count': 0},
            device_rows=[_device()],
        )
        payload = _run(conn=conn, scope=_scope(site_ids=('site-1',)))
        item_sql, item_params = conn.calls[-1]
        self.assertIn('d.site_id, ', item_sql)
        self.assertIn('s.tenant_id = ?', item_sql)
        self.assertIn('site-1', item_params)
        self.assertIn('tenant-1', item_params)
        self.assertTrue(payload['scope_limited'])

    def test_empty_scope_fails_closed(self):
        conn = _Conn(
            status_row={'online_count': 0, 'offline_count': 0},
            device_rows=[],
        )
        _run(conn=conn, scope=_scope(site_ids=(), device_group_ids=()))
        self.assertIn('1 = 0', self._item_sql(conn))

    def test_offline_filter_sql(self):
        conn = _Conn(
            status_row={'online_count': 1, 'offline_count': 2},
            device_rows=[],
        )
        _run(conn=conn, params={'status': 'offline'})
        self.assertIn("<> 'online'", self._item_sql(conn))

    def test_ordering_is_hostname_then_id(self):
        conn = _Conn(
            status_row={'online_count': 1, 'offline_count': 0},
            device_rows=[_device()],
        )
        _run(conn=conn)
        self.assertIn(
            "ORDER BY LOWER(COALESCE(d.hostname, '')) ASC, d.id ASC",
            self._item_sql(conn),
        )


class SearchTests(SimpleTestCase):
    def test_default_limit_and_row_limit(self):
        conn = _Conn(device_rows=[_device()])
        payload = _run_search(conn=conn, params={'q': 'edge'})
        self.assertEqual(payload['limit'], 100)
        self.assertFalse(payload['has_more'])
        self.assertEqual(conn.calls[-1][1][-1], 101)

    def test_has_more_when_one_extra_row(self):
        rows = [_device(id=f'd{index}') for index in range(11)]
        payload = _run_search(conn=_Conn(device_rows=rows), params={'q': 'edge', 'limit': '10'})
        self.assertTrue(payload['has_more'])
        self.assertEqual(len(payload['items']), 10)

    def test_online_first_ordering(self):
        conn = _Conn(device_rows=[_device()])
        _run_search(conn=conn)
        self.assertIn(
            "CASE WHEN LOWER(COALESCE(d.status, '')) = 'online' THEN 0 ELSE 1 END",
            conn.calls[-1][0],
        )

    def test_selector_projection(self):
        item = _run_search()['items'][0]
        self.assertEqual(
            set(item),
            {'id', 'hostname', 'ip_address', 'platform', 'status', 'model', 'version'},
        )


class SearchDevicesTests(SimpleTestCase):
    def test_empty_query_returns_empty_without_sql(self):
        conn = _Conn(device_rows=[_device()])
        payload = _run_online(conn=conn, params={})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['query'], '')
        self.assertEqual(conn.calls, [])

    def test_online_only_and_limit(self):
        conn = _Conn(device_rows=[_device()])
        payload = _run_online(conn=conn, params={'q': 'edge'})
        self.assertEqual(payload['limit'], 20)
        sql, params = conn.calls[-1]
        self.assertIn("LOWER(COALESCE(d.status, '')) = 'online'", sql)
        self.assertIn('%edge%', params)
        self.assertEqual(params[-1], 20)

    def test_online_projection(self):
        item = _run_online()['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'hostname', 'ip_address', 'platform', 'role', 'site',
                'status', 'device_category',
            },
        )


class ViewTests(SimpleTestCase):
    def _call(self, view_class, request, target, payload):
        with mock.patch.object(
            network_device_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch.object(
            network_devices_ops, target, return_value=payload,
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            return _view(view_class, request).get(request)

    def test_views_return_payload(self):
        payload = {'items': [], 'total': 0}
        cases = (
            (NetworkDevicesView, 'network_devices'),
            (NetworkDeviceSearchView, 'network_device_search'),
            (SearchDevicesView, 'search_devices'),
        )
        for view_class, target in cases:
            response = self._call(view_class, _request(), target, payload)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, payload)

    def test_view_translates_invalid_params(self):
        request = _request({'q': 'edge', 'limit': '5'})
        with mock.patch.object(
            network_device_views, 'engine_connection',
            lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ):
            with self.assertRaisesMessage(ValidationError, 'limit'):
                _view(NetworkDeviceSearchView, request).get(request)
