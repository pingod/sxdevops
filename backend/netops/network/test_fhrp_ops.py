"""FHRP/Anycast 冗余组：参数校验、租户/地址空间校验、路由与视图单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import fhrp_ops, views as network_views
from netops.network.views import FhrpGroupViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}

SCOPE = {
    'security_tenant_id': 'tenant-default',
    'address_space_id': 'space-1',
    '_address_space_tenant_id': 'tenant-default',
}


def _group(**overrides):
    group = {
        'id': 'g1',
        'security_tenant_id': 'tenant-default',
        'address_space_id': 'space-1',
        'address_space_name': 'Global',
        'group_type': 'fhrp',
        'protocol': 'vrrp',
        'group_id': '10',
        'address_family': 4,
        'display_name': '核心冗余网关',
        'status': 'active',
        'revision': 3,
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'members': [
            {
                'id': 'm1', 'group_id': 'g1', 'device_id': 'd1',
                'device_name': 'core-1', 'interface_id': 'i1',
                'interface_name': 'Vlan10', 'normalized_interface_name': 'vlan10',
                'role': 'master', 'priority': 120, 'status': 'active',
                'revision': 1, 'created_at': '2026-01-01T00:00:00+00:00',
                'updated_at': '2026-01-01T00:00:00+00:00',
                '_member_tenant_id': 'tenant-default', '_site_id': 's1',
            },
        ],
        'vips': [
            {
                'vip_id': 'vip-1', 'address': '10.0.0.1/24', 'vip_type': 'fhrp',
                'status': 'active', 'address_space_id': 'space-1',
                'tenant_id': 'tenant-default', 'prefix_id': 'p1',
                'revision': 2, 'linked_at': '2026-01-03T00:00:00+00:00',
                '_relation_id': 'r1', '_site_id': 's1',
            },
        ],
    }
    group.update(overrides)
    return group


class _FakeService:
    def __init__(self, *, group=None, scope=None, group_scope=None, device_scope=None,
                 vip_scope=None, result=None):
        self.group = group if group is not None else _group()
        self.scope = scope if scope is not None else dict(SCOPE)
        self.group_scope = group_scope if group_scope is not None else dict(SCOPE)
        self.device_scope = device_scope
        self.vip_scope = vip_scope
        self.result = result
        self.calls = []

    def get_fhrp_group_scope(self, group_id):
        self.calls.append(('get_fhrp_group_scope', (group_id,), {}))
        return self.group_scope

    def get_fhrp_device_scope(self, device_id):
        self.calls.append(('get_fhrp_device_scope', (device_id,), {}))
        return self.device_scope

    def get_fhrp_vip_scope(self, vip_id):
        self.calls.append(('get_fhrp_vip_scope', (vip_id,), {}))
        return self.vip_scope

    def list_fhrp_groups(self, **kwargs):
        self.calls.append(('list_fhrp_groups', (), kwargs))
        return {'items': [self.group], 'total': 1, 'page': 1,
                'page_size': 20, 'total_pages': 1}

    def get_fhrp_group(self, group_id):
        self.calls.append(('get_fhrp_group', (group_id,), {}))
        return self.group

    def create_fhrp_group(self, **kwargs):
        self.calls.append(('create_fhrp_group', (), kwargs))
        return self.group

    def update_fhrp_group(self, group_id, **kwargs):
        self.calls.append(('update_fhrp_group', (group_id,), kwargs))
        return self.result if self.result is not None else self.group

    def delete_fhrp_group(self, group_id, **kwargs):
        self.calls.append(('delete_fhrp_group', (group_id,), kwargs))
        return self.result if self.result is not None else {'ok': True, 'id': group_id, 'revision': 3}

    def add_fhrp_group_member(self, group_id, **kwargs):
        self.calls.append(('add_fhrp_group_member', (group_id,), kwargs))
        return self.result if self.result is not None else {
            'id': 'm2', 'group_id': group_id, 'device_id': kwargs['device_id'],
            'device_name': 'core-2', 'interface_name': kwargs['interface_name'],
            'status': 'active', 'group_revision': 4,
        }

    def remove_fhrp_group_member(self, group_id, member_id, **kwargs):
        self.calls.append(('remove_fhrp_group_member', (group_id, member_id), kwargs))
        return self.result if self.result is not None else {
            'ok': True, 'id': member_id, 'group_id': group_id, 'group_revision': 4,
        }

    def attach_fhrp_group_vip(self, group_id, **kwargs):
        self.calls.append(('attach_fhrp_group_vip', (group_id,), kwargs))
        return self.result if self.result is not None else {
            'id': 'r2', 'group_id': group_id, 'vip_id': kwargs['vip_id'],
            'address': '10.0.0.1', 'vip_type': 'fhrp', 'group_revision': 4,
        }

    def detach_fhrp_group_vip(self, group_id, vip_id, **kwargs):
        self.calls.append(('detach_fhrp_group_vip', (group_id, vip_id), kwargs))
        return self.result if self.result is not None else {
            'ok': True, 'group_id': group_id, 'vip_id': vip_id, 'group_revision': 4,
        }


class FhrpListTests(SimpleTestCase):
    def test_list_defaults_tenant_and_strips_private_fields(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            payload = fhrp_ops.list_groups(q=' core ', page=1, page_size=20)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'g1')
        self.assertNotIn('members', payload['items'][0])
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['security_tenant_id'], 'tenant-default')
        self.assertEqual(kwargs['q'], 'core')

    def test_page_size_is_capped(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            fhrp_ops.list_groups(page_size=1000)
        self.assertEqual(fake.calls[0][2]['page_size'], 100)


class FhrpDetailTests(SimpleTestCase):
    def test_detail_returns_members_and_vips_without_private_fields(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            payload = fhrp_ops.get_group('g1')
        self.assertEqual(payload['members'][0]['device_name'], 'core-1')
        self.assertEqual(payload['vips'][0]['vip_id'], 'vip-1')
        self.assertNotIn('_member_tenant_id', payload['members'][0])
        self.assertNotIn('_relation_id', payload['vips'][0])

    def test_missing_group_raises_lookup_error(self):
        fake = _FakeService(group=None)
        fake.group_scope = None
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '冗余组不存在'):
                fhrp_ops.get_group('missing')


class FhrpWriteTests(SimpleTestCase):
    def test_create_validates_protocol_combination(self):
        with self.assertRaisesMessage(ValueError, 'FHRP 组必须使用 HSRP 或 VRRP 协议'):
            fhrp_ops.create_group({
                'address_space_id': 'space-1', 'group_type': 'fhrp',
                'protocol': 'anycast', 'group_id': '10', 'address_family': 4,
            }, 'tester', USER)

    def test_create_passes_audit_and_normalizes_fields(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            payload = fhrp_ops.create_group({
                'address_space_id': ' space-1 ', 'group_type': 'FHRP',
                'protocol': 'VRRP', 'group_id': ' 10 ', 'address_family': '4',
                'display_name': ' 核心冗余网关 ',
            }, 'tester', USER)
        self.assertEqual(payload['id'], 'g1')
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['address_space_id'], 'space-1')
        self.assertEqual(kwargs['group_type'], 'fhrp')
        self.assertEqual(kwargs['protocol'], 'vrrp')
        self.assertEqual(kwargs['display_name'], '核心冗余网关')
        self.assertEqual(
            kwargs['audit_context'],
            {'actor_username': 'tester', 'actor_role': 'Operator'},
        )

    def test_update_requires_revision_and_maps_stale_conflict(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, 'expected_revision'):
                fhrp_ops.update_group('g1', {'display_name': 'x'}, 'tester', USER)
        fake = _FakeService()
        fake.update_fhrp_group = mock.Mock(
            side_effect=ValueError('FHRP group revision is stale; refresh and retry'),
        )
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '已被其他操作修改'):
                fhrp_ops.update_group(
                    'g1', {'expected_revision': 2, 'display_name': 'x'}, 'tester', USER,
                )

    def test_update_uses_group_scope_tenant(self):
        fake = _FakeService()
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            fhrp_ops.update_group(
                'g1', {'expected_revision': 3, 'display_name': '新名称'}, 'tester', USER,
            )
        kwargs = [call for call in fake.calls if call[0] == 'update_fhrp_group'][0][2]
        self.assertEqual(kwargs['security_tenant_id'], 'tenant-default')
        self.assertEqual(kwargs['display_name'], '新名称')
        self.assertEqual(kwargs['expected_revision'], 3)

    def test_delete_requires_positive_revision(self):
        with self.assertRaisesMessage(ValueError, '大于等于 1'):
            fhrp_ops.delete_group('g1', 0, 'tester', USER)

    def test_delete_maps_reference_conflict(self):
        fake = _FakeService()
        fake.delete_fhrp_group = mock.Mock(
            side_effect=ValueError('Cannot delete an FHRP group while members or VIP links remain'),
        )
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '需先移除'):
                fhrp_ops.delete_group('g1', 3, 'tester', USER)


class FhrpMemberTests(SimpleTestCase):
    def test_add_member_requires_device_in_same_tenant(self):
        fake = _FakeService(device_scope={'tenant_id': 'other-tenant', 'site_id': 's1'})
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '不属于该安全租户'):
                fhrp_ops.add_member(
                    'g1',
                    {'expected_revision': 3, 'device_id': 'd1', 'interface_name': 'Vlan10'},
                    'tester', USER,
                )

    def test_add_member_validates_priority_and_passes_fields(self):
        fake = _FakeService(device_scope={'tenant_id': 'tenant-default', 'site_id': 's1'})
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, '优先级必须在 0 到 255 之间'):
                fhrp_ops.add_member(
                    'g1',
                    {'expected_revision': 3, 'device_id': 'd1',
                     'interface_name': 'Vlan10', 'priority': 300},
                    'tester', USER,
                )
            payload = fhrp_ops.add_member(
                'g1',
                {'expected_revision': 3, 'device_id': 'd1',
                 'interface_name': 'Vlan10', 'priority': '120', 'role': ' master '},
                'tester', USER,
            )
        self.assertEqual(payload['id'], 'm2')
        kwargs = [call for call in fake.calls if call[0] == 'add_fhrp_group_member'][0][2]
        self.assertEqual(kwargs['priority'], 120)
        self.assertEqual(kwargs['role'], 'master')
        self.assertEqual(kwargs['security_tenant_id'], 'tenant-default')

    def test_remove_member_returns_404_when_missing(self):
        fake = _FakeService(result=None)
        fake.remove_fhrp_group_member = mock.Mock(return_value=None)
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '冗余组成员不存在'):
                fhrp_ops.remove_member('g1', 'm1', 3, 'tester', USER)


class FhrpVipTests(SimpleTestCase):
    def test_attach_vip_requires_same_address_space(self):
        fake = _FakeService(vip_scope={
            'tenant_id': 'tenant-default', 'address_space_id': 'space-2',
            'site_id': 's1',
        })
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '同一地址空间'):
                fhrp_ops.attach_vip(
                    'g1', {'expected_revision': 3, 'vip_id': 'vip-1'}, 'tester', USER,
                )

    def test_attach_vip_requires_same_tenant(self):
        fake = _FakeService(vip_scope={
            'tenant_id': 'other-tenant', 'address_space_id': 'space-1',
        })
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '不属于该安全租户'):
                fhrp_ops.attach_vip(
                    'g1', {'expected_revision': 3, 'vip_id': 'vip-1'}, 'tester', USER,
                )

    def test_attach_vip_passes_revision(self):
        fake = _FakeService(vip_scope={
            'tenant_id': 'tenant-default', 'address_space_id': 'space-1',
            'site_id': 's1',
        })
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            payload = fhrp_ops.attach_vip(
                'g1', {'expected_revision': 3, 'vip_id': 'vip-1'}, 'tester', USER,
            )
        self.assertEqual(payload['vip_id'], 'vip-1')
        kwargs = [call for call in fake.calls if call[0] == 'attach_fhrp_group_vip'][0][2]
        self.assertEqual(kwargs['expected_revision'], 3)

    def test_vip_candidates_filters_address_space_and_status(self):
        fake = _FakeService()
        rows = [
            {'id': 'vip-1', 'address': '10.0.0.1', 'vip_type': 'fhrp',
             'status': 'active', 'address_space_id': 'space-1'},
            {'id': 'vip-2', 'address': '10.1.0.1', 'vip_type': 'fhrp',
             'status': 'active', 'address_space_id': 'space-2'},
            {'id': 'vip-3', 'address': '10.0.0.3', 'vip_type': 'fhrp',
             'status': 'released', 'address_space_id': 'space-1'},
        ]
        with mock.patch.object(fhrp_ops, '_service', return_value=fake), mock.patch(
            'netops.engine.services.ipam_service.list_vips', return_value=rows,
        ) as list_vips:
            payload = fhrp_ops.vip_candidates('g1', ' 10.0 ')
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'vip-1')
        self.assertFalse(payload['truncated'])
        self.assertEqual(list_vips.call_args.kwargs['q'], '10.0')

    def test_detach_vip_returns_404_when_missing(self):
        fake = _FakeService(result=None)
        fake.detach_fhrp_group_vip = mock.Mock(return_value=None)
        with mock.patch.object(fhrp_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '关联不存在'):
                fhrp_ops.detach_vip('g1', 'vip-1', 3, 'tester', USER)


class FhrpRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-list'),
            '/api/netops/ipam-fhrp-groups/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-detail', args=['g1']),
            '/api/netops/ipam-fhrp-groups/g1/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-add-member', args=['g1']),
            '/api/netops/ipam-fhrp-groups/g1/members/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-remove-member', args=['g1', 'm1']),
            '/api/netops/ipam-fhrp-groups/g1/members/m1/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-vip-candidates', args=['g1']),
            '/api/netops/ipam-fhrp-groups/g1/vip-candidates/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-attach-vip', args=['g1']),
            '/api/netops/ipam-fhrp-groups/g1/vips/',
        )
        self.assertEqual(
            reverse('netops-ipam-fhrp-group-detach-vip', args=['g1', 'vip-1']),
            '/api/netops/ipam-fhrp-groups/g1/vips/vip-1/',
        )
        match = resolve('/api/netops/ipam-fhrp-groups/g1/members/')
        self.assertIs(match.func.cls, FhrpGroupViewSet)
        self.assertEqual(match.func.actions, {'post': 'add_member'})

    def test_permissions(self):
        for action in FhrpGroupViewSet.rbac_permissions:
            expected = (
                'netops.ipam.view'
                if action in {'list', 'retrieve', 'vip_candidates'}
                else 'netops.ipam.manage'
            )
            self.assertEqual(FhrpGroupViewSet.rbac_permissions[action], expected)


class FhrpViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_list_reads_filters(self):
        payload = {'items': [], 'total': 0, 'page': 2, 'page_size': 10,
                   'total_pages': 1}
        with mock.patch.object(
            network_views.fhrp_ops, 'list_groups', return_value=payload,
        ) as list_groups:
            response = FhrpGroupViewSet().list(
                self._request(params={'page': '2', 'page_size': '10',
                                      'q': 'core', 'address_space_id': 'space-1'}),
            )
        self.assertEqual(response.data, payload)
        kwargs = list_groups.call_args.kwargs
        self.assertEqual(kwargs['q'], 'core')
        self.assertEqual(kwargs['address_space_id'], 'space-1')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 10)

    def test_create_mirrors_event(self):
        payload = _group()
        with mock.patch.object(
            network_views.fhrp_ops, 'create_group', return_value=payload,
        ) as create, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            view = FhrpGroupViewSet()
            view.request = self._request()
            response = view.create(self._request({'address_space_id': 'space-1'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'g1')
        self.assertEqual(create.call_args.args[0]['address_space_id'], 'space-1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.fhrp.create')

    def test_delete_reads_revision_from_query(self):
        payload = {'ok': True, 'id': 'g1', 'revision': 3}
        with mock.patch.object(
            network_views.fhrp_ops, 'delete_group', return_value=payload,
        ) as delete, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event'):
            view = FhrpGroupViewSet()
            view.request = self._request()
            response = view.destroy(
                self._request(params={'expected_revision': '3'}), pk='g1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(delete.call_args.args[0], 'g1')
        self.assertEqual(delete.call_args.args[1], '3')

    def test_add_member_mirrors_member_metadata(self):
        payload = {'id': 'm2', 'group_id': 'g1', 'device_id': 'd1',
                   'interface_name': 'Vlan10'}
        with mock.patch.object(
            network_views.fhrp_ops, 'add_member', return_value=payload,
        ) as add, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            view = FhrpGroupViewSet()
            view.request = self._request()
            response = view.add_member(
                self._request({'expected_revision': 3, 'device_id': 'd1',
                               'interface_name': 'Vlan10'}), pk='g1',
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(add.call_args.args[0], 'g1')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.ipam.fhrp.member.add',
        )

    def test_view_translates_validation_errors(self):
        with mock.patch.object(
            network_views.fhrp_ops, 'attach_vip',
            side_effect=ValueError('expected_revision 必须是整数。'),
        ):
            view = FhrpGroupViewSet()
            view.request = self._request()
            with mock.patch(
                'netops.core.views.netops_user_dict', return_value=USER,
            ):
                with self.assertRaisesMessage(ValidationError, 'expected_revision'):
                    view.attach_vip(
                        self._request({'vip_id': 'vip-1'}), pk='g1',
                    )