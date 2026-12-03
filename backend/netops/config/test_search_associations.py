"""配置搜索关联信息的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import search_service, wave2_views
from netops.config.wave2_views import ConfigSearchViewSet

IPAM_ROW = {
    'id': 'ip-1',
    'address': '192.0.2.10',
    'hostname': 'edge-sw',
    'device_id': 'device-1',
    'interface_name': 'GigabitEthernet0/1',
    'status': 'active',
    'description': 'uplink',
    'prefix': '192.0.2.0/24',
    'prefix_name': '办公网',
    'site_id': 'site-1',
    'tenant_id': 'tenant-x',
    'mac_address': '00:11:22:33:44:55',
}

LINK_ROW = {
    'id': 'link-1',
    'source_device_id': 'device-1',
    'source_hostname': 'edge-sw',
    'source_port': 'Gi0/1',
    'target_device_id': 'device-2',
    'target_hostname': 'core-sw',
    'target_port': 'Gi0/2',
    'confidence': 0.75,
    'status': 'up',
    'last_seen': '2026-12-03T00:00:00+00:00',
    'link_kind': 'physical',
    'metadata_json': '{"neighbor": "x"}',
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, ipam=None, topology=None):
        self.ipam = ipam if ipam is not None else []
        self.topology = topology if topology is not None else []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'FROM IP_ADDRESSES' in text:
            return _Result(self.ipam)
        if 'FROM TOPOLOGY_LINKS' in text:
            return _Result(self.topology)
        return _Result()


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params if params is not None else {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = ConfigSearchViewSet()
    view.request = request
    return view


class AssociationsServiceTests(SimpleTestCase):
    def test_empty_params_return_empty_lists_without_query(self):
        conn = _Conn()
        result = search_service.associations(conn, {})
        self.assertEqual(result, {'ipam': [], 'topology': []})
        self.assertEqual(conn.calls, [])

    def test_address_query_projects_ipam(self):
        conn = _Conn(ipam=[IPAM_ROW])
        result = search_service.associations(conn, {'address': '192.0.2.10'})
        self.assertEqual(result['topology'], [])
        item = result['ipam'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'address', 'hostname', 'device_id', 'interface_name',
                'status', 'description', 'prefix', 'prefix_name', 'site_id',
            },
        )
        self.assertEqual(item['prefix'], '192.0.2.0/24')
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('mac_address', item)
        sql, params = conn.calls[0]
        self.assertIn('LEFT JOIN PREFIXES', sql)
        self.assertIn('ORDER BY IA.UPDATED_AT DESC', sql)
        self.assertEqual(params, ('192.0.2.10', '192.0.2.10', 50))

    def test_device_query_projects_topology(self):
        conn = _Conn(topology=[LINK_ROW])
        result = search_service.associations(conn, {'device_id': 'device-1'})
        self.assertEqual(result['ipam'], [])
        item = result['topology'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'source_device_id', 'source_hostname', 'source_port',
                'target_device_id', 'target_hostname', 'target_port',
                'confidence', 'status', 'last_seen', 'link_kind',
            },
        )
        self.assertEqual(item['confidence'], 0.75)
        self.assertNotIn('metadata_json', item)
        sql, params = conn.calls[0]
        self.assertIn('ORDER BY CONFIDENCE DESC', sql)
        self.assertEqual(params, ('device-1', 'device-1', 100))

    def test_both_params_query_both_tables(self):
        conn = _Conn(ipam=[IPAM_ROW], topology=[LINK_ROW])
        result = search_service.associations(
            conn, {'address': '192.0.2.10', 'device_id': 'device-1'},
        )
        self.assertEqual(len(result['ipam']), 1)
        self.assertEqual(len(result['topology']), 1)
        self.assertEqual(len(conn.calls), 2)

    def test_confidence_defaults_to_zero(self):
        conn = _Conn(topology=[{**LINK_ROW, 'confidence': None, 'link_kind': ''}])
        item = search_service.associations(conn, {'device_id': 'device-1'})['topology'][0]
        self.assertEqual(item['confidence'], 0.0)
        self.assertEqual(item['link_kind'], 'physical')

    def test_overlong_params_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'address 不能超过 128 字符'):
            search_service.associations(_Conn(), {'address': 'x' * 129})
        with self.assertRaisesMessage(ValueError, 'device_id 不能超过 120 字符'):
            search_service.associations(_Conn(), {'device_id': 'x' * 121})


class AssociationsRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-search-associations'),
            '/api/netops/config-search/associations/',
        )

    def test_requires_view_permission(self):
        self.assertEqual(
            ConfigSearchViewSet.rbac_permissions['associations'],
            'netops.config.view',
        )

    def test_view_returns_both_sections(self):
        request = _request({'device_id': 'device-1'})
        conn = _Conn(topology=[LINK_ROW])
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ):
            response = _view(request).associations(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['ipam'], [])
        self.assertEqual(response.data['topology'][0]['id'], 'link-1')

    def test_view_maps_value_error_to_400(self):
        request = _request({'address': 'x' * 200})
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ):
            with self.assertRaisesMessage(ValidationError, 'address 不能超过'):
                _view(request).associations(request)
