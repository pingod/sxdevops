"""机架类型目录接口与字段校验的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import rack_type_ops
from netops.network import views as network_views
from netops.network.urls import router
from netops.network.views import RackTypeViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    def close(self):
        return None


RACK_TYPE = {
    'id': 'rt1', 'name': '标准 42U', 'vendor': 'ACME', 'model': 'R42',
    'total_u': 42, 'width_mm': 600, 'depth_mm': 1000, 'max_weight_kg': 0,
    'power_capacity_watts': 0, 'allow_front_rear_mount': 1,
    'mount_policy': 'front_rear', 'description': '',
}


class RackTypeRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _view, _base in router.registry}
        self.assertIn('cmdb-rack-types', prefixes)
        self.assertEqual(
            reverse('netops-cmdb-rack-type-list'),
            '/api/netops/cmdb-rack-types/',
        )
        self.assertEqual(
            reverse('netops-cmdb-rack-type-detail', kwargs={'pk': 'rt1'}),
            '/api/netops/cmdb-rack-types/rt1/',
        )

    def test_permissions_split_read_and_manage(self):
        self.assertEqual(RackTypeViewSet.netops_module, 'cmdb')
        self.assertEqual(
            RackTypeViewSet.rbac_permissions['list'], 'netops.cmdb.view',
        )
        self.assertEqual(
            RackTypeViewSet.rbac_permissions['retrieve'], 'netops.cmdb.view',
        )
        for action in ('create', 'update', 'partial_update', 'destroy'):
            self.assertEqual(
                RackTypeViewSet.rbac_permissions[action],
                'netops.cmdb.manage',
            )


class RackTypeNormalizeTests(SimpleTestCase):
    def test_create_fills_defaults_and_trims(self):
        payload = rack_type_ops.normalize_create({
            'name': ' 标准 42U ', 'vendor': ' ACME ', 'unknown': 'x',
        })
        self.assertEqual(payload, {
            'name': '标准 42U', 'vendor': 'ACME', 'model': '',
            'total_u': 42, 'width_mm': 600, 'depth_mm': 1000,
            'max_weight_kg': 0, 'power_capacity_watts': 0,
            'allow_front_rear_mount': True, 'mount_policy': 'front_rear',
            'description': '',
        })
        self.assertNotIn('unknown', payload)

    def test_create_requires_name(self):
        with self.assertRaisesMessage(ValueError, '名称不能为空'):
            rack_type_ops.normalize_create({'vendor': 'ACME'})

    def test_text_limits(self):
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_type_ops.normalize_create({'name': 'x' * 121})
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_type_ops.normalize_create({'name': 'ok', 'description': 'y' * 501})

    def test_int_fields_are_coerced_and_bounded(self):
        payload = rack_type_ops.normalize_create({
            'name': 'ok', 'total_u': '48', 'width_mm': 800,
        })
        self.assertEqual(payload['total_u'], 48)
        self.assertEqual(payload['width_mm'], 800)
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            rack_type_ops.normalize_create({'name': 'ok', 'total_u': 'abc'})
        with self.assertRaisesMessage(ValueError, '之间'):
            rack_type_ops.normalize_create({'name': 'ok', 'total_u': 0})
        with self.assertRaisesMessage(ValueError, '之间'):
            rack_type_ops.normalize_create({'name': 'ok', 'depth_mm': 5000})

    def test_mount_policy_enum_and_front_only(self):
        payload = rack_type_ops.normalize_create({
            'name': 'ok', 'mount_policy': 'FRONT_ONLY',
        })
        self.assertEqual(payload['mount_policy'], 'front_only')
        self.assertFalse(payload['allow_front_rear_mount'])
        with self.assertRaisesMessage(ValueError, '挂载策略'):
            rack_type_ops.normalize_create({'name': 'ok', 'mount_policy': 'side'})

    def test_bool_values_are_normalized(self):
        payload = rack_type_ops.normalize_create({
            'name': 'ok', 'allow_front_rear_mount': 'false',
        })
        self.assertFalse(payload['allow_front_rear_mount'])
        payload = rack_type_ops.normalize_create({
            'name': 'ok', 'allow_front_rear_mount': 'yes',
        })
        self.assertTrue(payload['allow_front_rear_mount'])

    def test_update_keeps_only_provided_fields(self):
        payload = rack_type_ops.normalize_update({
            'vendor': ' 华为 ', 'total_u': '48', 'unknown': 'x',
        })
        self.assertEqual(payload, {'vendor': '华为', 'total_u': 48})

    def test_update_requires_at_least_one_field(self):
        with self.assertRaisesMessage(ValueError, '请提供'):
            rack_type_ops.normalize_update({})

    def test_filters_trim_and_bound_keyword(self):
        self.assertEqual(
            rack_type_ops.normalize_filters({'keyword': ' 42U '}),
            {'q': '42U'},
        )
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_type_ops.normalize_filters({'q': 'x' * 101})


class RackTypeViewTests(SimpleTestCase):
    class View(RackTypeViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None, params=None):
        return SimpleNamespace(data=data or {}, query_params=params or {})

    def test_list_filters_and_paginates(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.list_rack_types',
            return_value=[RACK_TYPE, {**RACK_TYPE, 'id': 'rt2', 'name': '网络柜'}],
        ) as listing:
            response = view.list(self._request(params={
                'q': '标准', 'page': '1', 'page_size': '50',
            }))
        listing.assert_called_once()
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['items'][0]['id'], 'rt1')
        self.assertEqual(response.data['page'], 1)

    def test_list_rejects_long_keyword(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '不能超过'):
            view.list(self._request(params={'q': 'x' * 101}))

    def test_retrieve_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            side_effect=ValueError('not found'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.retrieve(self._request(), 'missing')

    def test_create_calls_engine_and_writes_event(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.create_rack_type',
            return_value=RACK_TYPE,
        ) as create, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.create(self._request(data={'name': ' 标准 42U '}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.kwargs['name'], '标准 42U')
        self.assertEqual(create.call_args.kwargs['total_u'], 42)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack_type.create',
        )
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['mount_policy'], 'front_rear',
        )

    def test_create_rejects_blank_name_before_engine(self):
        view = self.View()
        with mock.patch(
            'netops.engine.services.rack_service.create_rack_type',
        ) as create:
            with self.assertRaisesMessage(ValidationError, '名称不能为空'):
                view.create(self._request(data={'name': '  '}))
        create.assert_not_called()

    def test_update_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            side_effect=ValueError('not found'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.update(self._request(data={'vendor': 'ACME'}), 'missing')

    def test_update_calls_engine_and_writes_event(self):
        view = self.View()
        updated = {**RACK_TYPE, 'vendor': '华为'}
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            return_value=RACK_TYPE,
        ), mock.patch(
            'netops.engine.services.rack_service.update_rack_type',
            return_value=updated,
        ) as update, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.update(self._request(data={'vendor': ' 华为 '}), 'rt1')
        self.assertEqual(response.data['vendor'], '华为')
        self.assertEqual(update.call_args.kwargs, {'vendor': '华为'})
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack_type.update',
        )

    def test_delete_in_use_returns_chinese_error(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            return_value=RACK_TYPE,
        ), mock.patch(
            'netops.engine.services.rack_service.delete_rack_type',
            side_effect=ValueError('Cannot delete rack type: one or more racks are using it.'),
        ):
            with self.assertRaisesMessage(ValidationError, '已被机架引用'):
                view.destroy(self._request(), 'rt1')

    def test_delete_missing_returns_404(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            side_effect=ValueError('not found'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.destroy(self._request(), 'missing')

    def test_delete_calls_engine_and_writes_event(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_service.get_rack_type',
            return_value=RACK_TYPE,
        ), mock.patch(
            'netops.engine.services.rack_service.delete_rack_type',
        ) as delete, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.destroy(self._request(), 'rt1')
        delete.assert_called_once()
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack_type.delete',
        )