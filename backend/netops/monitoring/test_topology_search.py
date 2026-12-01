"""拓扑节点检索与路径追踪单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import topology_graph_ops
from netops.monitoring.views import TopologyViewSet


def _node(node_id, name, node_type='DEVICE', metadata=None):
    return {
        'id': node_id,
        'node_type': node_type,
        'display_name': name,
        'canonical_key': f'device:{node_id}',
        'device_id': node_id if node_type == 'DEVICE' else '',
        'site_id': 'site-1',
        'role_identity': 'core',
        'status': 'active',
        'metadata': metadata or {},
        'last_seen': '2026-12-01T00:00:00Z',
    }


def _edge(edge_id, source, target, relation_type='L2_NEIGHBOR'):
    return {
        'id': edge_id,
        'source_node_id': source,
        'target_node_id': target,
        'source_interface': 'Gi0/1',
        'target_interface': 'Gi0/2',
        'relation_type': relation_type,
        'semantic_relation': '',
        'status': 'active',
        'is_manual': False,
        'evidence_count': 2,
    }


GRAPH = {
    'nodes': [
        _node('core-1', 'Core-SW-01', metadata={'management_ip': '192.0.2.1'}),
        _node('access-1', 'Access-SW-01', metadata={'management_ip': '192.0.2.2'}),
        _node('access-2', 'Access-SW-02', metadata={'mac': 'aa:bb:cc:dd:ee:ff'}),
        _node('endpoint-1', 'pc-001', node_type='ENDPOINT'),
    ],
    'edges': [
        _edge('edge-1', 'core-1', 'access-1'),
        _edge('edge-2', 'access-1', 'access-2'),
        _edge('edge-3', 'access-2', 'endpoint-1', 'ENDPOINT'),
    ],
}


class TopologySearchRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-topology-search'), '/api/netops/topology/search/',
        )
        self.assertEqual(
            reverse('netops-topology-find-path'), '/api/netops/topology/path/',
        )

    def test_search_route_resolves_to_action(self):
        match = resolve('/api/netops/topology/search/')
        self.assertIs(match.func.cls, TopologyViewSet)
        self.assertEqual(match.func.actions, {'get': 'search'})
        match = resolve('/api/netops/topology/path/')
        self.assertEqual(match.func.actions, {'post': 'find_path'})

    def test_permissions(self):
        self.assertEqual(
            TopologyViewSet.rbac_permissions['search'], 'netops.topology.view',
        )
        self.assertEqual(
            TopologyViewSet.rbac_permissions['find_path'], 'netops.topology.view',
        )


class SearchNodesTests(SimpleTestCase):
    def test_matches_name_and_metadata(self):
        by_name = topology_graph_ops.search_nodes(GRAPH, 'access', 10)
        self.assertEqual(by_name['results_count'], 2)
        self.assertEqual(
            [item['id'] for item in by_name['nodes']], ['access-1', 'access-2'],
        )
        by_ip = topology_graph_ops.search_nodes(GRAPH, '192.0.2.2', 10)
        self.assertEqual(by_ip['nodes'][0]['id'], 'access-1')
        by_mac = topology_graph_ops.search_nodes(GRAPH, 'aa:bb:cc', 10)
        self.assertEqual(by_mac['nodes'][0]['id'], 'access-2')

    def test_limit_and_empty_query(self):
        limited = topology_graph_ops.search_nodes(GRAPH, 'access', 1)
        self.assertEqual(limited['results_count'], 1)
        self.assertEqual(
            topology_graph_ops.search_nodes(GRAPH, '   ', 10),
            {'query': '', 'results_count': 0, 'nodes': []},
        )

    def test_node_summary_hides_large_metadata(self):
        result = topology_graph_ops.search_nodes(GRAPH, 'Core-SW', 10)
        node = result['nodes'][0]
        self.assertNotIn('metadata', node)
        self.assertEqual(node['display_name'], 'Core-SW-01')


class FindPathTests(SimpleTestCase):
    def test_returns_interleaved_path(self):
        result = topology_graph_ops.find_path(GRAPH, 'core-1', 'endpoint-1')
        self.assertEqual(result['hops_count'], 4)
        self.assertEqual(
            [item['type'] for item in result['path']],
            ['node', 'edge', 'node', 'edge', 'node', 'edge', 'node'],
        )
        self.assertEqual(result['path'][0]['data']['id'], 'core-1')
        self.assertEqual(result['path'][-2]['data']['id'], 'edge-3')
        self.assertEqual(result['path'][-1]['data']['id'], 'endpoint-1')

    def test_reverse_direction_uses_same_hops(self):
        result = topology_graph_ops.find_path(GRAPH, 'endpoint-1', 'core-1')
        self.assertEqual(result['hops_count'], 4)
        self.assertEqual(
            [item['data']['id'] for item in result['path'] if item['type'] == 'node'],
            ['endpoint-1', 'access-2', 'access-1', 'core-1'],
        )

    def test_same_node_returns_single_hop(self):
        result = topology_graph_ops.find_path(GRAPH, 'core-1', 'core-1')
        self.assertEqual(result['hops_count'], 1)
        self.assertEqual(len(result['path']), 1)

    def test_unknown_node_and_no_path(self):
        with self.assertRaisesMessage(LookupError, '起始节点不存在'):
            topology_graph_ops.find_path(GRAPH, 'missing', 'core-1')
        with self.assertRaisesMessage(LookupError, '目标节点不存在'):
            topology_graph_ops.find_path(GRAPH, 'core-1', 'missing')
        isolated = {**GRAPH, 'nodes': [*GRAPH['nodes'], _node('lonely', 'Lonely-SW')]}
        with self.assertRaisesMessage(LookupError, '未找到可用路径'):
            topology_graph_ops.find_path(isolated, 'core-1', 'lonely')


class TopologySearchViewTests(SimpleTestCase):
    def test_search_validation(self):
        view = TopologyViewSet()
        with self.assertRaisesMessage(ValidationError, '请输入搜索关键词'):
            view.search(SimpleNamespace(query_params={}))
        with self.assertRaisesMessage(ValidationError, '不能超过 100'):
            view.search(SimpleNamespace(query_params={'q': 'x' * 101}))
        with self.assertRaisesMessage(ValidationError, 'limit 必须是整数'):
            view.search(SimpleNamespace(query_params={'q': 'core', 'limit': 'abc'}))

    def test_search_returns_graph_matches(self):
        view = TopologyViewSet()
        with mock.patch(
            'netops.engine.services.topology_graph_service.get_graph',
            return_value=GRAPH,
        ):
            response = view.search(
                SimpleNamespace(query_params={'q': 'Core-SW-01', 'limit': '5'}),
            )
        self.assertEqual(response.data['results_count'], 1)
        self.assertEqual(response.data['nodes'][0]['id'], 'core-1')

    def test_path_validation(self):
        view = TopologyViewSet()
        with self.assertRaisesMessage(ValidationError, '请提供起始节点与目标节点'):
            view.find_path(SimpleNamespace(data={'source': 'core-1'}))
        with self.assertRaisesMessage(ValidationError, '不能超过 200'):
            view.find_path(SimpleNamespace(data={
                'source': 'x' * 201, 'target': 'core-1',
            }))

    def test_path_returns_hops_and_translates_missing_path(self):
        view = TopologyViewSet()
        with mock.patch(
            'netops.engine.services.topology_graph_service.get_graph',
            return_value=GRAPH,
        ):
            response = view.find_path(
                SimpleNamespace(data={'source': 'core-1', 'target': 'endpoint-1'}),
            )
        self.assertEqual(response.data['hops_count'], 4)

        isolated = {**GRAPH, 'nodes': [*GRAPH['nodes'], _node('lonely', 'Lonely-SW')]}
        with mock.patch(
            'netops.engine.services.topology_graph_service.get_graph',
            return_value=isolated,
        ):
            with self.assertRaisesMessage(NotFound, '未找到可用路径'):
                view.find_path(
                    SimpleNamespace(data={'source': 'core-1', 'target': 'lonely'}),
                )