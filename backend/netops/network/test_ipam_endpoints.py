"""IPAM 当前发现终端清单接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_endpoint_ops, ipam_endpoint_views
from netops.network.ipam_endpoint_views import (
    IpamEndpointDetailView,
    IpamEndpointListView,
)

AUTHORIZE = 'netops.engine.core.rbac.authorize_resource'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, sites=None, prefixes=None, endpoints=None):
        self.sites = sites or []
        self.prefixes = prefixes or []
        self.endpoints = endpoints or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'FROM SITES' in text and 'NETWORK_ENDPOINTS' not in text:
            return _Result(self.sites)
        if 'FROM PREFIXES' in text:
            return _Result(self.prefixes)
        if 'NETWORK_ENDPOINTS' in text:
            return _Result(self.endpoints)
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data={},
        user=SimpleNamespace(
            get_username=lambda: 'tester', username='tester',
        ),
    )


def _fake_service(items=None, total=0, detail=None):
    payload = {
        'items': items or [],
        'total': total,
        'page': 1,
        'page_size': 20,
        'has_more': False,
        'summary': {
            'discovered_ip_count': 3,
            'distinct_ip_count': 2,
            'access_host_ip_count': 1,
            'registered_count': 1,
            'coverage_status': 'partial',
        },
        'sites': [{'id': 'site-1', 'name': '总部'}],
        'vrfs': [{'id': '', 'name': '全局/默认'}],
        'devices': [{'id': 'device-1', 'name': 'sw-1'}],
        'network_scope': 'all',
    }
    return SimpleNamespace(
        list_current_discovered_endpoints=mock.Mock(return_value=payload),
        get_current_discovered_endpoint=mock.Mock(return_value=detail),
    )


def _item(**overrides):
    payload = {
        'id': 'obs-1',
        'observation_id': 'obs-1',
        'ip': '192.0.2.20',
        'mac': 'aa:bb:cc:dd:ee:ff',
        'tenant_id': 'tenant-1',
        'site_id': 'site-1',
        'site_name': '总部',
        'vrf_id': '',
        'vrf_name': '全局/默认',
        'vrf_context_status': 'explicit_global',
        'scope_status': 'resolved',
        'registration_status': 'unregistered',
        'ipam_scope_status': 'unmatched',
        'endpoint_class': 'access_host',
        'endpoint_class_reason': 'same_device_vlan_fdb_access',
        'evidence_status': 'recent',
        'timestamp_status': 'valid',
        'observed_at': '2026-12-03T08:00:00+00:00',
        'source_device_id': 'device-1',
        'source_device_name': 'sw-1',
        'source_type': 'arp',
        'observation_source': 'arp',
        'coverage_complete': True,
        'coverage_status': 'complete',
        'ip_mac_conflict': False,
        'mac_mismatch': False,
        'calibration_safe': False,
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_list_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-endpoint-list'),
            '/api/netops/ipam/endpoints/',
        )

    def test_detail_route_is_reversible(self):
        self.assertEqual(
            reverse(
                'netops-ipam-endpoint-detail',
                kwargs={'observation_id': 'obs-1'},
            ),
            '/api/netops/ipam/endpoints/obs-1/',
        )

    def test_views_require_ipam_view(self):
        for view in (IpamEndpointListView, IpamEndpointDetailView):
            self.assertEqual(view.required_permissions, ('netops.ipam.view',))
            self.assertEqual(view.netops_module, 'ipam')

    def test_router_prefix_set_unchanged(self):
        from netops.network.urls import router

        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertIn('ipam-subnets', prefixes)
        self.assertNotIn('ipam-endpoints', prefixes)


class ParamTests(SimpleTestCase):
    def test_page_bounds(self):
        self.assertEqual(ipam_endpoint_ops.page_params({}), (1, 20))
        self.assertEqual(
            ipam_endpoint_ops.page_params({'page': '2', 'page_size': '100'}),
            (2, 100),
        )
        for value in ('0', 'abc'):
            with self.assertRaisesMessage(ValueError, 'page'):
                ipam_endpoint_ops.page_params({'page': value})
        for value in ('0', '101', 'abc'):
            with self.assertRaisesMessage(ValueError, 'page_size'):
                ipam_endpoint_ops.page_params({'page_size': value})

    def test_enum_choices(self):
        self.assertEqual(
            ipam_endpoint_ops._choice({}, 'kind', ipam_endpoint_ops.KINDS, 'kind'),
            'all',
        )
        self.assertEqual(
            ipam_endpoint_ops._choice(
                {'evidence_status': 'RECENT'},
                'evidence_status', ipam_endpoint_ops.EVIDENCE_STATUSES,
                'evidence_status',
            ),
            'recent',
        )
        with self.assertRaisesMessage(ValueError, 'kind'):
            ipam_endpoint_ops._choice(
                {'kind': 'dns'}, 'kind', ipam_endpoint_ops.KINDS, 'kind',
            )
        with self.assertRaisesMessage(ValueError, 'endpoint_class'):
            ipam_endpoint_ops._choice(
                {'endpoint_class': 'server'}, 'endpoint_class',
                ipam_endpoint_ops.ENDPOINT_CLASSES, 'endpoint_class',
            )

    def test_query_text_prefers_q(self):
        self.assertEqual(
            ipam_endpoint_ops._query_text({'q': ' sw-1 ', 'keyword': 'x'}, 'q', 'keyword'),
            'sw-1',
        )
        self.assertEqual(
            ipam_endpoint_ops._query_text({'keyword': 'x'}, 'q', 'keyword'),
            'x',
        )


class ScopeTests(SimpleTestCase):
    def test_global_admin_is_unrestricted(self):
        conn = _Conn()
        self.assertIsNone(ipam_endpoint_ops._visible_scopes(
            conn, {'role': 'Administrator', 'tenant_id': ''},
        ))
        self.assertIsNone(ipam_endpoint_ops._visible_scopes(
            conn, {
                'role': 'Administrator', 'tenant_id': 'tenant-1',
                'role_profile': 'System Administrator',
            },
        ))

    def test_scoped_user_keeps_authorized_sites(self):
        conn = _Conn(
            sites=[{'id': 'site-1', 'tenant_id': 'tenant-1'}],
            prefixes=[{'tenant_id': 'tenant-1', 'site_id': 'site-2'}],
            endpoints=[{'tenant_id': 'tenant-1', 'site_id': 'site-3'}],
        )

        def _allow(user, resource_type, action, *, tenant_id=None, site_id=None):
            return site_id in {None, 'site-1', 'site-2'}

        with mock.patch(AUTHORIZE, side_effect=_allow):
            scopes = ipam_endpoint_ops._visible_scopes(
                conn, {'role': 'Operator', 'tenant_id': 'tenant-1', 'id': 'u1'},
            )
        self.assertEqual(
            scopes, {('tenant-1', 'site-1'), ('tenant-1', 'site-2')},
        )

    def test_missing_candidate_tables_fall_back_to_default_site(self):
        class _Broken:
            def execute(self, sql, params=()):
                raise RuntimeError('no such table')

        with mock.patch(AUTHORIZE, return_value=True):
            scopes = ipam_endpoint_ops._visible_scopes(
                _Broken(), {'role': 'Viewer', 'tenant_id': 'tenant-1', 'id': 'u1'},
            )
        self.assertEqual(scopes, {('tenant-default', '')})


class ListTests(SimpleTestCase):
    def _list(self, params=None, service=None, visible=None):
        service = service or _fake_service(items=[_item()], total=1)
        with mock.patch.object(
            ipam_endpoint_ops, '_service', return_value=service,
        ), mock.patch.object(
            ipam_endpoint_ops, '_visible_scopes', return_value=visible,
        ):
            payload = ipam_endpoint_ops.list_endpoints(
                _Conn(), {'role': 'Viewer'}, params or {},
            )
        return payload, service

    def test_list_projects_whitelist(self):
        payload, _service_mock = self._list()
        item = payload['items'][0]
        self.assertNotIn('tenant_id', item)
        self.assertEqual(item['ip'], '192.0.2.20')
        self.assertEqual(item['endpoint_class'], 'access_host')
        self.assertTrue(item['coverage_complete'])
        self.assertFalse(item['ip_mac_conflict'])
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['summary']['discovered_ip_count'], 3)
        self.assertEqual(payload['summary']['coverage_status'], 'partial')
        self.assertEqual(payload['sites'], [{'id': 'site-1', 'name': '总部'}])
        self.assertFalse(payload['scope_limited'])
        self.assertTrue(payload['generated_at'])

    def test_list_passes_filters_and_scope(self):
        _payload, service = self._list(
            {
                'site_id': 'site-1', 'vrf_id': '__unknown__',
                'device_id': 'device-1', 'q': 'sw',
                'kind': 'ip', 'evidence_status': 'recent',
                'registration_status': 'unregistered',
                'endpoint_class': 'terminal', 'page': '2', 'page_size': '50',
            },
            visible={('tenant-1', 'site-1')},
        )
        kwargs = service.list_current_discovered_endpoints.call_args.kwargs
        self.assertEqual(kwargs['site_id'], 'site-1')
        self.assertEqual(kwargs['vrf_id'], '__unknown__')
        self.assertEqual(kwargs['device_id'], 'device-1')
        self.assertEqual(kwargs['q'], 'sw')
        self.assertEqual(kwargs['kind'], 'ip')
        self.assertEqual(kwargs['evidence_status'], 'recent')
        self.assertEqual(kwargs['registration_status'], 'unregistered')
        self.assertEqual(kwargs['endpoint_class'], 'terminal')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 50)
        self.assertEqual(kwargs['visible_scopes'], {('tenant-1', 'site-1')})

    def test_list_scope_limited_flag(self):
        payload, _service_mock = self._list(
            visible={('tenant-1', 'site-1')},
        )
        self.assertTrue(payload['scope_limited'])

    def test_out_of_scope_site_is_404(self):
        with self.assertRaisesMessage(LookupError, '发现证据不存在'):
            self._list(
                {'site_id': 'site-9'}, visible={('tenant-1', 'site-1')},
            )

    def test_invalid_enum_raises_value_error(self):
        with self.assertRaisesMessage(ValueError, 'network_scope'):
            self._list({'network_scope': 'internet'})


class DetailTests(SimpleTestCase):
    def _detail(self, detail, visible=None):
        service = _fake_service(detail=detail)
        with mock.patch.object(
            ipam_endpoint_ops, '_service', return_value=service,
        ), mock.patch.object(
            ipam_endpoint_ops, '_visible_scopes', return_value=visible,
        ):
            return ipam_endpoint_ops.get_endpoint(
                _Conn(), {'role': 'Viewer'}, 'obs-1',
            ), service

    def test_detail_projects_item_and_observations(self):
        detail = _item(
            source_evidence_count=2,
            observations=[
                {
                    'observation_id': 'obs-1',
                    'source_type': 'arp',
                    'source_device_id': 'device-1',
                    'ip': '192.0.2.20',
                    'mac': 'aa:bb:cc:dd:ee:ff',
                    'source_run_id': 'run-secret',
                    'source_identity_key': 'hash',
                    'coverage_complete': True,
                },
            ],
        )
        payload, service = self._detail(detail)
        service.get_current_discovered_endpoint.assert_called_once_with(
            'obs-1', visible_scopes=None,
        )
        self.assertNotIn('tenant_id', payload)
        self.assertEqual(payload['source_evidence_count'], 2)
        observation = payload['observations'][0]
        self.assertNotIn('source_run_id', observation)
        self.assertNotIn('source_identity_key', observation)
        self.assertEqual(observation['ip'], '192.0.2.20')
        self.assertTrue(observation['coverage_complete'])

    def test_missing_observation_is_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '发现证据不存在'):
            self._detail(None)

    def test_out_of_scope_observation_is_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '发现证据不存在'):
            self._detail(_item(site_id='site-9'), visible={('tenant-1', 'site-1')})


class ViewTests(SimpleTestCase):
    def test_list_view_success(self):
        payload = {'items': [], 'total': 0}
        with mock.patch.object(
            ipam_endpoint_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            ipam_endpoint_ops, 'list_endpoints', return_value=payload,
        ) as run, mock.patch.object(
            IpamEndpointListView, 'netops_user', return_value={},
        ):
            response = IpamEndpointListView().get(_request({'kind': 'ip'}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(run.call_args.args[2].get('kind'), 'ip')

    def test_detail_view_not_found_maps_to_404(self):
        with mock.patch.object(
            ipam_endpoint_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            ipam_endpoint_ops, 'get_endpoint',
            side_effect=LookupError('发现证据不存在。'),
        ), mock.patch.object(
            IpamEndpointDetailView, 'netops_user', return_value={},
        ):
            with self.assertRaisesMessage(NotFound, '发现证据不存在'):
                IpamEndpointDetailView().get(_request(), observation_id='obs-1')

    def test_list_view_invalid_enum_maps_to_400(self):
        with mock.patch.object(
            ipam_endpoint_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            ipam_endpoint_ops, 'list_endpoints',
            side_effect=ValueError('kind 仅支持：all、ip、mac。'),
        ), mock.patch.object(
            IpamEndpointListView, 'netops_user', return_value={},
        ):
            with self.assertRaisesMessage(ValidationError, 'kind'):
                IpamEndpointListView().get(_request({'kind': 'dns'}))
