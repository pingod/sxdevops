"""IPAM 利用率分析与容量概览的单元测试（不访问 nexora 数据库）。

引擎的 ``get_utilization_analytics`` 与 ``ipam_summary`` 各自打开连接，
所以这里 mock 引擎函数本身，并用假连接承载可见范围解析。
"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_utilization_ops
from netops.network import views as network_views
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
    """只记录调用、不真正访问数据库的假连接。"""

    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return []

    def fetchone(self):
        return None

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


def _engine_prefix(**overrides):
    item = {
        'id': 'prefix-1',
        'prefix': '192.0.2.0/24',
        'name': '业务网段',
        'status': 'active',
        'network_type': 'server',
        'total_ips': 254,
        'used_ips': 120,
        'registered_ips': 120,
        'reserved_ips': 2,
        'allocatable_capacity_ips': 252,
        'allocatable_free_ips': 132,
        'effective_used_ips': 122,
        'utilization': 47.2,
        'registered_utilization': 47.2,
        'effective_utilization': 48.0,
        'capacity_eligible': True,
        'allocation_ready': True,
        'allocation_blocked_reason': '',
        'tenant_id': 'tenant-default',
        'vrf_id': 'vrf-1',
        'gateway': '192.0.2.1',
        'secret_token': 'must-not-leak',
    }
    item.update(overrides)
    return item


def _engine_analytics(**overrides):
    payload = {
        'network_scope': 'all',
        'overview': {
            'prefixes_count': 12,
            'ips_count': 900,
            'pools_count': 3,
            'vips_count': 1,
            'leases_count': 4,
            'total_ips': 4096,
            'used_ips': 1200,
            'registered_ips': 1200,
            'reserved_ips': 32,
            'effective_used_ips': 1232,
            'allocatable_free_ips': 2864,
            'free_ips': 2864,
            'utilization_rate': 29.3,
            'registered_utilization_rate': 29.3,
            'effective_utilization_rate': 30.1,
            'capacity_prefixes_count': 10,
            'excluded_prefixes_count': 2,
            'scope_excluded_prefixes_count': 0,
            'interconnect_prefixes_excluded_count': 0,
            'network_scope': 'all',
            'capacity_policy': 'all_scope_excluding_non_allocatable_prefixes',
            'tenant_id': 'tenant-default',
        },
        'top_utilized_prefixes': [
            _engine_prefix(id=f'prefix-{index}', utilization=90 - index)
            for index in range(7)
        ],
        'site_breakdown': [
            {'site': 'site-1', 'total_ips': 512, 'used_ips': 200, 'utilization': 39.1},
            {'site': '', 'total_ips': 256, 'used_ips': 10, 'utilization': 3.9},
        ],
        'forecast_trend': [
            {'day': f'2026-11-{day:02d}', 'allocated': day * 3}
            for day in range(1, 21)
        ],
        'items': [_engine_prefix(), _engine_prefix(id='prefix-2')],
    }
    payload.update(overrides)
    return payload


def _engine_summary(**overrides):
    payload = {
        'total_subnets': 12,
        'total_addresses': 900,
        'total_capacity': 4096,
        'total_used': 1024,
        'total_reserved': 32,
        'total_allocatable_free': 3040,
        'total_effective_used': 1056,
        'capacity_prefixes_count': 10,
        'excluded_prefixes_count': 2,
        'high_utilization_subnets': [],
        'tenant_id': 'tenant-default',
    }
    payload.update(overrides)
    return payload


class IpamUtilizationRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-subnet-analytics'),
            '/api/netops/ipam-subnets/analytics/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-summary'),
            '/api/netops/ipam-subnets/summary/',
        )

    def test_router_prefixes_unchanged(self):
        from netops.network.urls import router

        prefixes = {prefix for prefix, _view, _basename in router.registry}
        self.assertIn('ipam-subnets', prefixes)
        self.assertNotIn('ipam-analytics', prefixes)
        self.assertNotIn('ipam-summary', prefixes)

    def test_actions_are_read_only_and_require_view(self):
        self.assertEqual(set(SubnetViewSet.analytics.mapping), {'get'})
        self.assertEqual(set(SubnetViewSet.summary.mapping), {'get'})
        self.assertEqual(SubnetViewSet.rbac_permissions['analytics'], 'netops.ipam.view')
        self.assertEqual(SubnetViewSet.rbac_permissions['summary'], 'netops.ipam.view')


class NormalizeNetworkScopeTests(SimpleTestCase):
    def test_default_is_all(self):
        self.assertEqual(ipam_utilization_ops.normalize_network_scope(''), 'all')
        self.assertEqual(ipam_utilization_ops.normalize_network_scope(None), 'all')

    def test_accepts_business_and_normalizes_case(self):
        self.assertEqual(ipam_utilization_ops.normalize_network_scope('business'), 'business')
        self.assertEqual(ipam_utilization_ops.normalize_network_scope('  BUSINESS '), 'business')
        self.assertEqual(ipam_utilization_ops.normalize_network_scope('All'), 'all')

    def test_rejects_unknown_scope(self):
        with self.assertRaisesMessage(ValueError, 'network_scope 仅支持 business 或 all'):
            ipam_utilization_ops.normalize_network_scope('interconnect')


class ProjectAnalyticsTests(SimpleTestCase):
    def test_projects_whitelisted_fields_only(self):
        data = ipam_utilization_ops.project_analytics(
            _engine_analytics(), network_scope='all', now=NOW,
        )
        self.assertEqual(set(data), {
            'network_scope', 'overview', 'top_utilized_prefixes',
            'site_breakdown', 'forecast_trend', 'generated_at',
        })
        self.assertNotIn('items', data)
        self.assertNotIn('tenant_id', data['overview'])
        self.assertEqual(data['overview']['prefixes_count'], 12)
        self.assertEqual(data['overview']['effective_utilization_rate'], 30.1)
        self.assertEqual(data['generated_at'], '2026-12-02T08:00:00+00:00')

    def test_top_prefixes_capped_and_whitelisted(self):
        data = ipam_utilization_ops.project_analytics(
            _engine_analytics(), network_scope='all', now=NOW,
        )
        self.assertEqual(len(data['top_utilized_prefixes']), 5)
        item = data['top_utilized_prefixes'][0]
        self.assertEqual(set(item), {
            'id', 'prefix', 'name', 'status', 'network_type',
            'allocation_blocked_reason', 'total_ips', 'used_ips',
            'registered_ips', 'reserved_ips', 'allocatable_capacity_ips',
            'allocatable_free_ips', 'effective_used_ips', 'utilization',
            'registered_utilization', 'effective_utilization',
            'capacity_eligible', 'allocation_ready',
        })
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('vrf_id', item)
        self.assertNotIn('gateway', item)
        self.assertNotIn('secret_token', item)
        self.assertEqual(item['utilization'], 90.0)

    def test_site_breakdown_labels_unassigned_and_keeps_numbers(self):
        data = ipam_utilization_ops.project_analytics(
            _engine_analytics(), network_scope='all', now=NOW,
        )
        self.assertEqual(data['site_breakdown'][0]['site'], 'site-1')
        self.assertEqual(data['site_breakdown'][1]['site'], '未分配站点')
        self.assertEqual(data['site_breakdown'][1]['utilization'], 3.9)

    def test_forecast_trend_keeps_last_14_points(self):
        data = ipam_utilization_ops.project_analytics(
            _engine_analytics(), network_scope='all', now=NOW,
        )
        self.assertEqual(len(data['forecast_trend']), 14)
        self.assertEqual(data['forecast_trend'][-1]['day'], '2026-11-20')
        self.assertEqual(data['forecast_trend'][-1]['allocated'], 60)

    def test_scope_is_echoed_and_missing_engine_fields_default(self):
        data = ipam_utilization_ops.project_analytics(
            {'overview': {'network_scope': ''}}, network_scope='business', now=NOW,
        )
        self.assertEqual(data['network_scope'], 'business')
        self.assertEqual(data['overview']['network_scope'], 'business')
        self.assertEqual(data['overview']['total_ips'], 0)
        self.assertEqual(data['overview']['utilization_rate'], 0.0)
        self.assertEqual(data['top_utilized_prefixes'], [])
        self.assertEqual(data['site_breakdown'], [])
        self.assertEqual(data['forecast_trend'], [])

    def test_non_dict_payload_is_tolerated(self):
        data = ipam_utilization_ops.project_analytics(None, network_scope='all', now=NOW)
        self.assertEqual(data['overview']['prefixes_count'], 0)
        self.assertEqual(data['network_scope'], 'all')


class ProjectSummaryTests(SimpleTestCase):
    def test_projects_counts_and_derives_utilization(self):
        data = ipam_utilization_ops.project_summary(_engine_summary(), now=NOW)
        self.assertEqual(set(data), {
            'total_subnets', 'total_addresses', 'total_capacity', 'total_used',
            'total_reserved', 'total_allocatable_free', 'total_effective_used',
            'capacity_prefixes_count', 'excluded_prefixes_count',
            'registered_utilization', 'capacity_utilization', 'generated_at',
        })
        self.assertEqual(data['total_capacity'], 4096)
        self.assertEqual(data['registered_utilization'], 25.0)
        self.assertEqual(data['capacity_utilization'], 25.8)
        self.assertNotIn('tenant_id', data)
        self.assertNotIn('high_utilization_subnets', data)

    def test_empty_payload_returns_zeros_not_null(self):
        data = ipam_utilization_ops.project_summary({}, now=NOW)
        for field in ipam_utilization_ops._INT_SUMMARY_FIELDS:
            self.assertEqual(data[field], 0)
        self.assertEqual(data['registered_utilization'], 0.0)
        self.assertEqual(data['capacity_utilization'], 0.0)

    def test_zero_capacity_does_not_divide_by_zero(self):
        data = ipam_utilization_ops.project_summary(
            _engine_summary(total_capacity=0, total_used=10, total_effective_used=10),
            now=NOW,
        )
        self.assertEqual(data['registered_utilization'], 0.0)
        self.assertEqual(data['capacity_utilization'], 0.0)


class SubnetAnalyticsViewTests(SimpleTestCase):
    def _call(self, params=None, visible=None, payload=None):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(SubnetViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(
                    ipam_utilization_ops, 'visible_prefix_ids', return_value=visible,
                ) as visible_call, mock.patch(
            'netops.engine.services.ipam_service.get_utilization_analytics',
            return_value=_engine_analytics() if payload is None else payload,
        ) as engine_call, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = SubnetViewSet().analytics(_request(params))
        return response, engine_call, visible_call, mirror, conn

    def test_passes_scope_and_visible_ids_to_engine(self):
        response, engine_call, visible_call, mirror, conn = self._call(
            {'network_scope': 'business'}, visible=['prefix-1', 'prefix-2'],
        )
        self.assertEqual(
            engine_call.call_args.kwargs,
            {'network_scope': 'business', 'allowed_prefix_ids': ['prefix-1', 'prefix-2']},
        )
        self.assertEqual(visible_call.call_args.args[0].__class__, FakeConn)
        self.assertEqual(response.data['network_scope'], 'business')
        self.assertEqual(set(response.data), {
            'network_scope', 'overview', 'top_utilized_prefixes',
            'site_breakdown', 'forecast_trend', 'generated_at',
        })
        self.assertFalse(mirror.called)
        self.assertEqual(conn.calls, [])

    def test_default_scope_is_all(self):
        _response, engine_call, _visible, _mirror, _conn = self._call()
        self.assertEqual(engine_call.call_args.kwargs['network_scope'], 'all')
        self.assertIsNone(engine_call.call_args.kwargs['allowed_prefix_ids'])

    def test_invalid_scope_returns_400_without_calling_engine(self):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(SubnetViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(ipam_utilization_ops, 'visible_prefix_ids') as visible_call, \
                mock.patch(
                    'netops.engine.services.ipam_service.get_utilization_analytics',
                ) as engine_call:
            with self.assertRaisesMessage(ValidationError, 'network_scope 仅支持 business 或 all'):
                SubnetViewSet().analytics(_request({'network_scope': 'wan'}))
        self.assertFalse(engine_call.called)
        self.assertFalse(visible_call.called)

    def test_device_group_scope_fails_closed_with_empty_ids(self):
        _response, engine_call, _visible, _mirror, _conn = self._call(visible=[])
        self.assertEqual(engine_call.call_args.kwargs['allowed_prefix_ids'], [])


class SubnetSummaryViewTests(SimpleTestCase):
    def _call(self, visible=None, payload=None):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(SubnetViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(
                    ipam_utilization_ops, 'visible_prefix_ids', return_value=visible,
                ), mock.patch(
            'netops.engine.services.ipam_service.ipam_summary',
            return_value=_engine_summary() if payload is None else payload,
        ) as engine_call, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = SubnetViewSet().summary(_request())
        return response, engine_call, mirror, conn

    def test_returns_summary_and_passes_visible_ids(self):
        response, engine_call, mirror, conn = self._call(visible=['prefix-1'])
        self.assertEqual(engine_call.call_args.kwargs, {'allowed_prefix_ids': ['prefix-1']})
        self.assertEqual(response.data['total_capacity'], 4096)
        self.assertEqual(response.data['registered_utilization'], 25.0)
        self.assertNotIn('items', response.data)
        self.assertFalse(mirror.called)
        self.assertEqual(conn.calls, [])

    def test_unrestricted_scope_passes_none(self):
        _response, engine_call, _mirror, _conn = self._call()
        self.assertIsNone(engine_call.call_args.kwargs['allowed_prefix_ids'])
