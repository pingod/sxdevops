"""机架批量设备索引的单元测试（不访问真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import rack_ops_service
from netops.network import views as network_views
from netops.network.views import RackViewSet


class _Conn:
    """按请求的机架标识返回存在行，并记录执行过的参数。"""

    def __init__(self, existing):
        self.existing = set(existing)
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        rows = [{'id': rack_id} for rack_id in params if rack_id in self.existing]
        return SimpleNamespace(fetchall=lambda: rows)


@contextmanager
def _connection(conn=None):
    yield conn or _Conn(existing=[])


def _request(query=None):
    return SimpleNamespace(
        method='GET',
        query_params=query or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _entry(**overrides):
    item = {
        'id': 'rd-1',
        'name': 'core-switch',
        'physical_hostname': 'core-01',
        'network_device_id': 'dev-1',
        'network_hostname': 'core-01',
    }
    item.update(overrides)
    return item


class RouteTests(SimpleTestCase):
    def test_device_index_route_reverses(self):
        self.assertEqual(
            reverse('netops-cmdb-rack-device-index'),
            '/api/netops/cmdb-racks/device-index/',
        )

    def test_device_index_requires_cmdb_view(self):
        self.assertEqual(
            RackViewSet.rbac_permissions['device_index'],
            'netops.cmdb.view',
        )


class DeviceIndexServiceTests(SimpleTestCase):
    def test_empty_request_skips_database(self):
        conn = _Conn(existing=[])
        payload = rack_ops_service.device_index(conn, '')
        self.assertEqual(payload['racks'], {})
        self.assertEqual(payload['requested_count'], 0)
        self.assertEqual(payload['rack_count'], 0)
        self.assertFalse(payload['truncated'])
        self.assertEqual(conn.calls, [])

    def test_dedupes_and_ignores_blank_ids(self):
        conn = _Conn(existing=['rack-a'])
        with mock.patch.object(
            rack_ops_service.rack_service, 'list_rack_device_index',
            return_value={'rack-a': [_entry()]},
        ) as index_call:
            payload = rack_ops_service.device_index(
                conn, ' rack-a , ,rack-a,',
            )
        self.assertEqual(conn.calls[0][1], ('rack-a',))
        self.assertEqual(payload['requested_count'], 1)
        index_call.assert_called_once_with(conn, ['rack-a'])

    def test_unknown_racks_are_dropped(self):
        conn = _Conn(existing=['rack-a'])
        with mock.patch.object(
            rack_ops_service.rack_service, 'list_rack_device_index',
            return_value={'rack-a': [_entry()]},
        ) as index_call:
            payload = rack_ops_service.device_index(
                conn, 'rack-a,rack-missing',
            )
        index_call.assert_called_once_with(conn, ['rack-a'])
        self.assertEqual(sorted(payload['racks']), ['rack-a'])
        self.assertEqual(payload['rack_count'], 1)
        self.assertNotIn('rack-missing', payload['racks'])

    def test_projects_only_identity_fields(self):
        conn = _Conn(existing=['rack-a'])
        engine_item = _entry(tenant_id='tenant-x', asset_id='asset-1', metadata_json='{}')
        with mock.patch.object(
            rack_ops_service.rack_service, 'list_rack_device_index',
            return_value={'rack-a': [engine_item, 'not-a-dict']},
        ):
            payload = rack_ops_service.device_index(conn, 'rack-a')
        item = payload['racks']['rack-a'][0]
        self.assertEqual(item, {
            'id': 'rd-1',
            'name': 'core-switch',
            'physical_hostname': 'core-01',
            'network_device_id': 'dev-1',
            'network_hostname': 'core-01',
        })
        self.assertEqual(len(payload['racks']['rack-a']), 1)
        self.assertEqual(payload['device_count'], 1)

    def test_limits_to_100_racks_and_marks_truncated(self):
        requested = [f'rack-{index}' for index in range(101)]
        conn = _Conn(existing=requested)
        with mock.patch.object(
            rack_ops_service.rack_service, 'list_rack_device_index',
            return_value={},
        ) as index_call:
            payload = rack_ops_service.device_index(conn, ','.join(requested))
        self.assertTrue(payload['truncated'])
        self.assertEqual(payload['requested_count'], 101)
        self.assertEqual(payload['limit'], 100)
        self.assertEqual(len(index_call.call_args.args[1]), 100)


class DeviceIndexViewTests(SimpleTestCase):
    def test_view_forwards_rack_ids_and_returns_payload(self):
        payload = {'racks': {'rack-a': []}, 'rack_count': 1}
        with mock.patch.object(network_views, '_run', return_value=payload) as run_call, \
                mock.patch.object(network_views, 'engine_connection', _connection):
            response = RackViewSet().device_index(
                _request({'rack_ids': 'rack-a,rack-b'}),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(run_call.call_args.kwargs['rack_ids'], 'rack-a,rack-b')

    def test_view_accepts_ids_alias(self):
        payload = {'racks': {}}
        with mock.patch.object(network_views, '_run', return_value=payload) as run_call, \
                mock.patch.object(network_views, 'engine_connection', _connection):
            RackViewSet().device_index(_request({'ids': 'rack-a'}))
        self.assertEqual(run_call.call_args.kwargs['rack_ids'], 'rack-a')

    def test_view_maps_value_error_to_validation_error(self):
        with mock.patch.object(
            rack_ops_service, 'device_index',
            side_effect=ValueError('机架标识不合法'),
        ), mock.patch.object(network_views, 'engine_connection', _connection):
            with self.assertRaisesMessage(ValidationError, '机架标识不合法'):
                RackViewSet().device_index(_request({'rack_ids': 'rack-a'}))
