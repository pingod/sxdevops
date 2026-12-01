"""VLAN 业务归属接口与字段校验的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import vlan_binding_ops
from netops.network import views as network_views
from netops.network.urls import router
from netops.network.views import VlanBusinessBindingViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    def close(self):
        return None


BINDING = {
    'id': 'vb1', 'site_id': 's1', 'vrf_id': 'v1', 'vlan_id': 100,
    'business_system': '订单系统', 'department': '电商', 'owner': 'noc',
    'business_level': 'P2', 'status': 'active', 'description': '',
}


class VlanBindingRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _view, _base in router.registry}
        self.assertIn('cmdb-vlan-business-bindings', prefixes)
        self.assertEqual(
            reverse('netops-cmdb-vlan-binding-list'),
            '/api/netops/cmdb-vlan-business-bindings/',
        )
        self.assertEqual(
            reverse('netops-cmdb-vlan-binding-detail', kwargs={'pk': 'vb1'}),
            '/api/netops/cmdb-vlan-business-bindings/vb1/',
        )

    def test_permissions_split_read_and_manage(self):
        self.assertEqual(VlanBusinessBindingViewSet.netops_module, 'cmdb')
        self.assertEqual(
            VlanBusinessBindingViewSet.rbac_permissions['list'],
            'netops.cmdb.view',
        )
        for action in ('create', 'update', 'partial_update', 'destroy'):
            self.assertEqual(
                VlanBusinessBindingViewSet.rbac_permissions[action],
                'netops.cmdb.manage',
            )


class VlanBindingNormalizeTests(SimpleTestCase):
    def test_create_fills_defaults_and_trims(self):
        payload = vlan_binding_ops.normalize_create({
            'site_id': ' s1 ', 'vlan_id': '100', 'business_system': ' 订单系统 ',
            'business_level': 'p2', 'status': 'ACTIVE', 'unknown': 'x',
        })
        self.assertEqual(payload, {
            'site_id': 's1', 'vrf_id': '', 'vlan_id': 100,
            'business_system': '订单系统', 'department': '', 'owner': '',
            'business_level': 'P2', 'status': 'active', 'description': '',
        })
        self.assertNotIn('unknown', payload)

    def test_create_requires_business_system(self):
        with self.assertRaisesMessage(ValueError, '业务系统不能为空'):
            vlan_binding_ops.normalize_create({'vlan_id': 100})

    def test_vlan_id_is_bounded(self):
        with self.assertRaisesMessage(ValueError, '1-4094'):
            vlan_binding_ops.normalize_create({'vlan_id': 4095})
        with self.assertRaisesMessage(ValueError, '整数'):
            vlan_binding_ops.normalize_create({'vlan_id': 'abc'})

    def test_level_and_status_enums(self):
        with self.assertRaisesMessage(ValueError, '业务等级'):
            vlan_binding_ops.normalize_create({
                'vlan_id': 1, 'business_system': 'x', 'business_level': 'P5',
            })
        with self.assertRaisesMessage(ValueError, '状态'):
            vlan_binding_ops.normalize_create({
                'vlan_id': 1, 'business_system': 'x', 'status': 'closed',
            })

    def test_text_limits(self):
        with self.assertRaisesMessage(ValueError, '不能超过'):
            vlan_binding_ops.normalize_create({
                'vlan_id': 1, 'business_system': 'x' * 161,
            })
        with self.assertRaisesMessage(ValueError, '不能超过'):
            vlan_binding_ops.normalize_create({
                'vlan_id': 1, 'business_system': 'x', 'owner': 'y' * 129,
            })

    def test_update_keeps_only_provided_fields(self):
        payload = vlan_binding_ops.normalize_update({'owner': ' 运维 ', 'status': 'retired'})
        self.assertEqual(payload, {'owner': '运维', 'status': 'retired'})

    def test_update_requires_at_least_one_field(self):
        with self.assertRaisesMessage(ValueError, '请提供'):
            vlan_binding_ops.normalize_update({})

    def test_filters_validate_status_and_vlan(self):
        filters = vlan_binding_ops.normalize_filters({
            'site_id': ' s1 ', 'vlan_id': '10', 'status': 'PLANNED', 'q': ' 订单 ',
        })
        self.assertEqual(filters, {
            'site_id': 's1', 'vrf_id': '', 'vlan_id': 10,
            'q': '订单', 'status': 'planned',
        })
        with self.assertRaisesMessage(ValueError, '状态'):
            vlan_binding_ops.normalize_filters({'status': 'closed'})
        with self.assertRaisesMessage(ValueError, 'VLAN ID'):
            vlan_binding_ops.normalize_filters({'vlan_id': '0'})


class VlanBindingViewTests(SimpleTestCase):
    class View(VlanBusinessBindingViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None, params=None):
        return SimpleNamespace(data=data or {}, query_params=params or {})

    def test_list_passes_filters_and_pagination(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_vlan_business_bindings',
            return_value={'items': [BINDING], 'total': 1, 'page': 2, 'page_size': 50},
        ) as listing:
            response = view.list(self._request(params={
                'site_id': 's1', 'vlan_id': '100', 'status': 'active',
                'page': '2', 'page_size': '50',
            }))
        self.assertEqual(response.data['total'], 1)
        listing.assert_called_once_with(
            mock.ANY, site_id='s1', vrf_id='', vlan_id=100, q='',
            status='active', page=2, page_size=50,
        )

    def test_list_rejects_unknown_status(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '状态'):
            view.list(self._request(params={'status': 'closed'}))

    def test_create_calls_engine_and_writes_event(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.create_vlan_business_binding',
            return_value=BINDING,
        ) as create, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.create(self._request(data={
                'site_id': 's1', 'vrf_id': 'v1', 'vlan_id': 100,
                'business_system': '订单系统', 'business_level': 'P2',
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(create.call_args.kwargs['business_system'], '订单系统')
        self.assertEqual(create.call_args.kwargs['status'], 'active')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.vlan_binding.create',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['business_level'], 'P2')

    def test_update_missing_binding_returns_404(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_vlan_business_binding',
            side_effect=ValueError('not found'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.update(self._request(data={'owner': 'noc'}), 'missing')

    def test_update_calls_engine_and_writes_event(self):
        view = self.View()
        updated = {**BINDING, 'owner': '运维'}
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_vlan_business_binding',
            return_value=BINDING,
        ), mock.patch(
            'netops.engine.services.cmdb_service.update_vlan_business_binding',
            return_value=updated,
        ) as update, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.update(self._request(data={'owner': ' 运维 '}), 'vb1')
        self.assertEqual(response.data['owner'], '运维')
        self.assertEqual(update.call_args.kwargs, {'owner': '运维'})
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.vlan_binding.update',
        )

    def test_delete_missing_binding_returns_404(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_vlan_business_binding',
            side_effect=ValueError('not found'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.destroy(self._request(), 'missing')

    def test_delete_calls_engine_and_writes_event(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_vlan_business_binding',
            return_value=BINDING,
        ), mock.patch(
            'netops.engine.services.cmdb_service.delete_vlan_business_binding',
            return_value=None,
        ) as delete, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.destroy(self._request(), 'vb1')
        self.assertEqual(response.status_code, 204)
        delete.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.vlan_binding.delete',
        )