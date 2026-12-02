"""IPAM 原生模型目录（VLAN 分组、路由目标、RIR、聚合、ASN）适配层与视图测试。

引擎函数全部 mock；适配层不做数据库查询，视图只负责权限与事件墙。
"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_native_ops, views as network_views
from netops.network.views import (
    AggregateViewSet, AsnViewSet, RirViewSet, RouteTargetViewSet, VlanGroupViewSet,
)

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}

SERVICE = 'netops.engine.services.ipam_native_models_service'


class PagingTests(SimpleTestCase):
    def test_page_params_clamp(self):
        self.assertEqual(ipam_native_ops.page_params(0, 0), (1, 50))
        self.assertEqual(ipam_native_ops.page_params(-1, 9999), (1, 200))
        self.assertEqual(ipam_native_ops.page_params('x', 'y'), (1, 50))

    def test_page_slices(self):
        payload = ipam_native_ops._page(list(range(7)), 2, 3)
        self.assertEqual(payload['total'], 7)
        self.assertEqual(payload['items'], [3, 4, 5])
        self.assertEqual(payload['page'], 2)


class VlanGroupTests(SimpleTestCase):
    def test_list_whitelists_and_counts(self):
        rows = [{
            'id': 'g1', 'name': '生产', 'slug': 'prod', 'scope_type': 'site',
            'scope_id': 'site-1', 'min_vid': 10, 'max_vid': 200, 'description': '',
            'vlan_count': '3', 'created_at': '', 'updated_at': '',
            'tenant_id': 'tenant-default',
        }]
        with mock.patch(f'{SERVICE}.list_vlan_groups', return_value=rows):
            payload = ipam_native_ops.list_vlan_groups()
        item = payload['items'][0]
        self.assertEqual(item['vlan_count'], 3)
        self.assertNotIn('tenant_id', item)
        self.assertEqual(payload['total'], 1)

    def test_create_validates_scope_and_range(self):
        with self.assertRaisesMessage(ValueError, '不能为空'):
            ipam_native_ops.create_vlan_group({})
        with self.assertRaisesMessage(ValueError, '只接受 site'):
            ipam_native_ops.create_vlan_group({'name': 'x', 'scope_type': 'rack'})
        with self.assertRaisesMessage(ValueError, '必须指定站点'):
            ipam_native_ops.create_vlan_group({'name': 'x', 'scope_type': 'site'})
        with self.assertRaisesMessage(ValueError, '不能大于'):
            ipam_native_ops.create_vlan_group(
                {'name': 'x', 'min_vid': 300, 'max_vid': 200},
            )
        with self.assertRaisesMessage(ValueError, '必须在 1-4094'):
            ipam_native_ops.create_vlan_group({'name': 'x', 'min_vid': 0})

    def test_create_forwards_normalized_values(self):
        with mock.patch(
            f'{SERVICE}.create_vlan_group',
            return_value={'id': 'g1', 'name': '生产', 'scope_type': 'site',
                          'scope_id': 'site-1', 'min_vid': 1, 'max_vid': 4094,
                          'vlan_count': 0},
        ) as engine:
            payload = ipam_native_ops.create_vlan_group(
                {'name': ' 生产 ', 'scope_type': 'SITE', 'scope_id': 'site-1'},
            )
        kwargs = engine.call_args.kwargs
        self.assertEqual(kwargs['name'], '生产')
        self.assertEqual(kwargs['scope_type'], 'site')
        self.assertEqual(kwargs['min_vid'], 1)
        self.assertEqual(kwargs['max_vid'], 4094)
        self.assertEqual(payload['id'], 'g1')

    def test_duplicate_name_maps_to_conflict(self):
        with mock.patch(
            f'{SERVICE}.create_vlan_group',
            side_effect=ValueError('VLAN Group 生产 already exists'),
        ):
            with self.assertRaises(FileExistsError):
                ipam_native_ops.create_vlan_group({'name': '生产'})

    def test_missing_site_scope_maps_to_lookup(self):
        with mock.patch(
            f'{SERVICE}.create_vlan_group',
            side_effect=ValueError('Scoped site not found in this security tenant'),
        ):
            with self.assertRaises(LookupError):
                ipam_native_ops.create_vlan_group(
                    {'name': 'x', 'scope_type': 'site', 'scope_id': 'site-9'},
                )

    def test_assign_and_delete(self):
        with mock.patch(
            f'{SERVICE}.assign_vlan_to_group',
            return_value={'id': 'v1', 'vlan_id': 100, 'name': '业务',
                          'vlan_group_id': 'g1'},
        ) as engine:
            payload = ipam_native_ops.assign_vlan_group('v1', 'g1')
        self.assertEqual(engine.call_args.args, ('v1', 'g1'))
        self.assertEqual(payload['vlan_group_id'], 'g1')
        with mock.patch(f'{SERVICE}.delete_vlan_group', return_value=True):
            self.assertTrue(ipam_native_ops.delete_vlan_group('g1')['deleted'])
        with mock.patch(f'{SERVICE}.delete_vlan_group', return_value=False):
            with self.assertRaises(LookupError):
                ipam_native_ops.delete_vlan_group('g1')


class RouteTargetTests(SimpleTestCase):
    def test_create_requires_format(self):
        with self.assertRaisesMessage(ValueError, 'ASN:nn'):
            ipam_native_ops.create_route_target({'name': '65001'})
        with mock.patch(
            f'{SERVICE}.create_route_target',
            return_value={'id': 'rt1', 'name': '65001:100'},
        ):
            payload = ipam_native_ops.create_route_target({'name': '65001:100'})
        self.assertEqual(payload['name'], '65001:100')

    def test_list_whitelists(self):
        with mock.patch(
            f'{SERVICE}.list_route_targets',
            return_value=[{'id': 'rt1', 'name': '65001:100', 'tenant_id': 'tenant-default'}],
        ):
            payload = ipam_native_ops.list_route_targets()
        self.assertEqual(set(payload['items'][0]), set(ipam_native_ops._ROUTE_TARGET_FIELDS))

    def test_vrf_targets_read_and_write(self):
        row = {
            'vrf_id': 'vrf-1', 'vrf_name': 'core',
            'import_targets': [{'id': 'rt1', 'name': '65001:100', 'description': ''}],
            'export_targets': [],
        }
        with mock.patch(f'{SERVICE}.get_vrf_route_targets', return_value=row):
            payload = ipam_native_ops.get_vrf_route_targets('vrf-1')
        self.assertEqual(payload['vrf_name'], 'core')
        self.assertEqual(payload['import_targets'][0]['id'], 'rt1')
        with mock.patch(
            f'{SERVICE}.set_vrf_route_targets', return_value=row,
        ) as engine:
            ipam_native_ops.set_vrf_route_targets(
                'vrf-1', {'import_target_ids': ['rt1', 'rt1'], 'export_target_ids': []},
            )
        self.assertEqual(engine.call_args.kwargs['import_target_ids'], ['rt1'])

    def test_vrf_targets_reject_bad_lists(self):
        with self.assertRaisesMessage(ValueError, '数组'):
            ipam_native_ops.set_vrf_route_targets('vrf-1', {'import_target_ids': 'rt1'})
        with self.assertRaisesMessage(ValueError, '空值'):
            ipam_native_ops.set_vrf_route_targets('vrf-1', {'import_target_ids': [' ']})
        with self.assertRaisesMessage(ValueError, '最多'):
            ipam_native_ops.set_vrf_route_targets(
                'vrf-1',
                {'import_target_ids': [f'rt{i}' for i in range(ipam_native_ops.MAX_ITEMS + 1)]},
            )


class RirAggregateAsnTests(SimpleTestCase):
    def test_rir_create_and_delete(self):
        with mock.patch(
            f'{SERVICE}.create_rir',
            return_value={'id': 'rir-1', 'name': 'RFC1918', 'is_private': True,
                          'aggregate_count': 0, 'asn_count': 0},
        ) as engine:
            payload = ipam_native_ops.create_rir({'name': 'RFC1918', 'is_private': 'true'})
        self.assertTrue(engine.call_args.kwargs['is_private'])
        self.assertTrue(payload['is_private'])
        with mock.patch(
            f'{SERVICE}.delete_rir',
            side_effect=ValueError('Cannot delete RIR while Aggregates reference it'),
        ):
            with self.assertRaises(FileExistsError):
                ipam_native_ops.delete_rir('rir-1')

    def test_aggregate_validates_cidr_and_forwards_canonical(self):
        with self.assertRaisesMessage(ValueError, '不合法'):
            ipam_native_ops.create_aggregate({'prefix': '10.0.0.0/99', 'rir_id': 'rir-1'})
        with mock.patch(
            f'{SERVICE}.create_aggregate',
            return_value={'id': 'agg-1', 'prefix': '192.0.2.0/24', 'ip_version': 4,
                          'rir_id': 'rir-1', 'child_prefix_count': 0},
        ) as engine:
            payload = ipam_native_ops.create_aggregate(
                {'prefix': '192.0.2.7/24', 'rir_id': 'rir-1'},
            )
        self.assertEqual(engine.call_args.kwargs['prefix'], '192.0.2.0/24')
        self.assertEqual(payload['ip_version'], 4)

    def test_aggregate_overlap_maps_to_conflict(self):
        with mock.patch(
            f'{SERVICE}.create_aggregate',
            side_effect=ValueError('Aggregate 192.0.2.0/24 overlaps existing Aggregate 192.0.0.0/16'),
        ):
            with self.assertRaises(FileExistsError):
                ipam_native_ops.create_aggregate(
                    {'prefix': '192.0.2.0/24', 'rir_id': 'rir-1'},
                )

    def test_asn_validation(self):
        with self.assertRaisesMessage(ValueError, '1-4294967295'):
            ipam_native_ops.create_asn({'asn': 0, 'rir_id': 'rir-1'})
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            ipam_native_ops.create_asn({'asn': 'x', 'rir_id': 'rir-1'})
        with mock.patch(
            f'{SERVICE}.create_asn',
            return_value={'id': 'asn-1', 'asn': 65001, 'rir_id': 'rir-1',
                          'site_id': None, 'rir_name': 'RFC1918'},
        ):
            payload = ipam_native_ops.create_asn({'asn': '65001', 'rir_id': 'rir-1'})
        self.assertEqual(payload['asn'], 65001)
        self.assertIsNone(payload['site_id'])

    def test_duplicate_asn_maps_to_conflict(self):
        with mock.patch(
            f'{SERVICE}.create_asn', side_effect=ValueError('ASN 65001 already exists'),
        ):
            with self.assertRaises(FileExistsError):
                ipam_native_ops.create_asn({'asn': 65001, 'rir_id': 'rir-1'})

    def test_list_filters_forwarded(self):
        with mock.patch(
            f'{SERVICE}.list_asns', return_value=[],
        ) as engine:
            ipam_native_ops.list_asns(rir_id='rir-1')
        self.assertEqual(engine.call_args.kwargs['rir_id'], 'rir-1')


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(reverse('netops-ipam-vlan-group-list'), '/api/netops/ipam-vlan-groups/')
        self.assertEqual(
            reverse('netops-ipam-vlan-group-assign'), '/api/netops/ipam-vlan-groups/assign/',
        )
        self.assertEqual(
            reverse('netops-ipam-route-target-list'), '/api/netops/ipam-route-targets/',
        )
        self.assertEqual(
            reverse('netops-ipam-route-target-vrf-targets'),
            '/api/netops/ipam-route-targets/vrf-targets/',
        )
        self.assertEqual(reverse('netops-ipam-rir-list'), '/api/netops/ipam-rirs/')
        self.assertEqual(
            reverse('netops-ipam-aggregate-list'), '/api/netops/ipam-aggregates/',
        )
        self.assertEqual(reverse('netops-ipam-asn-list'), '/api/netops/ipam-asns/')

    def test_permissions_registered(self):
        self.assertEqual(VlanGroupViewSet.rbac_permissions['create'], 'netops.ipam.manage')
        self.assertEqual(RouteTargetViewSet.rbac_permissions['vrf_targets'], 'netops.ipam.view')
        self.assertEqual(RirViewSet.rbac_permissions['list'], 'netops.ipam.view')
        self.assertEqual(AggregateViewSet.rbac_permissions['destroy'], 'netops.ipam.manage')
        self.assertEqual(AsnViewSet.rbac_permissions['list'], 'netops.ipam.view')


class ViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_vlan_group_create_mirrors(self):
        view = VlanGroupViewSet()
        view.request = self._request(data={'name': '生产'})
        with mock.patch.object(
            ipam_native_ops, 'create_vlan_group', return_value={'id': 'g1', 'name': '生产'},
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.create(view.request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.vlan_group.create')

    def test_vlan_group_assign_mirrors(self):
        view = VlanGroupViewSet()
        view.request = self._request(data={'vlan_id': 'v1', 'vlan_group_id': 'g1'})
        with mock.patch.object(
            ipam_native_ops, 'assign_vlan_group',
            return_value={'id': 'v1', 'vlan_id': 100, 'vlan_group_id': 'g1'},
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.assign(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.vlan_group.assign')

    def test_vrf_targets_put_mirrors(self):
        view = RouteTargetViewSet()
        view.request = SimpleNamespace(
            data={'vrf_id': 'vrf-1', 'import_target_ids': ['rt1'], 'export_target_ids': []},
            query_params={},
            method='PUT',
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )
        with mock.patch.object(
            ipam_native_ops, 'set_vrf_route_targets',
            return_value={'vrf_id': 'vrf-1', 'vrf_name': 'core',
                          'import_targets': [], 'export_targets': []},
        ) as setter, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.vrf_targets(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(setter.call_args.args[0], 'vrf-1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.vrf_route_targets.update')

    def test_vrf_targets_get_forwards_vrf_id(self):
        view = RouteTargetViewSet()
        view.request = SimpleNamespace(
            data={}, query_params={'vrf_id': 'vrf-2'}, method='GET',
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )
        with mock.patch.object(
            ipam_native_ops, 'get_vrf_route_targets',
            return_value={'vrf_id': 'vrf-2', 'vrf_name': 'edge',
                          'import_targets': [], 'export_targets': []},
        ) as getter:
            response = view.vrf_targets(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(getter.call_args.args[0], 'vrf-2')

    def test_create_translates_validation_error(self):
        view = AsnViewSet()
        view.request = self._request(data={'asn': 0, 'rir_id': 'rir-1'})
        with self.assertRaises(ValidationError):
            view.create(view.request)

    def test_destroy_returns_204(self):
        view = RirViewSet()
        view.request = self._request()
        with mock.patch.object(
            ipam_native_ops, 'delete_rir', return_value={'deleted': True, 'id': 'rir-1'},
        ), mock.patch.object(network_views, 'mirror_event'):
            response = view.destroy(view.request, pk='rir-1')
        self.assertEqual(response.status_code, 204)
