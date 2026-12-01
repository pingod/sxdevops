"""网络知识图谱浏览、搜索与路径追踪单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import knowledge_graph, views as monitoring_views
from netops.monitoring.views import (
    KnowledgeGraphPathView,
    KnowledgeGraphSearchView,
    KnowledgeGraphView,
)

GRAPH = {
    'nodes': [
        {
            'id': 'device:d1', 'type': 'device', 'name': 'core-1',
            'properties': {'ip_address': '192.0.2.10', 'status': 'active'},
        },
        {
            'id': 'interface:i1', 'type': 'interface', 'name': 'Gi0/1',
            'properties': {'description': 'Uplink to core', 'speed': 1000},
        },
        {
            'id': 'ip:192.0.2.10', 'type': 'ip_address', 'name': '192.0.2.10',
            'properties': {'status': 'active'},
        },
        {
            'id': 'endpoint:aa:bb:cc:dd:ee:ff', 'type': 'endpoint',
            'name': 'pc-1', 'properties': {'hostname': 'pc-1', 'vlan': '10'},
        },
    ],
    'edges': [
        {'source': 'device:d1', 'target': 'interface:i1', 'type': 'HAS_INTERFACE'},
        {'source': 'interface:i1', 'target': 'ip:192.0.2.10', 'type': 'ASSIGNED_IP'},
        {'source': 'ip:192.0.2.10', 'target': 'endpoint:aa:bb:cc:dd:ee:ff', 'type': 'CONNECTED_TO'},
        {'source': 'endpoint:aa:bb:cc:dd:ee:ff', 'target': 'vlan:10', 'type': 'MEMBER_OF_VLAN'},
    ],
}


class _FakeService:
    def __init__(self, graph_data=None, path_result=None):
        self.graph_data = graph_data if graph_data is not None else GRAPH
        self.path_result = path_result
        self.calls = []

    def get_graph(self, types_filter=None):
        self.calls.append(('get_graph', types_filter))
        nodes = self.graph_data['nodes']
        if types_filter:
            nodes = [node for node in nodes if node.get('type') in types_filter]
        return {'nodes': nodes, 'edges': list(self.graph_data['edges'])}

    def find_path(self, source, target):
        self.calls.append(('find_path', source, target))
        return self.path_result


def _patch_service(fake):
    return mock.patch.object(knowledge_graph, '_service', return_value=fake)


class GraphPayloadTests(SimpleTestCase):
    def test_returns_counts_and_drops_dangling_edges(self):
        fake = _FakeService()
        with _patch_service(fake):
            payload = knowledge_graph.graph({})
        self.assertEqual(payload['node_count'], 4)
        self.assertEqual(payload['edge_count'], 4)
        self.assertEqual(payload['returned_node_count'], 4)
        self.assertEqual(payload['returned_edge_count'], 3)
        self.assertFalse(payload['truncated'])
        self.assertEqual(payload['limit'], knowledge_graph.DEFAULT_NODE_LIMIT)
        self.assertEqual(payload['types'], list(knowledge_graph.NODE_TYPES))
        self.assertEqual(payload['counts']['device'], 1)
        self.assertEqual(payload['counts']['vlan'], 0)
        self.assertEqual(
            [edge['type'] for edge in payload['edges']],
            ['HAS_INTERFACE', 'ASSIGNED_IP', 'CONNECTED_TO'],
        )
        self.assertEqual(fake.calls, [('get_graph', None)])

    def test_limit_truncates_nodes_and_edges(self):
        fake = _FakeService()
        with _patch_service(fake):
            payload = knowledge_graph.graph({'limit': '2'})
        self.assertEqual(len(payload['nodes']), 2)
        self.assertEqual(payload['returned_node_count'], 2)
        self.assertEqual(payload['returned_edge_count'], 1)
        self.assertEqual(payload['edge_count'], 4)
        self.assertTrue(payload['truncated'])

    def test_types_filter_is_forwarded(self):
        fake = _FakeService()
        with _patch_service(fake):
            payload = knowledge_graph.graph({'types': 'device, ip_address'})
        self.assertEqual(fake.calls, [('get_graph', ['device', 'ip_address'])])
        self.assertEqual(payload['types'], ['device', 'ip_address'])
        self.assertEqual(payload['node_count'], 2)

    def test_rejects_invalid_types_and_limits(self):
        with self.assertRaisesMessage(ValueError, '不支持的节点类型'):
            knowledge_graph.graph({'types': 'device,secret'})
        with self.assertRaisesMessage(ValueError, 'limit 必须是整数'):
            knowledge_graph.graph({'limit': 'many'})
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1–5000 之间'):
            knowledge_graph.graph({'limit': '0'})
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1–5000 之间'):
            knowledge_graph.graph({'limit': '5001'})

    def test_accepts_repeated_types_values(self):
        class _Params(dict):
            def getlist(self, key):
                return ['device', 'ip_address'] if key == 'types' else []

        fake = _FakeService()
        with _patch_service(fake):
            payload = knowledge_graph.graph(_Params())
        self.assertEqual(fake.calls, [('get_graph', ['device', 'ip_address'])])
        self.assertEqual(payload['types'], ['device', 'ip_address'])


class GraphSearchTests(SimpleTestCase):
    def test_matches_name_and_properties_case_insensitively(self):
        with _patch_service(_FakeService()):
            payload = knowledge_graph.search({'q': 'CORE'})
        self.assertEqual(payload['results_count'], 2)
        self.assertEqual(
            [node['id'] for node in payload['nodes']],
            ['device:d1', 'interface:i1'],
        )
        with _patch_service(_FakeService()):
            payload = knowledge_graph.search({'q': 'uplink'})
        self.assertEqual(payload['nodes'][0]['id'], 'interface:i1')
        with _patch_service(_FakeService()):
            payload = knowledge_graph.search({'q': 'pc-1'})
        self.assertEqual(payload['nodes'][0]['id'], 'endpoint:aa:bb:cc:dd:ee:ff')

    def test_limits_results(self):
        with _patch_service(_FakeService()):
            payload = knowledge_graph.search({'q': '192.0.2.10', 'limit': '1'})
        self.assertEqual(payload['results_count'], 2)
        self.assertEqual(payload['returned_count'], 1)
        self.assertEqual(len(payload['nodes']), 1)

    def test_validates_query(self):
        with self.assertRaisesMessage(ValueError, '搜索关键词不能为空'):
            knowledge_graph.search({'q': '   '})
        with self.assertRaisesMessage(ValueError, '不能超过 128'):
            knowledge_graph.search({'q': 'x' * 129})
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1–200 之间'):
            knowledge_graph.search({'q': 'x', 'limit': '201'})


PATH_RESULT = [
    {'type': 'node', 'data': GRAPH['nodes'][0]},
    {'type': 'edge', 'data': GRAPH['edges'][0]},
    {'type': 'node', 'data': GRAPH['nodes'][1]},
    {'type': 'edge', 'data': GRAPH['edges'][1]},
    {'type': 'node', 'data': GRAPH['nodes'][2]},
]


class GraphPathTests(SimpleTestCase):
    def test_returns_interleaved_path(self):
        fake = _FakeService(path_result=PATH_RESULT)
        with _patch_service(fake):
            payload = knowledge_graph.path({'source': 'device:d1', 'target': 'ip:192.0.2.10'})
        self.assertEqual(payload['hops_count'], 2)
        self.assertEqual(len(payload['nodes']), 3)
        self.assertEqual(len(payload['edges']), 2)
        self.assertEqual(payload['path'], PATH_RESULT)
        self.assertEqual(fake.calls, [('find_path', 'device:d1', 'ip:192.0.2.10')])

    def test_validates_endpoints_and_translates_missing_path(self):
        with self.assertRaisesMessage(ValueError, 'source 与 target 不能为空'):
            knowledge_graph.path({'source': '', 'target': 'x'})
        with _patch_service(_FakeService(path_result=[])):
            with self.assertRaisesMessage(LookupError, '未找到起点与终点之间的路径'):
                knowledge_graph.path({'source': 'a', 'target': 'b'})


class GraphRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-knowledge-graph'), '/api/netops/knowledge-graph/',
        )
        self.assertEqual(
            reverse('netops-knowledge-graph-search'),
            '/api/netops/knowledge-graph/search/',
        )
        self.assertEqual(
            reverse('netops-knowledge-graph-path'),
            '/api/netops/knowledge-graph/path/',
        )
        for url, view in (
            ('/api/netops/knowledge-graph/', KnowledgeGraphView),
            ('/api/netops/knowledge-graph/search/', KnowledgeGraphSearchView),
            ('/api/netops/knowledge-graph/path/', KnowledgeGraphPathView),
        ):
            self.assertIs(resolve(url).func.view_class, view)

    def test_permissions_and_module(self):
        for view_class in (KnowledgeGraphView, KnowledgeGraphSearchView, KnowledgeGraphPathView):
            self.assertEqual(view_class.required_permissions, ('netops.topology.view',))
            self.assertEqual(view_class.netops_module, 'monitoring')


class GraphViewTests(SimpleTestCase):
    def test_get_returns_payload(self):
        request = SimpleNamespace(query_params={'types': 'device'})
        with mock.patch.object(
            monitoring_views.knowledge_graph, 'graph',
            return_value={'nodes': [], 'edges': []},
        ) as graph:
            response = KnowledgeGraphView().get(request)
        self.assertEqual(response.data, {'nodes': [], 'edges': []})
        self.assertEqual(graph.call_args.args[0], {'types': 'device'})

    def test_search_and_path_views(self):
        with mock.patch.object(
            monitoring_views.knowledge_graph, 'search',
            return_value={'query': 'core', 'nodes': []},
        ):
            response = KnowledgeGraphSearchView().get(
                SimpleNamespace(query_params={'q': 'core'}),
            )
        self.assertEqual(response.data['query'], 'core')

        path_payload = {'source': 'a', 'target': 'b', 'path': []}
        with mock.patch.object(
            monitoring_views.knowledge_graph, 'path',
            return_value=path_payload,
        ) as path:
            response = KnowledgeGraphPathView().post(
                SimpleNamespace(data={'source': 'a', 'target': 'b'}),
            )
        self.assertEqual(response.data, path_payload)
        self.assertEqual(path.call_args.args[0], {'source': 'a', 'target': 'b'})

    def test_errors_are_translated(self):
        with mock.patch.object(
            monitoring_views.knowledge_graph, 'graph',
            side_effect=ValueError('limit 必须在 1–5000 之间。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'limit 必须在 1–5000 之间'):
                KnowledgeGraphView().get(SimpleNamespace(query_params={}))
        with mock.patch.object(
            monitoring_views.knowledge_graph, 'path',
            side_effect=LookupError('知识图谱中未找到起点与终点之间的路径。'),
        ):
            with self.assertRaisesMessage(NotFound, '未找到起点与终点之间的路径'):
                KnowledgeGraphPathView().post(
                    SimpleNamespace(data={'source': 'a', 'target': 'b'}),
                )