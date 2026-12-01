"""虚拟 IP：参数校验、错误收敛、路由与视图单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import views as network_views, vip_ops
from netops.network.views import VipViewSet

USER = {
    'id': 'sx-tester',
    'username': 'netops-tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


def _vip(**overrides):
    vip = {
        'id': 'vip-1',
        'address': '10.0.0.100',
        'vip_type': 'fhrp',
        'prefix_id': 'p1',
        'prefix_cidr': '10.0.0.0/24',
        'prefix_name': '业务网段',
        'address_space_id': 'space-1',
        'address_space_name': 'Global',
        'device_id': 'd1',
        'device_name': 'core-1',
        'backup_device_id': 'd2',
        'backup_device_name': 'core-2',
        'interface_name': 'Vlan10',
        'description': '核心冗余网关',
        'real_servers': 'rs-1',
        'status': 'active',
        'revision': 2,
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'scope_pending': False,
        'tenant_name': '默认租户',
        'address_inet': '10.0.0.100',
    }
    vip.update(overrides)
    return vip


class _FakeService:
    def __init__(self, *, rows=None, created=None, updated=None, deleted=None):
        self.rows = rows if rows is not None else [_vip()]
        self.created = created if created is not None else _vip()
        self.updated = True if updated is None else updated
        self.deleted = True if deleted is None else deleted
        self.calls = []

    def list_vips(self, **kwargs):
        self.calls.append(('list_vips', (), kwargs))
        return {
            'items': self.rows, 'total': len(self.rows), 'page': 1,
            'page_size': 20, 'total_pages': 1,
        }

    def create_vip(self, **kwargs):
        self.calls.append(('create_vip', (), kwargs))
        return self.created

    def update_vip(self, vip_id, **kwargs):
        self.calls.append(('update_vip', (vip_id,), kwargs))
        return self.updated

    def delete_vip(self, vip_id, **kwargs):
        self.calls.append(('delete_vip', (vip_id,), kwargs))
        return self.deleted


class VipListTests(SimpleTestCase):
    def test_list_sanitizes_and_caps_page_size(self):
        fake = _FakeService()
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            payload = vip_ops.list_vips(q=' 10.0 ', page_size=500)
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['address'], '10.0.0.100')
        self.assertEqual(item['device_name'], 'core-1')
        self.assertNotIn('tenant_name', item)
        self.assertNotIn('address_inet', item)
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['q'], '10.0')
        self.assertEqual(kwargs['page_size'], vip_ops.MAX_PAGE_SIZE)

    def test_list_normalizes_non_dict_rows(self):
        fake = _FakeService(rows=['bad', _vip()])
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            payload = vip_ops.list_vips()
        self.assertEqual(len(payload['items']), 1)


class VipCreateTests(SimpleTestCase):
    def test_create_rejects_cidr_and_bad_address(self):
        with self.assertRaisesMessage(ValueError, '不能带掩码'):
            vip_ops.create_vip(
                {'address': '10.0.0.100/24', 'vip_type': 'fhrp', 'prefix_id': 'p1'},
                'tester', USER,
            )
        with self.assertRaisesMessage(ValueError, '不合法'):
            vip_ops.create_vip(
                {'address': 'not-an-ip', 'vip_type': 'fhrp', 'prefix_id': 'p1'},
                'tester', USER,
            )

    def test_create_requires_prefix_type_and_known_devices(self):
        with mock.patch('netops.network.vip_ops._device_exists', return_value=True):
            with self.assertRaisesMessage(ValueError, '前缀不能为空'):
                vip_ops.create_vip(
                    {'address': '10.0.0.100', 'vip_type': 'fhrp'}, 'tester', USER,
                )
            with self.assertRaisesMessage(ValueError, '虚拟 IP 类型不能为空'):
                vip_ops.create_vip(
                    {'address': '10.0.0.100', 'prefix_id': 'p1'}, 'tester', USER,
                )
        with mock.patch('netops.network.vip_ops._device_exists', return_value=False):
            with self.assertRaisesMessage(LookupError, '主用设备不存在'):
                vip_ops.create_vip(
                    {'address': '10.0.0.100', 'vip_type': 'fhrp',
                     'prefix_id': 'p1', 'device_id': 'missing'},
                    'tester', USER,
                )

    def test_create_rejects_same_primary_and_backup(self):
        with mock.patch('netops.network.vip_ops._device_exists', return_value=True):
            with self.assertRaisesMessage(ValueError, '主用与备用设备不能相同'):
                vip_ops.create_vip(
                    {'address': '10.0.0.100', 'vip_type': 'fhrp', 'prefix_id': 'p1',
                     'device_id': 'd1', 'backup_device_id': 'D1'},
                    'tester', USER,
                )

    def test_create_passes_normalized_fields_and_audit(self):
        fake = _FakeService()
        with mock.patch.object(vip_ops, '_service', return_value=fake), mock.patch(
            'netops.network.vip_ops._device_exists', return_value=True,
        ):
            payload = vip_ops.create_vip({
                'address': ' 10.0.0.100 ', 'vip_type': ' fhrp ', 'prefix_id': ' p1 ',
                'device_id': 'd1', 'backup_device_id': 'd2',
                'interface_name': ' Vlan10 ', 'description': ' 核心 ',
                'real_servers': ' rs-1 ', 'status': 'DISABLED',
            }, 'tester', USER)
        self.assertEqual(payload['id'], 'vip-1')
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['address'], '10.0.0.100')
        self.assertEqual(kwargs['vip_type'], 'fhrp')
        self.assertEqual(kwargs['prefix_id'], 'p1')
        self.assertEqual(kwargs['status'], 'disabled')
        self.assertEqual(kwargs['interface_name'], 'Vlan10')
        self.assertIsNone(kwargs['idempotency_key'])
        self.assertEqual(
            kwargs['audit_context'],
            {'actor_username': 'tester', 'actor_role': 'Operator'},
        )

    def test_create_rejects_unknown_status(self):
        with self.assertRaisesMessage(ValueError, '状态只接受'):
            vip_ops.create_vip(
                {'address': '10.0.0.100', 'vip_type': 'fhrp', 'prefix_id': 'p1',
                 'status': 'reserved'},
                'tester', USER,
            )

    def test_create_maps_conflict_to_file_exists(self):
        fake = _FakeService()
        fake.create_vip = mock.Mock(
            side_effect=ValueError('VIP address conflicts with an existing address'),
        )
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '冲突'):
                vip_ops.create_vip(
                    {'address': '10.0.0.100', 'vip_type': 'fhrp', 'prefix_id': 'p1'},
                    'tester', USER,
                )


class VipUpdateTests(SimpleTestCase):
    def test_update_requires_revision_and_fields(self):
        with self.assertRaisesMessage(ValueError, 'expected_revision'):
            vip_ops.update_vip('vip-1', {'description': 'x'}, 'tester', USER)
        with self.assertRaisesMessage(ValueError, '至少提供一个'):
            vip_ops.update_vip(
                'vip-1', {'expected_revision': 2}, 'tester', USER,
            )

    def test_update_passes_only_provided_fields(self):
        fake = _FakeService()
        with mock.patch.object(vip_ops, '_service', return_value=fake), mock.patch(
            'netops.network.vip_ops._device_exists', return_value=True,
        ):
            payload = vip_ops.update_vip(
                'vip-1',
                {'expected_revision': 2, 'description': ' 新描述 ',
                 'device_id': 'd2', 'backup_device_id': 'd3',
                 'status': 'active'},
                'tester', USER,
            )
        self.assertTrue(payload['ok'])
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['expected_revision'], 2)
        self.assertEqual(kwargs['description'], '新描述')
        self.assertEqual(kwargs['device_id'], 'd2')
        self.assertEqual(kwargs['backup_device_id'], 'd3')
        self.assertNotIn('address', kwargs)

    def test_update_checks_merged_device_pair(self):
        fake = _FakeService()
        with mock.patch.object(vip_ops, '_service', return_value=fake), mock.patch(
            'netops.network.vip_ops._device_exists', return_value=True,
        ):
            with self.assertRaisesMessage(ValueError, '主用与备用设备不能相同'):
                vip_ops.update_vip(
                    'vip-1',
                    {'expected_revision': 2, 'device_id': 'd2', 'backup_device_id': 'd2'},
                    'tester', USER,
                )

    def test_update_maps_stale_revision_to_conflict(self):
        fake = _FakeService()
        fake.update_vip = mock.Mock(
            side_effect=ValueError('VIP revision is stale; refresh and retry'),
        )
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '刷新后重试'):
                vip_ops.update_vip(
                    'vip-1', {'expected_revision': 1, 'description': 'x'}, 'tester', USER,
                )

    def test_update_missing_vip_raises_lookup(self):
        fake = _FakeService(updated=False)
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '不存在'):
                vip_ops.update_vip(
                    'vip-1', {'expected_revision': 2, 'description': 'x'}, 'tester', USER,
                )


class VipDeleteTests(SimpleTestCase):
    def test_delete_requires_positive_revision(self):
        with self.assertRaisesMessage(ValueError, '必须是整数'):
            vip_ops.delete_vip('vip-1', None, 'tester', USER)
        with self.assertRaisesMessage(ValueError, '大于等于 1'):
            vip_ops.delete_vip('vip-1', 0, 'tester', USER)

    def test_delete_passes_revision(self):
        fake = _FakeService()
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            payload = vip_ops.delete_vip('vip-1', '2', 'tester', USER)
        self.assertTrue(payload['ok'])
        self.assertEqual(fake.calls[0][1], ('vip-1',))
        self.assertEqual(fake.calls[0][2]['expected_revision'], 2)

    def test_delete_maps_fhrp_reference_to_conflict(self):
        fake = _FakeService()
        fake.delete_vip = mock.Mock(
            side_effect=ValueError(
                'Cannot delete a VIP while it is linked to an FHRP or Anycast group; '
                'detach it first'
            ),
        )
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '解绑'):
                vip_ops.delete_vip('vip-1', 2, 'tester', USER)

    def test_delete_missing_vip_raises_lookup(self):
        fake = _FakeService(deleted=False)
        with mock.patch.object(vip_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '不存在'):
                vip_ops.delete_vip('vip-1', 2, 'tester', USER)


class VipRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-ipam-vip-list'), '/api/netops/ipam-vips/',
        )
        self.assertEqual(
            reverse('netops-ipam-vip-detail', args=['vip-1']),
            '/api/netops/ipam-vips/vip-1/',
        )
        match = resolve('/api/netops/ipam-vips/vip-1/')
        self.assertIs(match.func.cls, VipViewSet)

    def test_permissions(self):
        self.assertEqual(VipViewSet.rbac_permissions['list'], 'netops.ipam.view')
        for action in ('create', 'update', 'partial_update', 'destroy'):
            self.assertEqual(
                VipViewSet.rbac_permissions[action], 'netops.ipam.manage',
            )


class VipViewTests(SimpleTestCase):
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
            network_views.vip_ops, 'list_vips', return_value=payload,
        ) as list_vips:
            response = VipViewSet().list(
                self._request(params={'page': '2', 'page_size': '10', 'q': '10.0',
                                      'vip_type': 'fhrp', 'status': 'active',
                                      'prefix_id': 'p1'}),
            )
        self.assertEqual(response.data, payload)
        kwargs = list_vips.call_args.kwargs
        self.assertEqual(kwargs['q'], '10.0')
        self.assertEqual(kwargs['vip_type'], 'fhrp')
        self.assertEqual(kwargs['status'], 'active')
        self.assertEqual(kwargs['prefix_id'], 'p1')
        self.assertEqual(kwargs['page'], 2)

    def test_create_mirrors_event(self):
        payload = _vip()
        with mock.patch.object(
            network_views.vip_ops, 'create_vip', return_value=payload,
        ) as create, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            view = VipViewSet()
            view.request = self._request()
            response = view.create(self._request({'address': '10.0.0.100'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'vip-1')
        self.assertEqual(create.call_args.args[0]['address'], '10.0.0.100')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.vip.create')

    def test_update_mirrors_event(self):
        payload = {'ok': True, 'id': 'vip-1'}
        with mock.patch.object(
            network_views.vip_ops, 'update_vip', return_value=payload,
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            view = VipViewSet()
            view.request = self._request()
            response = view.update(
                self._request({'expected_revision': 2, 'description': 'x'}), pk='vip-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.vip.update')

    def test_delete_reads_revision_from_query(self):
        payload = {'ok': True, 'id': 'vip-1'}
        with mock.patch.object(
            network_views.vip_ops, 'delete_vip', return_value=payload,
        ) as delete, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(network_views, 'mirror_event'):
            view = VipViewSet()
            view.request = self._request()
            response = view.destroy(
                self._request(params={'expected_revision': '2'}), pk='vip-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(delete.call_args.args[0], 'vip-1')
        self.assertEqual(delete.call_args.args[1], '2')

    def test_view_translates_validation_errors(self):
        with mock.patch.object(
            network_views.vip_ops, 'create_vip',
            side_effect=ValueError('虚拟 IP 地址不合法。'),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = VipViewSet()
            view.request = self._request()
            with self.assertRaisesMessage(ValidationError, '不合法'):
                view.create(self._request({'address': 'bad'}))