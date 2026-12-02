"""CMDB 接口台账与监控阈值档案的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import cmdb_interface_ops
from netops.network import views as network_views
from netops.network.views import (
    CmdbInterfaceListView,
    CmdbInterfaceMonitoringProfileView,
)


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    """只记录调用、不真正访问数据库的假连接。"""

    def __init__(self):
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return None


def _request(params=None, data=None):
    return SimpleNamespace(
        method='PATCH' if data is not None else 'GET',
        query_params=params or {},
        data={} if data is None else data,
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_item(**overrides):
    item = {
        'id': 'interface-1',
        'device_id': 'device-1',
        'device_hostname': 'demo-switch-01',
        'device_ip': '192.0.2.10',
        'device_platform': 'nxos',
        'device_status': 'active',
        'interface_name': 'Ethernet1/1',
        'description': '上联',
        'admin_status': 'up',
        'oper_status': 'up',
        'interface_type': 'physical',
        'interface_ip': '198.51.100.10',
        'ip_prefix_length': 24,
        'has_ip': True,
        'ip_count': 1,
        'link_count': 2,
        'interface_observed_at': '2026-12-02T00:00:00Z',
        'interface_source': 'collection',
        'profile_editable': True,
        'interface_role': 'uplink',
        'utilization_warn_pct': 60,
        'utilization_high_pct': 75,
        'utilization_critical_pct': 90,
        'secret_token': 'must-not-leak',
        'snmp_community': 'must-not-leak',
    }
    item.update(overrides)
    return item


def _engine_page(items=None):
    items = [_engine_item()] if items is None else items
    return {
        'items': items,
        'total': len(items),
        'page': 1,
        'page_size': 20,
        'total_pages': 1,
        'summary': {'total': len(items), 'with_ip': 1, 'oper_up': 1, 'with_links': 1},
        'device_options': [{'value': 'device-1', 'label': 'demo-switch-01'}],
    }


class CmdbInterfaceRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-interface-list'),
            '/api/netops/cmdb/interfaces/',
        )
        self.assertEqual(
            reverse(
                'netops-cmdb-interface-monitoring-profile',
                kwargs={'interface_id': 'interface-1'},
            ),
            '/api/netops/cmdb/interfaces/interface-1/monitoring-profile/',
        )

    def test_router_prefixes_unchanged(self):
        from netops.network.urls import router

        prefixes = {prefix for prefix, _view, _basename in router.registry}
        self.assertNotIn('cmdb-interfaces', prefixes)

    def test_permissions(self):
        self.assertEqual(CmdbInterfaceListView.netops_module, 'cmdb')
        self.assertEqual(
            CmdbInterfaceListView.required_permissions, ('netops.cmdb.view',),
        )
        self.assertEqual(
            CmdbInterfaceMonitoringProfileView.required_permissions,
            ('netops.cmdb.manage',),
        )
        self.assertFalse(hasattr(CmdbInterfaceListView, 'patch'))


class NormalizeListParamsTests(SimpleTestCase):
    def test_defaults(self):
        params = cmdb_interface_ops.normalize_list_params({})
        self.assertIsNone(params['has_ip'])
        self.assertIsNone(params['device_id'])
        self.assertEqual(params['search'], '')
        self.assertEqual(params['page'], 1)
        self.assertEqual(params['page_size'], cmdb_interface_ops.DEFAULT_PAGE_SIZE)

    def test_has_ip_accepts_boolean_aliases(self):
        for value in ('true', 'TRUE', '1', True):
            self.assertIs(
                cmdb_interface_ops.normalize_list_params({'has_ip': value})['has_ip'],
                True,
            )
        for value in ('false', '0', False):
            self.assertIs(
                cmdb_interface_ops.normalize_list_params({'has_ip': value})['has_ip'],
                False,
            )

    def test_has_ip_rejects_other_values(self):
        with self.assertRaisesMessage(ValueError, 'has_ip 仅支持 true 或 false'):
            cmdb_interface_ops.normalize_list_params({'has_ip': 'maybe'})

    def test_page_bounds(self):
        with self.assertRaisesMessage(ValueError, '页码必须大于等于 1'):
            cmdb_interface_ops.normalize_list_params({'page': '0'})
        with self.assertRaisesMessage(ValueError, '页码必须是整数'):
            cmdb_interface_ops.normalize_list_params({'page': 'x'})
        params = cmdb_interface_ops.normalize_list_params({'page_size': '5000'})
        self.assertEqual(params['page_size'], cmdb_interface_ops.MAX_PAGE_SIZE)

    def test_long_search_rejected(self):
        with self.assertRaisesMessage(ValueError, '关键词不能超过'):
            cmdb_interface_ops.normalize_list_params({'search': 'x' * 129})


class ProjectPageTests(SimpleTestCase):
    def test_whitelist_projection_drops_secret_columns(self):
        data = cmdb_interface_ops.project_page(_engine_page())
        item = data['items'][0]
        self.assertEqual(set(item), set(cmdb_interface_ops.INTERFACE_FIELDS))
        self.assertNotIn('secret_token', item)
        self.assertNotIn('snmp_community', item)
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['summary']['with_ip'], 1)
        self.assertEqual(data['device_options'][0]['value'], 'device-1')

    def test_bare_list_is_tolerated(self):
        data = cmdb_interface_ops.project_page([_engine_item()])
        self.assertEqual(data['total'], 1)
        self.assertEqual(data['page'], 1)
        self.assertEqual(data['summary']['oper_up'], 1)
        self.assertEqual(data['device_options'], [])

    def test_missing_role_defaults_to_unclassified(self):
        data = cmdb_interface_ops.project_page(
            _engine_page([_engine_item(interface_role=None)]),
        )
        self.assertEqual(data['items'][0]['interface_role'], 'unclassified')


class NormalizeProfilePayloadTests(SimpleTestCase):
    def test_requires_at_least_one_field(self):
        with self.assertRaisesMessage(ValueError, '至少提交一个监控阈值字段'):
            cmdb_interface_ops.normalize_profile_payload({})
        with self.assertRaisesMessage(ValueError, '至少提交一个监控阈值字段'):
            cmdb_interface_ops.normalize_profile_payload(
                {'interface_role': '', 'utilization_warn_pct': None},
            )

    def test_role_enum(self):
        self.assertEqual(
            cmdb_interface_ops.normalize_profile_payload(
                {'interface_role': 'UPLINK'},
            ),
            {'interface_role': 'uplink'},
        )
        with self.assertRaisesMessage(ValueError, '接口角色仅支持'):
            cmdb_interface_ops.normalize_profile_payload({'interface_role': 'core'})

    def test_percent_range(self):
        for value in (-1, 101, 'abc', True):
            with self.assertRaisesMessage(ValueError, '0 到 100'):
                cmdb_interface_ops.normalize_profile_payload(
                    {'utilization_warn_pct': value},
                )

    def test_ordering_required_when_all_three_supplied(self):
        with self.assertRaisesMessage(ValueError, '告警 < 高水位 < 严重'):
            cmdb_interface_ops.normalize_profile_payload({
                'utilization_warn_pct': 90,
                'utilization_high_pct': 75,
                'utilization_critical_pct': 60,
            })

    def test_partial_thresholds_skip_ordering(self):
        self.assertEqual(
            cmdb_interface_ops.normalize_profile_payload(
                {'utilization_critical_pct': '95'},
            ),
            {'utilization_critical_pct': 95.0},
        )


class CmdbInterfaceListViewTests(SimpleTestCase):
    def test_list_passes_filters_and_projects(self):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_cmdb_interfaces',
            return_value=_engine_page(),
        ) as service:
            response = CmdbInterfaceListView().get(_request({
                'has_ip': 'true', 'device_id': 'device-1', 'search': 'eth',
                'page': '2', 'page_size': '10',
            }))
        kwargs = service.call_args.kwargs
        self.assertIs(kwargs['has_ip'], True)
        self.assertEqual(kwargs['device_id'], 'device-1')
        self.assertEqual(kwargs['search'], 'eth')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 10)
        self.assertEqual(set(response.data), {
            'items', 'total', 'page', 'page_size', 'total_pages',
            'summary', 'device_options',
        })

    def test_list_does_not_write_event_wall(self):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_cmdb_interfaces',
            return_value=_engine_page(),
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            CmdbInterfaceListView().get(_request())
        self.assertFalse(mirror.called)
        self.assertEqual(conn.calls, [])

    def test_list_invalid_has_ip_returns_400(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_cmdb_interfaces',
        ) as service:
            with self.assertRaisesMessage(ValidationError, 'has_ip 仅支持 true 或 false'):
                CmdbInterfaceListView().get(_request({'has_ip': 'maybe'}))
        self.assertFalse(service.called)


class CmdbInterfaceMonitoringProfileViewTests(SimpleTestCase):
    def _profile(self, **overrides):
        profile = {
            'id': 'interface-1',
            'device_id': 'device-1',
            'interface_name': 'Ethernet1/1',
            'interface_role': 'uplink',
            'utilization_warn_pct': 60,
            'utilization_high_pct': 75,
            'utilization_critical_pct': 90,
            'secret_token': 'must-not-leak',
        }
        profile.update(overrides)
        return profile

    def test_patch_success_echoes_thresholds_and_mirrors_event(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.update_interface_monitoring_profile',
            return_value=self._profile(),
        ) as service, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = CmdbInterfaceMonitoringProfileView().patch(
                _request(data={
                    'interface_role': 'uplink',
                    'utilization_warn_pct': 60,
                    'utilization_high_pct': 75,
                    'utilization_critical_pct': 90,
                }),
                interface_id='interface-1',
            )
        self.assertEqual(service.call_args.args[1], 'interface-1')
        self.assertEqual(
            set(response.data),
            {
                'id', 'device_id', 'interface_name', 'interface_role',
                'utilization_warn_pct', 'utilization_high_pct',
                'utilization_critical_pct',
            },
        )
        self.assertNotIn('secret_token', response.data)
        self.assertTrue(mirror.called)
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'netops.cmdb.interface_monitoring_profile')
        self.assertEqual(kwargs['resource_id'], 'interface-1')
        self.assertIn('上联', kwargs['summary'])

    def test_patch_not_found_returns_404_and_mirrors_failure(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.update_interface_monitoring_profile',
            side_effect=ValueError('Interface interface-9 not found'),
        ), mock.patch.object(network_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(NotFound, '接口不存在'):
                CmdbInterfaceMonitoringProfileView().patch(
                    _request(data={'utilization_warn_pct': 55}),
                    interface_id='interface-9',
                )
        self.assertTrue(failure.called)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.cmdb.interface_monitoring_profile',
        )

    def test_patch_validation_error_does_not_call_engine(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.update_interface_monitoring_profile',
        ) as service:
            with self.assertRaisesMessage(ValidationError, '至少提交一个监控阈值字段'):
                CmdbInterfaceMonitoringProfileView().patch(
                    _request(data={}), interface_id='interface-1',
                )
        self.assertFalse(service.called)
