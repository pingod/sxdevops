"""拓扑站点卡片接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services import topology_service as engine_topology
from netops.monitoring import topology_site_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import TopologyViewSet

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
URL = '/api/netops/topology/sites/'

DEVICES = [
    {'id': 'd1', 'platform': 'ios', 'device_category': '', 'role': 'core'},
    {'id': 'd2', 'platform': 'nxos', 'device_category': '', 'role': 'access'},
    {'id': 'srv1', 'platform': 'linux', 'device_category': 'server', 'role': 'server'},
]
DEFAULT_SCOPE = object()


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        if text.startswith('SELECT D.ID, D.PLATFORM'):
            return _Result(DEVICES)
        return _Result()


@contextmanager
def _connection():
    yield _Conn()


def _request():
    return SimpleNamespace(
        method='GET',
        data={},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _card(**overrides):
    item = {
        'site_id': 'site-1',
        'site_code': 'SH-01',
        'site_name': '上海站点',
        'site_status': 'active',
        'device_count': 2,
        'online_devices': 1,
        'offline_devices': 1,
        'link_count': 3,
        'cross_site_links': 1,
        'stale_links': 0,
        'orphan_devices': 2,
        'last_discovery_at': '2026-12-03T10:00:00+00:00',
        'last_discovery_status': 'completed',
        'tenant_id': 'tenant-a',
        'site_aliases': ['SH'],
    }
    item.update(overrides)
    return item


def _call(user=None, scope=DEFAULT_SCOPE, cards=None):
    if scope is DEFAULT_SCOPE:
        scope = SimpleNamespace(tenant_id='tenant-a', site_ids=('site-1', 'site-2'))
    actor = {'id': 'u1', 'username': 'tester'} if user is None else user
    engine_mock = mock.Mock(return_value=list(cards or []))
    with mock.patch(SCOPE, return_value=scope), \
            mock.patch.object(engine_topology, 'get_topology_site_summaries', engine_mock):
        payload = topology_site_ops.list_sites(_Conn(), actor)
    return payload, engine_mock


class RouteTests(SimpleTestCase):
    def test_sites_route_reverses(self):
        self.assertEqual(reverse('netops-topology-sites'), URL)

    def test_sites_requires_topology_view(self):
        self.assertEqual(
            TopologyViewSet.rbac_permissions['sites'], 'netops.topology.view',
        )


class ProjectTests(SimpleTestCase):
    def test_projects_whitelist_and_coerces_counts(self):
        payload = topology_site_ops._project_card(_card(
            device_count='5', stale_links=-2, last_discovery_at=None,
        ))
        self.assertEqual(payload['device_count'], 5)
        self.assertEqual(payload['stale_links'], 0)
        self.assertEqual(payload['last_discovery_at'], '')
        self.assertNotIn('tenant_id', payload)
        self.assertNotIn('site_aliases', payload)

    def test_non_dict_card_is_skipped(self):
        self.assertIsNone(topology_site_ops._project_card('bad'))


class ListSitesTests(SimpleTestCase):
    def test_passes_scope_filters_and_projects_cards(self):
        payload, engine = _call(cards=[_card()])
        engine.assert_called_once_with(
            tenant_id='tenant-a',
            site_ids=['site-1', 'site-2'],
            device_ids=['d1', 'd2'],
        )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['site_name'], '上海站点')
        self.assertNotIn('tenant_id', payload['items'][0])

    def test_missing_scope_passes_no_tenant_or_site_filter(self):
        _payload, engine = _call(scope=None)
        self.assertIsNone(engine.call_args.kwargs['tenant_id'])
        self.assertIsNone(engine.call_args.kwargs['site_ids'])
        self.assertEqual(engine.call_args.kwargs['device_ids'], ['d1', 'd2'])

    def test_empty_site_scope_passes_empty_filter(self):
        _payload, engine = _call(scope=SimpleNamespace(tenant_id='tenant-a', site_ids=()))
        self.assertEqual(engine.call_args.kwargs['site_ids'], [])
        self.assertEqual(engine.call_args.kwargs['device_ids'], [])

    def test_non_list_engine_result_is_empty(self):
        payload, _engine = _call(cards=None)
        self.assertEqual(payload, {'items': [], 'total': 0})


class ViewTests(SimpleTestCase):
    def _call_view(self, **patch_kwargs):
        view = TopologyViewSet()
        request = _request()
        with mock.patch.object(TopologyViewSet, 'netops_user', return_value={'id': 'u1'}):
            with mock.patch.object(monitoring_views, 'engine_connection', lambda: _connection()):
                with mock.patch.object(topology_site_ops, 'list_sites', **patch_kwargs) as function:
                    response = view.sites(request)
        return response, function

    def test_view_returns_payload(self):
        expected = {'items': [], 'total': 0}
        response, function = self._call_view(return_value=expected)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, expected)
        self.assertEqual(function.call_args.args[1], {'id': 'u1'})

    def test_view_maps_validation_error_to_400(self):
        with self.assertRaises(ValidationError):
            self._call_view(side_effect=ValueError('参数不合法。'))

    def test_view_maps_permission_error_to_403(self):
        with self.assertRaisesMessage(PermissionDenied, '没有访问拓扑站点的权限'):
            self._call_view(side_effect=PermissionError('没有访问拓扑站点的权限。'))
