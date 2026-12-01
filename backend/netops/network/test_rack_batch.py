"""机架批量创建接口与事务边界的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.network import rack_ops_service
from netops.network import views as network_views
from netops.network.views import RackViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    def __init__(self):
        self.events = []

    def execute(self, sql):
        self.events.append(('execute', sql))

    def commit(self):
        self.events.append(('commit',))

    def rollback(self):
        self.events.append(('rollback',))

    def close(self):
        return None


RACK = {
    'id': 'r1', 'name': '机柜 A', 'rack_code': 'RK-A',
    'site_id': 's1', 'total_u': 42,
}


class RackBatchRouteTests(SimpleTestCase):
    def test_batch_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-rack-batch'),
            '/api/netops/cmdb-racks/batch/',
        )

    def test_batch_requires_manage_permission(self):
        self.assertEqual(
            RackViewSet.rbac_permissions['batch_create'], 'netops.cmdb.manage',
        )


class RackBatchNormalizeTests(SimpleTestCase):
    def test_minimal_row_is_trimmed(self):
        items = rack_ops_service.normalize_rack_batch_items({
            'items': [{'name': ' 机柜 A ', 'site_id': ' s1 ', 'unknown': 'x'}],
        })
        self.assertEqual(items, [{'name': '机柜 A', 'site_id': 's1'}])

    def test_items_must_be_non_empty_list(self):
        with self.assertRaisesMessage(ValueError, '非空数组'):
            rack_ops_service.normalize_rack_batch_items({'items': []})
        with self.assertRaisesMessage(ValueError, '非空数组'):
            rack_ops_service.normalize_rack_batch_items({})

    def test_row_count_is_bounded(self):
        rows = [{'name': 'r', 'site_id': 's'}] * 51
        with self.assertRaisesMessage(ValueError, '最多创建 50'):
            rack_ops_service.normalize_rack_batch_items({'items': rows})

    def test_row_must_be_object(self):
        with self.assertRaisesMessage(ValueError, '不是对象'):
            rack_ops_service.normalize_rack_batch_items({'items': ['x']})

    def test_name_and_site_are_required(self):
        with self.assertRaisesMessage(ValueError, '机架名称不能为空'):
            rack_ops_service.normalize_rack_batch_items({
                'items': [{'name': ' ', 'site_id': 's1'}],
            })
        with self.assertRaisesMessage(ValueError, '所属站点不能为空'):
            rack_ops_service.normalize_rack_batch_items({
                'items': [{'name': '机柜 A'}],
            })

    def test_numeric_fields_are_coerced_and_bounded(self):
        items = rack_ops_service.normalize_rack_batch_items({'items': [{
            'name': '机柜 A', 'site_id': 's1',
            'total_u': '48', 'power_capacity_watts': '6000',
            'width_mm': 800, 'depth_mm': 1200,
        }]})
        self.assertEqual(items[0]['total_u'], 48)
        self.assertEqual(items[0]['power_capacity_watts'], 6000)
        self.assertEqual(items[0]['width_mm'], 800)
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            rack_ops_service.normalize_rack_batch_items({'items': [{
                'name': '机柜 A', 'site_id': 's1', 'total_u': 'abc',
            }]})
        with self.assertRaisesMessage(ValueError, '之间'):
            rack_ops_service.normalize_rack_batch_items({'items': [{
                'name': '机柜 A', 'site_id': 's1', 'total_u': 0,
            }]})

    def test_empty_numeric_is_skipped(self):
        items = rack_ops_service.normalize_rack_batch_items({'items': [{
            'name': '机柜 A', 'site_id': 's1', 'total_u': '',
        }]})
        self.assertNotIn('total_u', items[0])

    def test_mount_policy_and_bool(self):
        items = rack_ops_service.normalize_rack_batch_items({'items': [{
            'name': '机柜 A', 'site_id': 's1',
            'mount_policy': 'front_only', 'allow_front_rear_mount': 'false',
        }]})
        self.assertEqual(items[0]['mount_policy'], 'front_only')
        self.assertFalse(items[0]['allow_front_rear_mount'])
        with self.assertRaisesMessage(ValueError, '挂载策略'):
            rack_ops_service.normalize_rack_batch_items({'items': [{
                'name': '机柜 A', 'site_id': 's1', 'mount_policy': 'side',
            }]})

    def test_text_limits(self):
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_ops_service.normalize_rack_batch_items({'items': [{
                'name': 'x' * 161, 'site_id': 's1',
            }]})
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_ops_service.normalize_rack_batch_items({'items': [{
                'name': '机柜 A', 'site_id': 's1', 'description': 'y' * 501,
            }]})


class RackBatchServiceTests(SimpleTestCase):
    def test_success_commits_and_returns_rows(self):
        conn = FakeConn()
        items = [{'name': '机柜 A', 'site_id': 's1'}]
        with mock.patch.object(
            rack_ops_service.rack_service, 'create_rack', return_value=RACK,
        ) as create:
            payload = rack_ops_service.create_rack_batch(conn, items)
        create.assert_called_once_with(conn, commit=False, **items[0])
        self.assertEqual(payload['items'][0]['id'], 'r1')
        self.assertFalse(payload['dry_run'])
        self.assertEqual(conn.events[-1], ('commit',))

    def test_dry_run_rolls_back(self):
        conn = FakeConn()
        with mock.patch.object(
            rack_ops_service.rack_service, 'create_rack', return_value=RACK,
        ):
            payload = rack_ops_service.create_rack_batch(
                conn, [{'name': '机柜 A', 'site_id': 's1'}], dry_run=True,
            )
        self.assertTrue(payload['dry_run'])
        self.assertEqual(conn.events[-1], ('rollback',))

    def test_row_failure_rolls_back_with_index(self):
        conn = FakeConn()
        with mock.patch.object(
            rack_ops_service.rack_service, 'create_rack',
            side_effect=[RACK, ValueError('boom')],
        ):
            with self.assertRaisesMessage(
                rack_ops_service.RackBatchError, '第 2 个机架创建失败',
            ) as caught:
                rack_ops_service.create_rack_batch(conn, [
                    {'name': '机柜 A', 'site_id': 's1'},
                    {'name': '机柜 B', 'site_id': 's1'},
                ])
        self.assertEqual(caught.exception.items[0]['index'], 2)
        self.assertEqual(caught.exception.items[0]['message'], 'boom')
        self.assertEqual(conn.events[-1], ('rollback',))


class RackBatchViewTests(SimpleTestCase):
    class View(RackViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None):
        return SimpleNamespace(data=data or {}, query_params={})

    def test_batch_create_returns_201_and_mirrors_event(self):
        view = self.View()
        payload = {'dry_run': False, 'items': [{'index': 1, 'id': 'r1'}]}
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch.object(
            rack_ops_service, 'create_rack_batch', return_value=payload,
        ) as create, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.batch_create(self._request(data={
                'items': [{'name': '机柜 A', 'site_id': 's1'}],
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.kwargs['dry_run'], False)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack.batch',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['count'], 1)

    def test_dry_run_returns_200(self):
        view = self.View()
        payload = {'dry_run': True, 'items': [{'index': 1, 'id': 'r1'}]}
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch.object(
            rack_ops_service, 'create_rack_batch', return_value=payload,
        ), mock.patch.object(network_views, 'mirror_event'):
            response = view.batch_create(self._request(data={
                'items': [{'name': '机柜 A', 'site_id': 's1'}],
                'dry_run': True,
            }))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['dry_run'])

    def test_invalid_items_return_validation_error(self):
        view = self.View()
        with mock.patch.object(
            rack_ops_service, 'create_rack_batch',
        ) as create:
            with self.assertRaisesMessage(ValidationError, '机架名称不能为空'):
                view.batch_create(self._request(data={
                    'items': [{'name': '', 'site_id': 's1'}],
                }))
        create.assert_not_called()

    def test_batch_error_returns_row_details(self):
        view = self.View()
        error = rack_ops_service.RackBatchError(
            '第 2 个机架创建失败：boom',
            items=[{'index': 2, 'message': 'boom'}],
            status_code=400,
        )
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch.object(
            rack_ops_service, 'create_rack_batch', side_effect=error,
        ):
            with self.assertRaisesMessage(ValidationError, '第 2 个机架'):
                view.batch_create(self._request(data={
                    'items': [{'name': '机柜 A', 'site_id': 's1'}],
                }))

    def test_conflict_status_maps_to_netops_conflict(self):
        view = self.View()
        error = rack_ops_service.RackBatchError(
            '机架名称重复',
            items=[{'index': 1, 'message': 'duplicate'}],
            status_code=409,
        )
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch.object(
            rack_ops_service, 'create_rack_batch', side_effect=error,
        ):
            with self.assertRaises(NetopsConflict):
                view.batch_create(self._request(data={
                    'items': [{'name': '机柜 A', 'site_id': 's1'}],
                }))