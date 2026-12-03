"""拓扑物理链路清单接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services import rack_scope_service as engine_scope
from netops.engine.services import topology_graph_service as engine_graph
from netops.engine.services import topology_service as engine_topology
from netops.monitoring import topology_links_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import TopologyViewSet

SCOPE = 'netops.engine.services.rack_scope_service.allowed_resource_scope'
URL = '/api/netops/topology/links/'
EMPTY_UNMANAGED = {'unmanaged_nodes': [], 'unmanaged_links': [], 'resolved_links': []}
DEFAULT_SCOPE = object()

DEVICES = [
    {'id': 'd1', 'platform': 'ios', 'device_category': '', 'role': 'core'},
    {'id': 'd2', 'platform': 'nxos', 'device_category': '', 'role': 'access'},
    {'id': 'srv1', 'platform': 'linux', 'device_category': 'server', 'role': 'server'},
]


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, devices=None, rack=None, rack_devices=None):
        self.devices = list(DEVICES if devices is None else devices)
        self.rack = rack
        self.rack_devices = list(rack_devices or [])
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT R.*'):
            return _Result([self.rack] if self.rack else [])
        if text.startswith('SELECT DISTINCT D.ID'):
            return _Result([{'id': item} for item in self.rack_devices])
        if text.startswith('SELECT D.ID, D.PLATFORM'):
            return _Result(self.devices)
        return _Result()


@contextmanager
def _connection(conn=None):
    yield conn or _Conn()


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        data={},
        query_params=params or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _link(**overrides):
    item = {
        'id': 'l1',
        'link_key': 'k1',
        'link_kind': 'physical',
        'source_device_id': 'd1',
        'source_hostname': 'sw1',
        'source_port': 'Gi0/1',
        'source_port_normalized': 'gi0/1',
        'target_device_id': 'd2',
        'target_hostname': 'sw2',
        'target_port': 'Gi0/2',
        'target_port_normalized': 'gi0/2',
        'source_site_id': 'site-1',
        'target_site_id': 'site-1',
        'source_site_name': '站点一',
        'target_site_name': '站点一',
        'discovery_source': 'lldp',
        'confidence': 0.9,
        'status': 'up',
        'operational_state': 'up',
        'evidence_count': 2,
        'is_inferred': 0,
        'members': [],
        'last_seen': '2026-12-03T10:00:00+00:00',
        'metadata_json': '{"raw": "secret"}',
        'tenant_id': 'tenant-a',
        'match_candidates_json': '[]',
    }
    item.update(overrides)
    return item


def _call(
    params=None,
    user=None,
    conn=None,
    *,
    scope=DEFAULT_SCOPE,
    links=None,
    physical=None,
    unmanaged=None,
    node_meta=None,
    collection=None,
    current_links=None,
    decorate=None,
    site_check=None,
    rack_check=None,
):
    conn = _Conn() if conn is None else conn
    if scope is DEFAULT_SCOPE:
        scope = SimpleNamespace(tenant_id='tenant-a', site_ids=('site-1',))
    if current_links is None:
        current_links = mock.Mock(return_value=list(links or []))
    if decorate is None:
        decorate = mock.Mock(side_effect=lambda items: [dict(item) for item in items])
    unmanaged_mock = mock.Mock(return_value=EMPTY_UNMANAGED if unmanaged is None else unmanaged)
    site_mock = site_check or mock.Mock(return_value=None)
    rack_mock = rack_check or mock.Mock(return_value=None)
    metadata_mock = mock.Mock(return_value=node_meta or {})
    collection_mock = mock.Mock(return_value=collection or {})
    physical_mock = mock.Mock(return_value=list(physical or []))
    actor = {'id': 'u1', 'username': 'tester', 'tenant_id': 'tenant-a'} if user is None else user
    with mock.patch(SCOPE, return_value=scope), \
            mock.patch.object(engine_topology, 'get_current_links', current_links), \
            mock.patch.object(engine_graph, 'get_physical_links', physical_mock), \
            mock.patch.object(engine_topology, 'get_unmanaged_neighbors', unmanaged_mock), \
            mock.patch.object(engine_topology, 'decorate_topology_link_evidence', decorate), \
            mock.patch.object(engine_topology, 'get_topology_node_metadata', metadata_mock), \
            mock.patch.object(engine_topology, 'get_topology_collection_status', collection_mock), \
            mock.patch.object(engine_scope, 'enforce_site', site_mock), \
            mock.patch.object(engine_scope, 'enforce_loaded_rack', rack_mock):
        payload = topology_links_ops.list_links(conn, actor, params or {})
    return payload, {
        'conn': conn,
        'scope': scope,
        'current_links': current_links,
        'physical': physical_mock,
        'unmanaged': unmanaged_mock,
        'decorate': decorate,
        'metadata': metadata_mock,
        'collection': collection_mock,
        'site': site_mock,
        'rack': rack_mock,
    }


class RouteTests(SimpleTestCase):
    def test_links_route_reverses(self):
        self.assertEqual(reverse('netops-topology-links'), URL)

    def test_links_requires_topology_view(self):
        self.assertEqual(
            TopologyViewSet.rbac_permissions['links'], 'netops.topology.view',
        )


class NormalizeTests(SimpleTestCase):
    def test_limit_defaults_to_none(self):
        self.assertIsNone(topology_links_ops.normalize_limit(None))
        self.assertIsNone(topology_links_ops.normalize_limit(''))

    def test_limit_accepts_bounded_integer(self):
        self.assertEqual(topology_links_ops.normalize_limit('1'), 1)
        self.assertEqual(topology_links_ops.normalize_limit(20000), 20000)

    def test_limit_rejects_invalid_values(self):
        for value in (0, 20001, 'abc', True, 2.5):
            with self.assertRaisesMessage(ValueError, 'limit'):
                topology_links_ops.normalize_limit(value)

    def test_include_stale_accepts_common_truthy_values(self):
        for value in (True, 'true', '1', 'yes', 'on', ' TRUE '):
            self.assertTrue(topology_links_ops.normalize_include_stale(value))
        for value in (False, '', None, 'false', '0', 'no'):
            self.assertFalse(topology_links_ops.normalize_include_stale(value))

    def test_site_and_rack_ids_are_bounded(self):
        self.assertEqual(topology_links_ops.normalize_site_id(' site-1 '), 'site-1')
        self.assertIsNone(topology_links_ops.normalize_rack_id(''))
        with self.assertRaisesMessage(ValueError, 'site_id 不能超过'):
            topology_links_ops.normalize_site_id('s' * 129)
        with self.assertRaisesMessage(ValueError, 'rack_id 不能超过'):
            topology_links_ops.normalize_rack_id('r' * 129)


class ListLinksTests(SimpleTestCase):
    def test_returns_authorized_links_and_annotations(self):
        payload, mocks = _call(
            links=[_link()],
            node_meta={'d1': {'role_identity': 'CORE', 'topology_node_type': 'DEVICE', 'layout_override': {'x': 1}}},
            collection={'d1': {'topology_collection_status': 'failed'}, 'd2': 'bad'},
        )
        mocks['current_links'].assert_called_once_with(
            limit=None, site_id=None, device_ids=['d1', 'd2'], include_stale=False,
        )
        self.assertEqual(payload['graph_read_model'], 'legacy_topology_links_aggregation')
        self.assertFalse(payload['truncated'])
        self.assertIsNone(payload['limit'])
        self.assertEqual([item['id'] for item in payload['links']], ['l1'])
        self.assertEqual(payload['node_metadata'], {
            'd1': {
                'role_identity': 'CORE',
                'topology_node_type': 'DEVICE',
                'layout_override': {'x': 1},
            },
        })
        self.assertEqual(payload['device_collection_status'], {
            'd1': {'topology_collection_status': 'failed'},
        })

    def test_missing_scope_falls_back_to_all_network_devices(self):
        _payload, mocks = _call(scope=None)
        self.assertEqual(
            mocks['current_links'].call_args.kwargs['device_ids'], ['d1', 'd2'],
        )

    def test_empty_site_scope_returns_no_links(self):
        payload, mocks = _call(scope=SimpleNamespace(tenant_id='tenant-a', site_ids=()))
        mocks['current_links'].assert_called_once_with(
            limit=None, site_id=None, device_ids=[], include_stale=False,
        )
        mocks['unmanaged'].assert_not_called()
        self.assertEqual(payload['links'], [])

    def test_site_scope_is_enforced(self):
        site_mock = mock.Mock(side_effect=PermissionError('没有访问该站点的拓扑权限。'))
        with self.assertRaisesMessage(PermissionError, '没有访问该站点的拓扑权限'):
            _call(params={'site_id': 'site-9'}, site_check=site_mock)
        self.assertEqual(site_mock.call_args.args[2], 'site-9')
        self.assertEqual(site_mock.call_args.args[3], 'view')

    def test_missing_rack_is_not_found(self):
        with self.assertRaisesMessage(LookupError, '机架不存在'):
            _call(params={'rack_id': 'R-404'})

    def test_rack_devices_intersect_authorized_scope(self):
        conn = _Conn(rack={'id': 'rack-1', 'rack_code': 'R-01'}, rack_devices=['d1', 'd3'])
        _payload, mocks = _call(params={'rack_id': 'R-01'}, conn=conn)
        self.assertEqual(mocks['current_links'].call_args.kwargs['device_ids'], ['d1'])
        mocks['rack'].assert_called_once()

    def test_rack_scope_skips_unmanaged_neighbors(self):
        conn = _Conn(rack={'id': 'rack-1', 'rack_code': 'R-01'}, rack_devices=['d1'])
        _payload, mocks = _call(params={'rack_id': 'R-01'}, conn=conn)
        mocks['unmanaged'].assert_not_called()

    def test_explicit_limit_truncates_and_flags(self):
        payload, _mocks = _call(params={'limit': '2'}, links=[_link(id='l1'), _link(id='l2'), _link(id='l3')])
        self.assertEqual(len(payload['links']), 2)
        self.assertTrue(payload['truncated'])
        self.assertEqual(payload['limit'], 2)

    def test_limit_below_result_count_is_not_truncated(self):
        payload, _mocks = _call(params={'limit': '5'}, links=[_link()])
        self.assertFalse(payload['truncated'])

    def test_invalid_limit_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'limit 必须在'):
            _call(params={'limit': '0'})

    def test_include_stale_is_forwarded(self):
        _payload, mocks = _call(params={'include_stale': 'true'})
        self.assertTrue(mocks['current_links'].call_args.kwargs['include_stale'])

    def test_read_model_error_falls_back_to_physical_graph(self):
        payload, mocks = _call(
            current_links=mock.Mock(side_effect=RuntimeError('read model unavailable')),
            physical=[_link(id='l9', link_key='k9')],
        )
        self.assertEqual(payload['graph_read_model'], 'evidence_graph_fallback')
        self.assertEqual([item['id'] for item in payload['links']], ['l9'])
        self.assertEqual(mocks['physical'].call_args.kwargs['tenant_id'], 'tenant-a')

    def test_empty_read_model_falls_back_to_physical_graph(self):
        payload, _mocks = _call(links=[], physical=[_link(id='l9', link_key='k9')])
        self.assertEqual(payload['graph_read_model'], 'evidence_graph_physical_fallback')
        self.assertEqual([item['id'] for item in payload['links']], ['l9'])

    def test_resolved_links_merge_and_deduplicate(self):
        payload, _mocks = _call(
            links=[_link(id='l1', link_key='k1')],
            unmanaged={
                'unmanaged_nodes': [],
                'unmanaged_links': [],
                'resolved_links': [
                    _link(id='l1', link_key='k1'),
                    _link(id='l2', link_key='k2'),
                ],
            },
        )
        self.assertEqual([item['id'] for item in payload['links']], ['l1', 'l2'])

    def test_resolved_links_outside_scope_are_dropped(self):
        payload, _mocks = _call(
            unmanaged={
                'unmanaged_nodes': [],
                'unmanaged_links': [],
                'resolved_links': [_link(id='l9', link_key='k9', target_device_id='d9')],
            },
        )
        self.assertEqual(payload['links'], [])

    def test_link_projection_drops_internal_fields(self):
        payload, _mocks = _call(links=[_link(
            members=[{'source': {'device_id': 'd1'}}],
            evidence_status='bidirectional_confirmed',
            source_collection_evidence={'state': 'complete'},
        )])
        link = payload['links'][0]
        for field in ('metadata_json', 'tenant_id', 'match_candidates_json'):
            self.assertNotIn(field, link)
        self.assertEqual(link['evidence_status'], 'bidirectional_confirmed')
        self.assertEqual(link['source_collection_evidence'], {'state': 'complete'})
        self.assertEqual(link['members'], [{'source': {'device_id': 'd1'}}])

    def test_decorate_failure_returns_raw_links(self):
        payload, _mocks = _call(
            links=[_link()],
            decorate=mock.Mock(side_effect=RuntimeError('snapshot table missing')),
        )
        self.assertEqual([item['id'] for item in payload['links']], ['l1'])

    def test_unmanaged_nodes_are_projected(self):
        payload, _mocks = _call(unmanaged={
            'unmanaged_nodes': [{
                'id': 'unmanaged::x',
                'hostname': 'unmanaged-sw-1',
                'ip_address': '10.0.0.9',
                'status': 'unmanaged',
                'is_unmanaged': True,
                'observation_count': 3,
                'protocols': ['lldp'],
                'connected_device_ids': ['d1'],
                'match_reason_code': 'no_unique_identity_match',
                'raw_payload_json': '{"secret": 1}',
            }],
            'unmanaged_links': [_link(id='u1', link_key='uk1', target_device_id='unmanaged::x')],
            'resolved_links': [],
        })
        node = payload['unmanaged_nodes'][0]
        self.assertEqual(node['hostname'], 'unmanaged-sw-1')
        self.assertEqual(node['observation_count'], 3)
        self.assertNotIn('raw_payload_json', node)
        self.assertEqual([item['id'] for item in payload['unmanaged_links']], ['u1'])


class ViewTests(SimpleTestCase):
    def _call_view(self, params=None, **patch_kwargs):
        view = TopologyViewSet()
        request = _request(params)
        with mock.patch.object(TopologyViewSet, 'netops_user', return_value={'id': 'u1'}):
            with mock.patch.object(monitoring_views, 'engine_connection', lambda: _connection()):
                with mock.patch.object(topology_links_ops, 'list_links', **patch_kwargs) as function:
                    response = view.links(request)
        return response, function

    def test_view_returns_ops_payload(self):
        expected = {'links': [], 'truncated': False, 'limit': None}
        response, function = self._call_view(return_value=expected)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, expected)
        self.assertEqual(function.call_args.args[2], {})

    def test_view_maps_value_error_to_400(self):
        with self.assertRaisesMessage(ValidationError, 'limit 必须在'):
            self._call_view(side_effect=ValueError('limit 必须在 1–20000 之间。'))

    def test_view_maps_permission_error_to_403(self):
        with self.assertRaisesMessage(PermissionDenied, '没有访问该站点的拓扑权限'):
            self._call_view(side_effect=PermissionError('没有访问该站点的拓扑权限。'))

    def test_view_maps_lookup_error_to_404(self):
        with self.assertRaisesMessage(NotFound, '机架不存在'):
            self._call_view(side_effect=LookupError('机架不存在。'))
