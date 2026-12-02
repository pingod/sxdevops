"""IPAM 前缀可用建议、删除预检与范围完整性审计的单元测试（不访问数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_prefix_ops
from netops.network import views as network_views
from netops.network.urls import router
from netops.network.views import SubnetViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}
NOW = datetime(2026, 12, 2, 8, 0, 0, tzinfo=timezone.utc)


class FakeConn:
    """按 SQL 前缀返回预设行的假连接。"""

    def __init__(self, prefix_row=None):
        self.prefix_row = prefix_row
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self.prefix_row

    def fetchall(self):
        return []

    def commit(self):
        return None


@contextmanager
def _connection(conn):
    yield conn


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _prefix_row(**overrides):
    row = {
        'id': 'prefix-1',
        'prefix': '192.0.2.0/24',
        'name': '业务网段',
        'status': 'active',
        'address_space_id': 'space-1',
    }
    row.update(overrides)
    return row


def _engine(function_name, return_value=None, side_effect=None):
    return mock.patch(
        f'netops.engine.services.ipam_service.{function_name}',
        return_value=return_value, side_effect=side_effect,
    )


class IpamPrefixRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-subnet-next-available-ip', kwargs={'pk': 'prefix-1'}),
            '/api/netops/ipam-subnets/prefix-1/next-available-ip/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-next-available-prefix', kwargs={'pk': 'prefix-1'}),
            '/api/netops/ipam-subnets/prefix-1/next-available-prefix/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-delete-preview', kwargs={'pk': 'prefix-1'}),
            '/api/netops/ipam-subnets/prefix-1/delete-preview/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-scope-integrity'),
            '/api/netops/ipam-subnets/scope-integrity/',
        )

    def test_router_prefixes_unchanged(self):
        prefixes = {prefix for prefix, _view, _basename in router.registry}
        self.assertIn('ipam-subnets', prefixes)
        self.assertNotIn('ipam-prefix-tools', prefixes)

    def test_actions_are_read_only_and_require_view(self):
        for action in ('next_available_ip', 'next_available_prefix', 'delete_preview'):
            self.assertEqual(set(getattr(SubnetViewSet, action).mapping), {'get'})
        self.assertEqual(set(SubnetViewSet.scope_integrity.mapping), {'get'})
        for action in (
            'next_available_ip', 'next_available_prefix', 'delete_preview', 'scope_integrity',
        ):
            self.assertEqual(SubnetViewSet.rbac_permissions[action], 'netops.ipam.view')


class NormalizeTests(SimpleTestCase):
    def test_prefix_id_required(self):
        with self.assertRaisesMessage(ValueError, '前缀 ID 不能为空'):
            ipam_prefix_ops.normalize_prefix_id('  ')

    def test_pool_id_is_optional_and_trimmed(self):
        self.assertEqual(ipam_prefix_ops.normalize_pool_id(None), '')
        self.assertEqual(ipam_prefix_ops.normalize_pool_id(' pool-1 '), 'pool-1')

    def test_prefix_len_bounds(self):
        self.assertEqual(ipam_prefix_ops.normalize_prefix_len('26'), 26)
        with self.assertRaisesMessage(ValueError, 'prefix_len 不能为空'):
            ipam_prefix_ops.normalize_prefix_len('')
        with self.assertRaisesMessage(ValueError, 'prefix_len 必须是整数'):
            ipam_prefix_ops.normalize_prefix_len('abc')
        with self.assertRaisesMessage(ValueError, 'prefix_len 必须在 1 到 128 之间'):
            ipam_prefix_ops.normalize_prefix_len('0')
        with self.assertRaisesMessage(ValueError, 'prefix_len 必须在 1 到 128 之间'):
            ipam_prefix_ops.normalize_prefix_len('129')


class NextAvailableIpTests(SimpleTestCase):
    def _call(self, prefix_row=None, visible=None, engine_value=None, engine_error=None):
        conn = FakeConn(prefix_row if prefix_row is not None else _prefix_row())
        with mock.patch.object(
            ipam_prefix_ops, 'resource_scope', return_value=visible,
        ), _engine('get_next_available_ip_details',
                   return_value=engine_value, side_effect=engine_error) as engine:
            payload = ipam_prefix_ops.load_next_available_ip(
                conn, USER, 'prefix-1', pool_id=' pool-1 ', now=NOW,
            )
        return payload, engine

    def test_returns_address_and_pending_count(self):
        payload, engine = self._call(engine_value={
            'next_available_ip': '192.0.2.42', 'pending_discovery_count': 3,
        })
        self.assertEqual(engine.call_args.args, ('prefix-1',))
        self.assertEqual(engine.call_args.kwargs, {'pool_id': 'pool-1'})
        self.assertEqual(payload['next_available_ip'], '192.0.2.42')
        self.assertEqual(payload['pending_discovery_count'], 3)
        self.assertEqual(payload['prefix_id'], 'prefix-1')
        self.assertEqual(payload['prefix'], '192.0.2.0/24')
        self.assertTrue(payload['generated_at'])

    def test_missing_pool_id_passes_none(self):
        conn = FakeConn(_prefix_row())
        with mock.patch.object(ipam_prefix_ops, 'resource_scope', return_value=None), \
                _engine('get_next_available_ip_details',
                        return_value={'next_available_ip': None}) as engine:
            ipam_prefix_ops.load_next_available_ip(conn, USER, 'prefix-1', now=NOW)
        self.assertIsNone(engine.call_args.kwargs['pool_id'])

    def test_container_prefix_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '容器前缀只承载子前缀'):
            self._call(prefix_row=_prefix_row(status='container'))

    def test_prefix_without_address_space_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '前缀尚未归属地址空间'):
            self._call(prefix_row=_prefix_row(address_space_id=''))

    def test_missing_prefix_raises_lookup(self):
        conn = FakeConn(None)
        with mock.patch.object(ipam_prefix_ops, 'resource_scope', return_value=None):
            with self.assertRaises(LookupError):
                ipam_prefix_ops.load_next_available_ip(conn, USER, 'prefix-x')

    def test_unauthorized_prefix_is_rejected(self):
        with self.assertRaisesMessage(PermissionError, '当前账号没有该前缀的操作权限'):
            self._call(visible=['prefix-2'])

    def test_pool_engine_errors_are_translated(self):
        with self.assertRaisesMessage(ValueError, '所选地址池在该地址空间中未启用'):
            self._call(
                engine_error=ValueError('Selected Pool is not active in this address space'),
            )
        with self.assertRaisesMessage(ValueError, '所选地址池范围不在该前缀内'):
            self._call(
                engine_error=ValueError('Selected Pool range is not contained by this Prefix'),
            )


class NextAvailablePrefixTests(SimpleTestCase):
    def _call(self, prefix_row=None, visible=None, prefix_len='26', engine_value=None):
        conn = FakeConn(prefix_row if prefix_row is not None else _prefix_row())
        with mock.patch.object(
            ipam_prefix_ops, 'resource_scope', return_value=visible,
        ), _engine('get_next_available_prefix', return_value=engine_value) as engine:
            payload = ipam_prefix_ops.load_next_available_prefix(
                conn, USER, 'prefix-1', prefix_len, now=NOW,
            )
        return payload, engine

    def test_returns_first_child_prefix(self):
        payload, engine = self._call(engine_value='192.0.2.0/26')
        self.assertEqual(engine.call_args.args, ('prefix-1', 26))
        self.assertEqual(payload['next_available_prefix'], '192.0.2.0/26')
        self.assertEqual(payload['parent_prefix'], '192.0.2.0/24')
        self.assertEqual(payload['prefix_len'], 26)
        self.assertEqual(payload['reason'], '')

    def test_no_free_child_returns_reason(self):
        payload, _engine_call = self._call(engine_value=None)
        self.assertIsNone(payload['next_available_prefix'])
        self.assertTrue(payload['reason'])

    def test_length_not_longer_than_parent_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '子前缀长度必须大于父前缀长度'):
            self._call(prefix_len='24')
        with self.assertRaisesMessage(ValueError, '子前缀长度必须大于父前缀长度'):
            self._call(prefix_len='16')

    def test_prefix_without_address_space_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '前缀尚未归属地址空间'):
            self._call(prefix_row=_prefix_row(address_space_id=''))

    def test_invalid_parent_prefix_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '前缀不是合法的网段'):
            self._call(prefix_row=_prefix_row(prefix='not-a-cidr'))

    def test_unauthorized_prefix_is_rejected(self):
        with self.assertRaises(PermissionError):
            self._call(visible=[])


class DeletePreviewTests(SimpleTestCase):
    def _call(self, prefix_row=None, visible=None, engine_value=None):
        conn = FakeConn(prefix_row if prefix_row is not None else _prefix_row())
        with mock.patch.object(
            ipam_prefix_ops, 'resource_scope', return_value=visible,
        ), _engine('preview_delete_subnet', return_value=engine_value) as engine:
            payload = ipam_prefix_ops.load_delete_preview(conn, USER, 'prefix-1', now=NOW)
        return payload, engine

    def test_projects_counts_and_translates_blockers(self):
        payload, engine = self._call(engine_value={
            'prefix_id': 'prefix-1',
            'prefix': '192.0.2.0/24',
            'name': '业务网段',
            'status': 'active',
            'revision': 3,
            'active_ip_count': 2,
            'released_ip_count': 1,
            'pool_count': 1,
            'vip_count': 0,
            'lease_count': 4,
            'child_prefix_count': 0,
            'can_delete': False,
            'blockers': [
                'Prefix has 2 active formal IP address(es)',
                'Prefix has 1 IP pool(s)',
                'Prefix has 4 Pool-linked DHCP lease(s)',
            ],
        })
        self.assertEqual(engine.call_args.args, ('prefix-1',))
        self.assertEqual(payload['revision'], 3)
        self.assertEqual(payload['active_ip_count'], 2)
        self.assertEqual(payload['child_prefix_count'], 0)
        self.assertFalse(payload['can_delete'])
        self.assertEqual(payload['blockers'], [
            '前缀下还有 2 个在用正式地址',
            '前缀下还有 1 个地址池',
            '前缀下还有 4 条关联地址池的 DHCP 租约',
        ])

    def test_deletable_prefix_has_empty_blockers(self):
        payload, _engine_call = self._call(engine_value={
            'prefix_id': 'prefix-1', 'prefix': '192.0.2.0/24', 'name': '',
            'status': 'active', 'revision': 1, 'active_ip_count': 0,
            'released_ip_count': 0, 'pool_count': 0, 'vip_count': 0,
            'lease_count': 0, 'child_prefix_count': 0, 'can_delete': True,
            'blockers': [],
        })
        self.assertTrue(payload['can_delete'])
        self.assertEqual(payload['blockers'], [])

    def test_unknown_blocker_gets_generic_message(self):
        payload, _engine_call = self._call(engine_value={
            'can_delete': True, 'blockers': ['Something else is attached'],
        })
        self.assertFalse(payload['can_delete'])
        self.assertEqual(payload['blockers'], ['前缀仍被其他对象引用，暂不可删除。'])

    def test_missing_engine_payload_raises_lookup(self):
        with self.assertRaises(LookupError):
            self._call(engine_value=None)

    def test_unauthorized_prefix_is_rejected(self):
        with self.assertRaises(PermissionError):
            self._call(visible=['prefix-2'])


class ScopeIntegrityTests(SimpleTestCase):
    def _engine_payload(self):
        return {
            'summary': {
                'prefix_ip_space_mismatch_count': 1,
                'prefix_pool_space_mismatch_count': 1,
                'prefix_vip_space_mismatch_count': 0,
                'unmapped_legacy_prefix_count': 1,
                'duplicate_legacy_cidr_count': 1,
                'healthy': False,
            },
            'prefix_ip_space_mismatches': [{
                'ip_id': 'ip-1',
                'address': '192.0.2.10',
                'prefix_id': 'prefix-1',
                'prefix': '192.0.2.0/24',
                'prefix_address_space_id': 'space-1',
                'ip_address_space_id': 'space-2',
                'prefix_tenant_id': 'tenant-default',
                'ip_tenant_id': 'tenant-default',
                'prefix_vrf_id': '',
                'ip_vrf_id': 'vrf-1',
            }],
            'prefix_pool_space_mismatches': [{
                'pool_id': 'pool-1',
                'pool_name': '业务池',
                'prefix_id': 'prefix-1',
                'prefix': '192.0.2.0/24',
                'prefix_address_space_id': 'space-1',
                'pool_address_space_id': 'space-2',
                'prefix_tenant_id': 'tenant-default',
                'pool_tenant_id': 'tenant-default',
            }],
            'prefix_vip_space_mismatches': [],
            'unmapped_legacy_prefixes': [{
                'prefix_id': 'prefix-9',
                'prefix': '198.51.100.0/24',
                'name': '历史网段',
                'tenant_id': 'tenant-default',
                'site_id': 'site-1',
                'vrf_id': '',
                'status': 'active',
            }],
            'duplicate_legacy_cidrs': [{
                'tenant_id': 'tenant-default',
                'vrf_id': '',
                'prefix': '198.51.100.0/24',
                'prefix_ids': ['prefix-9', 'prefix-10'],
                'count': 2,
            }],
        }

    def _call(self, visible=None, payload=None):
        conn = FakeConn()
        with mock.patch.object(
            ipam_prefix_ops, 'resource_scope', return_value=visible,
        ) as scope_call, _engine(
            'audit_ipam_scope_integrity',
            return_value=self._engine_payload() if payload is None else payload,
        ) as engine:
            result = ipam_prefix_ops.load_scope_integrity(conn, USER, now=NOW)
        return result, engine, scope_call

    def test_passes_visible_prefix_ids(self):
        _result, engine, _scope_call = self._call(visible=['prefix-1'])
        self.assertEqual(engine.call_args.kwargs, {'allowed_prefix_ids': ['prefix-1']})

    def test_projects_whitelisted_details(self):
        result, _engine_call, _scope_call = self._call(visible=['prefix-1'])
        self.assertEqual(result['summary']['prefix_ip_space_mismatch_count'], 1)
        self.assertFalse(result['summary']['healthy'])
        self.assertEqual(
            set(result['ip_mismatches'][0]),
            {'id', 'address', 'prefix_id', 'prefix'},
        )
        self.assertNotIn('prefix_address_space_id', result['ip_mismatches'][0])
        self.assertEqual(
            set(result['pool_mismatches'][0]), {'id', 'name', 'prefix_id', 'prefix'},
        )
        self.assertEqual(
            set(result['unmapped_legacy_prefixes'][0]), {'id', 'prefix', 'name', 'status'},
        )
        self.assertEqual(result['duplicate_legacy_cidrs'][0]['prefix_ids'], ['prefix-9', 'prefix-10'])
        self.assertEqual(result['duplicate_legacy_cidrs'][0]['count'], 2)
        self.assertTrue(result['scope_limited'])
        self.assertFalse(any(result['truncated'].values()))

    def test_empty_payload_returns_zero_summary(self):
        result, _engine_call, _scope_call = self._call(payload={})
        for field in ipam_prefix_ops._SUMMARY_FIELDS:
            self.assertEqual(result['summary'][field], 0)
        self.assertFalse(result['summary']['healthy'])
        self.assertEqual(result['ip_mismatches'], [])

    def test_long_detail_lists_are_truncated(self):
        payload = self._engine_payload()
        payload['unmapped_legacy_prefixes'] = [
            {'prefix_id': f'prefix-{index}', 'prefix': f'198.51.100.{index}/32'}
            for index in range(ipam_prefix_ops.MAX_DETAIL_ROWS + 5)
        ]
        result, _engine_call, _scope_call = self._call(payload=payload)
        self.assertEqual(len(result['unmapped_legacy_prefixes']), ipam_prefix_ops.MAX_DETAIL_ROWS)
        self.assertTrue(result['truncated']['unmapped_legacy_prefixes'])

    def test_unrestricted_scope_is_not_limited(self):
        result, _engine_call, _scope_call = self._call(visible=None)
        self.assertFalse(result['scope_limited'])
        self.assertIsNone(_engine_call.call_args.kwargs['allowed_prefix_ids'])


class SubnetPrefixActionViewTests(SimpleTestCase):
    def _call(self, action_name, params=None, pk='prefix-1', visible=None,
              engine_name='get_next_available_ip_details', engine_value=None):
        conn = FakeConn(_prefix_row())
        method = getattr(SubnetViewSet, action_name)
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(SubnetViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(
                    ipam_prefix_ops, 'resource_scope', return_value=visible,
                ), _engine(engine_name, return_value=engine_value), \
                mock.patch.object(network_views, 'mirror_event') as mirror:
            if pk is None:
                response = method(SubnetViewSet(), _request(params))
            else:
                response = method(SubnetViewSet(), _request(params), pk=pk)
        return response, mirror

    def test_next_available_ip_returns_payload(self):
        response, mirror = self._call(
            'next_available_ip', {'pool_id': 'pool-1'},
            engine_value={'next_available_ip': '192.0.2.42', 'pending_discovery_count': 1},
        )
        self.assertEqual(response.data['next_available_ip'], '192.0.2.42')
        self.assertFalse(mirror.called)

    def test_next_available_ip_rejects_container(self):
        conn = FakeConn(_prefix_row(status='container'))
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(SubnetViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(ipam_prefix_ops, 'resource_scope', return_value=None):
            with self.assertRaises(ValidationError):
                SubnetViewSet().next_available_ip(_request(), pk='prefix-1')

    def test_next_available_prefix_requires_integer_length(self):
        with self.assertRaises(ValidationError):
            self._call(
                'next_available_prefix', {'prefix_len': 'abc'},
                engine_name='get_next_available_prefix',
            )

    def test_next_available_prefix_returns_payload(self):
        response, _mirror = self._call(
            'next_available_prefix', {'prefix_len': '26'},
            engine_name='get_next_available_prefix', engine_value='192.0.2.0/26',
        )
        self.assertEqual(response.data['next_available_prefix'], '192.0.2.0/26')
        self.assertEqual(response.data['prefix_len'], 26)

    def test_delete_preview_returns_payload(self):
        response, mirror = self._call(
            'delete_preview', engine_name='preview_delete_subnet',
            engine_value={
                'prefix_id': 'prefix-1', 'prefix': '192.0.2.0/24', 'name': '业务网段',
                'status': 'active', 'revision': 2, 'active_ip_count': 0,
                'released_ip_count': 0, 'pool_count': 0, 'vip_count': 0,
                'lease_count': 0, 'child_prefix_count': 0, 'can_delete': True,
                'blockers': [],
            },
        )
        self.assertTrue(response.data['can_delete'])
        self.assertFalse(mirror.called)

    def test_unauthorized_prefix_maps_to_403(self):
        with self.assertRaises(PermissionDenied):
            self._call('next_available_ip', visible=['prefix-2'])

    def test_scope_integrity_returns_payload(self):
        response, mirror = self._call(
            'scope_integrity', pk=None, engine_name='audit_ipam_scope_integrity',
            engine_value={
                'summary': {'healthy': True},
                'prefix_ip_space_mismatches': [],
                'prefix_pool_space_mismatches': [],
                'prefix_vip_space_mismatches': [],
                'unmapped_legacy_prefixes': [],
                'duplicate_legacy_cidrs': [],
            },
        )
        self.assertTrue(response.data['summary']['healthy'])
        self.assertFalse(response.data['scope_limited'])
        self.assertFalse(mirror.called)
