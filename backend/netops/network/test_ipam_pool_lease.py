"""IPAM 地址池与 DHCP 租约适配层、路由与视图的单元测试。

所有引擎函数与数据库连接均为 mock，不访问真实引擎或数据库。
"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_pool_lease_ops, views as network_views
from netops.network.views import LeaseViewSet, PoolViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeConn:
    """最小连接桩：按 SQL 关键字返回预置行。"""

    def __init__(self, *, prefix_rows=None, pool_row=None, lease_row=None, pool_ids=None):
        self.prefix_rows = prefix_rows if prefix_rows is not None else []
        self.pool_row = pool_row
        self.lease_row = lease_row
        self.pool_ids = pool_ids if pool_ids is not None else []
        self.executed = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self

    def fetchall(self):
        last_sql = self.executed[-1][0] if self.executed else ''
        if 'FROM prefixes' in last_sql:
            return list(self.prefix_rows)
        if 'FROM ipam_pools' in last_sql:
            return list(self.pool_ids)
        return []

    def fetchone(self):
        last_sql = self.executed[-1][0] if self.executed else ''
        if 'FROM ipam_dhcp_leases' in last_sql:
            return self.lease_row
        if 'FROM ipam_pools' in last_sql:
            return self.pool_row
        return None

    def commit(self):
        self.commits += 1

    def close(self):
        pass


def _scope(*, tenant_id=None, site_ids=None, device_group_ids=None):
    return SimpleNamespace(
        tenant_id=tenant_id, site_ids=site_ids, device_group_ids=device_group_ids,
    )


def _pool(**overrides):
    row = {
        'id': 'pool-1',
        'name': '办公 DHCP 池',
        'prefix_id': 'prefix-1',
        'prefix': '192.0.2.0/24',
        'address_space_id': 'space-1',
        'address_space_name': '办公网',
        'start_ip': '192.0.2.10',
        'end_ip': '192.0.2.200',
        'description': '测试地址池',
        'status': 'active',
        'management_mode': 'local_static',
        'allocation_allowed': True,
        'mark_populated': False,
        'mark_utilized': False,
        'policy_pending': False,
        'total_ips': 191,
        'used_ips': 20,
        'utilization': 10.47,
        'revision': 3,
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'tenant_id': 'tenant-default',
        'internal_note': '不应返回',
    }
    row.update(overrides)
    return row


def _lease(**overrides):
    row = {
        'id': 'lease-1',
        'address': '192.0.2.30',
        'address_space_id': 'space-1',
        'address_space_name': '办公网',
        'pool_id': 'pool-1',
        'pool_name': '办公 DHCP 池',
        'pool_prefix': '192.0.2.0/24',
        'mac_address': 'aa:bb:cc:dd:ee:ff',
        'hostname': 'host-1',
        'dhcp_server': 'dhcp-1',
        'lease_state': 'active',
        'source_lease_state': 'active',
        'effective_state': 'active',
        'is_expired': False,
        'scope_status': 'resolved',
        'scope_pending': False,
        'blocks_local_allocation': False,
        'lease_start': '2026-01-01T00:00:00+00:00',
        'lease_end': '2026-01-02T00:00:00+00:00',
        'revision': 2,
        'created_at': '2026-01-01T00:00:00+00:00',
        'updated_at': '2026-01-02T00:00:00+00:00',
        'tenant_id': 'tenant-default',
    }
    row.update(overrides)
    return row


class _FakeService:
    def __init__(self, **overrides):
        self.pool_rows = overrides.get('pool_rows', [_pool()])
        self.lease_rows = overrides.get('lease_rows', [_lease()])
        self.created_pool = overrides.get('created_pool', _pool())
        self.created_lease = overrides.get('created_lease', _lease())
        self.updated = overrides.get('updated', True)
        self.deleted = overrides.get('deleted', True)
        self.conflicts = overrides.get('conflicts', {
            'ip_conflicts': [
                {'address_space_id': 'space-1', 'address': '192.0.2.30',
                 'subnets': '192.0.2.0/24', 'cnt': 2},
            ],
            'mac_conflicts': [
                {'address_space_id': 'space-1', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                 'addresses': '192.0.2.30, 192.0.2.31',
                 'subnets': '192.0.2.0/24', 'cnt': 2},
            ],
            'total_conflicts': 2,
        })
        self.calls = []

    def list_pools(self, **kwargs):
        self.calls.append(('list_pools', (), kwargs))
        return {'items': self.pool_rows, 'total': len(self.pool_rows), 'page': 1,
                'page_size': 20, 'total_pages': 1}

    def create_pool(self, **kwargs):
        self.calls.append(('create_pool', (), kwargs))
        return self.created_pool

    def update_pool(self, pool_id, **kwargs):
        self.calls.append(('update_pool', (pool_id,), kwargs))
        return self.updated

    def delete_pool(self, pool_id, **kwargs):
        self.calls.append(('delete_pool', (pool_id,), kwargs))
        return self.deleted

    def list_leases(self, **kwargs):
        self.calls.append(('list_leases', (), kwargs))
        return {'items': self.lease_rows, 'total': len(self.lease_rows), 'page': 1,
                'page_size': 20, 'total_pages': 1}

    def create_lease(self, **kwargs):
        self.calls.append(('create_lease', (), kwargs))
        return self.created_lease

    def update_lease(self, lease_id, **kwargs):
        self.calls.append(('update_lease', (lease_id,), kwargs))
        return self.updated

    def delete_lease(self, lease_id, **kwargs):
        self.calls.append(('delete_lease', (lease_id,), kwargs))
        return self.deleted

    def detect_conflicts(self, allowed_prefix_ids=None):
        self.calls.append(('detect_conflicts', (allowed_prefix_ids,), {}))
        return self.conflicts


def _patch_scope(scope):
    return mock.patch(
        'netops.engine.services.rack_scope_service.allowed_resource_scope',
        return_value=scope,
    )


class VisibilityTests(SimpleTestCase):
    def test_unrestricted_scope_returns_none(self):
        conn = FakeConn()
        with _patch_scope(_scope()):
            self.assertIsNone(ipam_pool_lease_ops.resolve_visible_prefix_ids(conn, USER))

    def test_site_scope_returns_prefix_ids(self):
        conn = FakeConn(prefix_rows=[{'id': 'prefix-1'}, {'id': 'prefix-2'}])
        with _patch_scope(_scope(site_ids=('site-1',))):
            visible = ipam_pool_lease_ops.resolve_visible_prefix_ids(conn, USER)
        self.assertEqual(visible, ['prefix-1', 'prefix-2'])
        self.assertIn('p.site_id', conn.executed[-1][0])

    def test_device_group_only_scope_fails_closed(self):
        conn = FakeConn()
        with _patch_scope(_scope(device_group_ids=('group-1',))):
            self.assertEqual(ipam_pool_lease_ops.resolve_visible_prefix_ids(conn, USER), [])

    def test_no_grants_fails_closed(self):
        conn = FakeConn()
        with _patch_scope(_scope(site_ids=(), device_group_ids=())):
            self.assertEqual(ipam_pool_lease_ops.resolve_visible_prefix_ids(conn, USER), [])


class PoolListTests(SimpleTestCase):
    def test_list_passes_scope_and_sanitizes_rows(self):
        fake = _FakeService()
        conn = FakeConn()
        with _patch_scope(_scope(site_ids=('site-1',))), mock.patch.object(
            ipam_pool_lease_ops, '_service', return_value=fake,
        ), mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ):
            payload = ipam_pool_lease_ops.list_pools(
                conn, USER, q=' 办公 ', status='active', prefix_id=' prefix-1 ',
                page=2, page_size=500,
            )
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['name'], '办公 DHCP 池')
        self.assertEqual(item['utilization'], 10.5)
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('internal_note', item)
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['q'], '办公')
        self.assertEqual(kwargs['status'], 'active')
        self.assertEqual(kwargs['prefix_id'], 'prefix-1')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], ipam_pool_lease_ops.MAX_PAGE_SIZE)
        self.assertEqual(kwargs['allowed_prefix_ids'], ['prefix-1'])

    def test_list_rejects_invisible_prefix(self):
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ):
            with self.assertRaisesMessage(PermissionError, '没有该前缀'):
                ipam_pool_lease_ops.list_pools(conn, USER, prefix_id='prefix-9')


class PoolWriteTests(SimpleTestCase):
    def test_create_validates_fields(self):
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(ValueError, '地址池名称不能为空'):
                ipam_pool_lease_ops.create_pool(conn, {'prefix_id': 'prefix-1'}, 'tester', USER)
            with self.assertRaisesMessage(ValueError, '不能带掩码'):
                ipam_pool_lease_ops.create_pool(conn, {
                    'name': '池', 'prefix_id': 'prefix-1', 'start_ip': '192.0.2.1/24',
                    'end_ip': '192.0.2.10', 'management_mode': 'local_static',
                    'allocation_allowed': True,
                }, 'tester', USER)
            with self.assertRaisesMessage(ValueError, '不能大于结束地址'):
                ipam_pool_lease_ops.create_pool(conn, {
                    'name': '池', 'prefix_id': 'prefix-1', 'start_ip': '192.0.2.20',
                    'end_ip': '192.0.2.10', 'management_mode': 'local_static',
                    'allocation_allowed': True,
                }, 'tester', USER)
            with self.assertRaisesMessage(ValueError, '不允许本地分配'):
                ipam_pool_lease_ops.create_pool(conn, {
                    'name': '池', 'prefix_id': 'prefix-1', 'start_ip': '192.0.2.10',
                    'end_ip': '192.0.2.20', 'management_mode': 'external_dhcp',
                    'allocation_allowed': True,
                }, 'tester', USER)

    def test_create_passes_normalized_fields(self):
        fake = _FakeService()
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.create_pool(conn, {
                'name': ' 办公池 ', 'prefix_id': ' prefix-1 ',
                'start_ip': '192.0.2.10', 'end_ip': '192.0.2.200',
                'management_mode': 'LOCAL_STATIC', 'allocation_allowed': 'true',
                'description': ' 描述 ', 'status': 'ACTIVE',
            }, 'tester', USER)
        self.assertEqual(payload['id'], 'pool-1')
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['name'], '办公池')
        self.assertEqual(kwargs['prefix_id'], 'prefix-1')
        self.assertEqual(kwargs['management_mode'], 'local_static')
        self.assertTrue(kwargs['allocation_allowed'])
        self.assertEqual(kwargs['status'], 'active')
        self.assertEqual(
            kwargs['audit_context'],
            {'actor_username': 'tester', 'actor_role': 'Operator'},
        )

    def test_create_rejects_invisible_prefix(self):
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-2'],
        ):
            with self.assertRaisesMessage(PermissionError, '没有该前缀'):
                ipam_pool_lease_ops.create_pool(conn, {
                    'name': '池', 'prefix_id': 'prefix-1', 'start_ip': '192.0.2.10',
                    'end_ip': '192.0.2.20', 'management_mode': 'local_static',
                    'allocation_allowed': True,
                }, 'tester', USER)

    def test_update_requires_revision_and_fields(self):
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(ValueError, 'expected_revision 不能为空'):
                ipam_pool_lease_ops.update_pool(conn, 'pool-1', {'description': 'x'}, 'tester', USER)
            with self.assertRaisesMessage(ValueError, '至少提供一个'):
                ipam_pool_lease_ops.update_pool(
                    conn, 'pool-1', {'expected_revision': 3}, 'tester', USER,
                )

    def test_update_passes_only_provided_fields(self):
        fake = _FakeService()
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.update_pool(
                conn, 'pool-1',
                {'expected_revision': 3, 'description': ' 新描述 ', 'status': 'inactive'},
                'tester', USER,
            )
        self.assertTrue(payload['ok'])
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['expected_revision'], 3)
        self.assertEqual(kwargs['description'], '新描述')
        self.assertEqual(kwargs['status'], 'inactive')
        self.assertNotIn('name', kwargs)

    def test_update_missing_pool_raises_lookup(self):
        conn = FakeConn(pool_row=None)
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(LookupError, '地址池不存在'):
                ipam_pool_lease_ops.update_pool(
                    conn, 'pool-9', {'expected_revision': 1, 'description': 'x'}, 'tester', USER,
                )

    def test_update_maps_stale_revision_to_conflict(self):
        fake = _FakeService()
        fake.update_pool = mock.Mock(
            side_effect=ValueError('Pool revision is stale; refresh and retry'),
        )
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '刷新后重试'):
                ipam_pool_lease_ops.update_pool(
                    conn, 'pool-1', {'expected_revision': 1, 'description': 'x'}, 'tester', USER,
                )

    def test_delete_requires_positive_revision(self):
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(ValueError, 'expected_revision 不能为空'):
                ipam_pool_lease_ops.delete_pool(conn, 'pool-1', None, 'tester', USER)
            with self.assertRaisesMessage(ValueError, '大于等于 1'):
                ipam_pool_lease_ops.delete_pool(conn, 'pool-1', 0, 'tester', USER)

    def test_delete_maps_assigned_addresses_to_conflict(self):
        fake = _FakeService()
        fake.delete_pool = mock.Mock(side_effect=ValueError(
            'Pool has explicitly assigned IP addresses; clear those assignments before deleting it',
        ))
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '解除绑定'):
                ipam_pool_lease_ops.delete_pool(conn, 'pool-1', 3, 'tester', USER)


class LeaseTests(SimpleTestCase):
    def test_list_leases_scopes_to_visible_pools(self):
        fake = _FakeService()
        conn = FakeConn(pool_ids=[{'id': 'pool-1'}])
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.list_leases(
                conn, USER, q=' host ', state='active', page=1, page_size=20,
            )
        self.assertEqual(payload['items'][0]['mac_address'], 'aa:bb:cc:dd:ee:ff')
        self.assertNotIn('tenant_id', payload['items'][0])
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['allowed_pool_ids'], ['pool-1'])
        self.assertFalse(kwargs['include_unscoped_tenant'])

    def test_list_leases_unrestricted_includes_unscoped(self):
        fake = _FakeService()
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            ipam_pool_lease_ops.list_leases(conn, USER)
        kwargs = fake.calls[0][2]
        self.assertIsNone(kwargs['allowed_pool_ids'])
        self.assertTrue(kwargs['include_unscoped_tenant'])

    def test_create_lease_validates_address_and_mac(self):
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(ValueError, '租约地址不能为空'):
                ipam_pool_lease_ops.create_lease(conn, {'mac_address': 'aa:bb:cc:dd:ee:ff'}, 't', USER)
            with self.assertRaisesMessage(ValueError, 'MAC 地址必须是 12 位十六进制'):
                ipam_pool_lease_ops.create_lease(conn, {
                    'address': '192.0.2.30', 'mac_address': 'zz',
                }, 't', USER)
            with self.assertRaisesMessage(ValueError, '不能带掩码'):
                ipam_pool_lease_ops.create_lease(conn, {
                    'address': '192.0.2.30/24', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                }, 't', USER)

    def test_create_lease_normalizes_mac_and_requires_visible_pool(self):
        fake = _FakeService()
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.create_lease(conn, {
                'address': '192.0.2.30', 'mac_address': 'AABB.CCDD.EEFF',
                'pool_id': 'pool-1', 'hostname': ' host-1 ',
                'dhcp_server': 'dhcp-1', 'lease_state': 'ACTIVE',
            }, 'tester', USER)
        self.assertEqual(payload['id'], 'lease-1')
        kwargs = fake.calls[0][2]
        self.assertEqual(kwargs['mac_address'], 'aa:bb:cc:dd:ee:ff')
        self.assertEqual(kwargs['hostname'], 'host-1')
        self.assertEqual(kwargs['tenant_id'], 'tenant-default')
        self.assertEqual(kwargs['lease_state'], 'active')

    def test_create_lease_restricted_requires_pool(self):
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ):
            with self.assertRaisesMessage(PermissionError, '必须把 DHCP 租约关联到可见地址池'):
                ipam_pool_lease_ops.create_lease(conn, {
                    'address': '192.0.2.30', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                }, 'tester', USER)

    def test_create_lease_rejects_invisible_pool(self):
        conn = FakeConn(pool_row={'prefix_id': 'prefix-9'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ):
            with self.assertRaisesMessage(PermissionError, '没有该前缀'):
                ipam_pool_lease_ops.create_lease(conn, {
                    'address': '192.0.2.30', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                    'pool_id': 'pool-9',
                }, 'tester', USER)

    def test_create_lease_maps_policy_error(self):
        fake = _FakeService()
        fake.create_lease = mock.Mock(
            side_effect=ValueError('DHCP lease requires an external_dhcp pool'),
        )
        conn = FakeConn(pool_row={'prefix_id': 'prefix-1'})
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, 'external_dhcp'):
                ipam_pool_lease_ops.create_lease(conn, {
                    'address': '192.0.2.30', 'mac_address': 'aa:bb:cc:dd:ee:ff',
                    'pool_id': 'pool-1',
                }, 'tester', USER)

    def test_update_lease_requires_revision(self):
        conn = FakeConn(lease_row=('pool-1', 'prefix-1'))
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(ValueError, 'expected_revision 不能为空'):
                ipam_pool_lease_ops.update_lease(conn, 'lease-1', {'hostname': 'x'}, 't', USER)

    def test_update_lease_maps_stale_revision(self):
        fake = _FakeService()
        fake.update_lease = mock.Mock(
            side_effect=ValueError('DHCP lease revision is stale; refresh and retry'),
        )
        conn = FakeConn(lease_row=('pool-1', 'prefix-1'))
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '刷新后重试'):
                ipam_pool_lease_ops.update_lease(
                    conn, 'lease-1', {'expected_revision': 1, 'hostname': 'x'}, 't', USER,
                )

    def test_update_lease_missing_raises_lookup(self):
        conn = FakeConn(lease_row=None)
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ):
            with self.assertRaisesMessage(LookupError, 'DHCP 租约不存在'):
                ipam_pool_lease_ops.update_lease(
                    conn, 'lease-9', {'expected_revision': 1, 'hostname': 'x'}, 't', USER,
                )

    def test_delete_lease_passes_revision(self):
        fake = _FakeService()
        conn = FakeConn(lease_row=('pool-1', 'prefix-1'))
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.delete_lease(conn, 'lease-1', '2', 'tester', USER)
        self.assertTrue(payload['ok'])
        self.assertEqual(fake.calls[0][2]['expected_revision'], 2)


class ConflictTests(SimpleTestCase):
    def test_detect_conflicts_whitelists_and_marks_scope(self):
        fake = _FakeService()
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=['prefix-1'],
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.detect_conflicts(conn, USER)
        self.assertEqual(payload['total_conflicts'], 2)
        self.assertTrue(payload['scope_limited'])
        self.assertEqual(payload['ip_conflicts'][0]['count'], 2)
        self.assertEqual(payload['mac_conflicts'][0]['mac_address'], 'aa:bb:cc:dd:ee:ff')
        self.assertEqual(fake.calls[0][1], (['prefix-1'],))

    def test_detect_conflicts_unrestricted(self):
        fake = _FakeService()
        conn = FakeConn()
        with mock.patch.object(
            ipam_pool_lease_ops, 'resolve_visible_prefix_ids', return_value=None,
        ), mock.patch.object(ipam_pool_lease_ops, '_service', return_value=fake):
            payload = ipam_pool_lease_ops.detect_conflicts(conn, USER)
        self.assertFalse(payload['scope_limited'])
        self.assertEqual(fake.calls[0][1], (None,))


class RouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-ipam-pool-list'), '/api/netops/ipam-pools/')
        self.assertEqual(
            reverse('netops-ipam-pool-detail', args=['pool-1']),
            '/api/netops/ipam-pools/pool-1/',
        )
        self.assertEqual(
            reverse('netops-ipam-pool-conflicts'), '/api/netops/ipam-pools/conflicts/',
        )
        self.assertEqual(reverse('netops-ipam-lease-list'), '/api/netops/ipam-leases/')
        self.assertEqual(
            reverse('netops-ipam-lease-detail', args=['lease-1']),
            '/api/netops/ipam-leases/lease-1/',
        )
        self.assertIs(resolve('/api/netops/ipam-pools/pool-1/').func.cls, PoolViewSet)
        self.assertIs(resolve('/api/netops/ipam-leases/lease-1/').func.cls, LeaseViewSet)

    def test_permissions(self):
        self.assertEqual(PoolViewSet.rbac_permissions['list'], 'netops.ipam.view')
        self.assertEqual(PoolViewSet.rbac_permissions['conflicts'], 'netops.ipam.view')
        for action in ('create', 'update', 'partial_update', 'destroy'):
            self.assertEqual(PoolViewSet.rbac_permissions[action], 'netops.ipam.manage')
            self.assertEqual(LeaseViewSet.rbac_permissions[action], 'netops.ipam.manage')
        self.assertEqual(LeaseViewSet.rbac_permissions['list'], 'netops.ipam.view')


class ViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_pool_list_forwards_filters(self):
        payload = {'items': [], 'total': 0, 'page': 2, 'page_size': 10, 'total_pages': 1}
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'list_pools', return_value=payload,
        ) as list_pools, mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = PoolViewSet()
            view.request = self._request()
            response = view.list(self._request(params={
                'page': '2', 'page_size': '10', 'q': '办公', 'status': 'active',
                'prefix_id': 'prefix-1',
            }))
        self.assertEqual(response.data, payload)
        kwargs = list_pools.call_args.kwargs
        self.assertEqual(kwargs['q'], '办公')
        self.assertEqual(kwargs['status'], 'active')
        self.assertEqual(kwargs['prefix_id'], 'prefix-1')
        self.assertEqual(kwargs['page'], 2)

    def test_pool_create_commits_and_mirrors(self):
        payload = _pool()
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'create_pool', return_value=payload,
        ) as create, mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirror, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = PoolViewSet()
            view.request = self._request()
            response = view.create(self._request({'name': '办公池'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(create.call_args.args[1], {'name': '办公池'})
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.pool.create')

    def test_pool_delete_reads_revision_from_query(self):
        payload = {'ok': True, 'id': 'pool-1'}
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'delete_pool', return_value=payload,
        ) as delete, mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch.object(network_views, 'mirror_event'), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = PoolViewSet()
            view.request = self._request()
            response = view.destroy(self._request(params={'expected_revision': '3'}), pk='pool-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(delete.call_args.args[2], '3')
        self.assertEqual(conn.commits, 1)

    def test_lease_list_forwards_state(self):
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20, 'total_pages': 1}
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'list_leases', return_value=payload,
        ) as list_leases, mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = LeaseViewSet()
            view.request = self._request()
            response = view.list(self._request(params={'state': 'active', 'q': 'host'}))
        self.assertEqual(response.data, payload)
        self.assertEqual(list_leases.call_args.kwargs['state'], 'active')
        self.assertEqual(list_leases.call_args.kwargs['q'], 'host')

    def test_lease_create_mirrors_event(self):
        payload = _lease()
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'create_lease', return_value=payload,
        ), mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirror, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = LeaseViewSet()
            view.request = self._request()
            response = view.create(self._request({'address': '192.0.2.30'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.lease.create')

    def test_view_translates_validation_errors(self):
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'create_pool',
            side_effect=ValueError('地址池名称不能为空。'),
        ), mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = PoolViewSet()
            view.request = self._request()
            with self.assertRaisesMessage(ValidationError, '不能为空'):
                view.create(self._request({}))

    def test_conflicts_action_returns_payload(self):
        payload = {'ip_conflicts': [], 'mac_conflicts': [], 'total_conflicts': 0,
                   'scope_limited': True}
        conn = FakeConn()
        with mock.patch.object(
            network_views.ipam_pool_lease_ops, 'detect_conflicts', return_value=payload,
        ), mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            view = PoolViewSet()
            view.request = self._request()
            response = view.conflicts(self._request())
        self.assertEqual(response.data, payload)
