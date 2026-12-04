"""AI 运维记忆库接口的单元测试（不访问 nexora 数据库与模型）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.services import memory_graph
from netops.knowledge import memory_ops, memory_views
from netops.knowledge.memory_views import (
    AiMemoryDetailView,
    AiMemoryListView,
    AiMemoryReinforceView,
)


def _request(method='GET', data=None, query=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=query or {},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _node(**overrides):
    payload = {
        'id': 'mem_abc123', 'tenant_id': 'tenant-a', 'memory_type': 'semantic',
        'entity_key': 'device:sw1', 'title': '核心交换机变更窗口',
        'content': '每周四 02:00-04:00 为变更窗口', 'tags': ['change', 'window'],
        'weight': 1.35, 'hit_count': 3, 'created_by': 'alice',
        'created_at': '2026-12-01T00:00:00+00:00',
        'last_activated_at': '2026-12-03T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_memory_routes_reverse(self):
        self.assertEqual(reverse('netops-ai-memory-list'), '/api/netops/ai/memories/')
        self.assertEqual(
            reverse('netops-ai-memory-reinforce', kwargs={'memory_id': 'mem_abc123'}),
            '/api/netops/ai/memories/mem_abc123/reinforce/',
        )
        self.assertEqual(
            reverse('netops-ai-memory-detail', kwargs={'memory_id': 'mem_abc123'}),
            '/api/netops/ai/memories/mem_abc123/',
        )

    def test_permissions(self):
        self.assertEqual(AiMemoryListView.required_permissions, ('aiops.chat.view',))
        self.assertEqual(
            AiMemoryListView.required_write_permissions, ('aiops.chat.analyze',)
        )
        self.assertEqual(
            AiMemoryReinforceView.required_permissions, ('aiops.chat.analyze',)
        )
        self.assertEqual(
            AiMemoryDetailView.required_permissions, ('aiops.chat.analyze',)
        )


class ValidationTests(SimpleTestCase):
    def test_memory_type(self):
        self.assertEqual(memory_ops.normalize_memory_type('semantic'), 'semantic')
        self.assertEqual(memory_ops.normalize_memory_type(''), '')
        with self.assertRaisesMessage(ValueError, '只能是 semantic 或 episodic'):
            memory_ops.normalize_memory_type('working')

    def test_limit_bounds(self):
        self.assertEqual(memory_ops._int('', 'limit', 50, 1, 200), 50)
        self.assertEqual(memory_ops._int('200', 'limit', 50, 1, 200), 200)
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1 到 200 之间'):
            memory_ops._int('0', 'limit', 50, 1, 200)
        with self.assertRaisesMessage(ValueError, 'limit 必须是整数'):
            memory_ops._int(True, 'limit', 50, 1, 200)

    def test_tags(self):
        self.assertEqual(memory_ops._tags([' a ', 'a', '', 'b']), ['a', 'b'])
        with self.assertRaisesMessage(ValueError, 'tags 必须是数组'):
            memory_ops._tags('a')
        with self.assertRaisesMessage(ValueError, 'tags 不能超过 10 项'):
            memory_ops._tags([f't{i}' for i in range(11)])
        with self.assertRaisesMessage(ValueError, '不能超过 32 个字符'):
            memory_ops._tags(['x' * 33])

    def test_create_requires_title_and_content(self):
        with mock.patch.object(memory_graph, 'save_memory_node') as call:
            with self.assertRaisesMessage(ValueError, 'title 不能为空'):
                memory_ops.create_memory({}, {'content': 'c'})
            with self.assertRaisesMessage(ValueError, 'content 不能为空'):
                memory_ops.create_memory({}, {'title': 't'})
            with self.assertRaisesMessage(ValueError, 'title 不能超过 140 个字符'):
                memory_ops.create_memory({}, {'title': 'x' * 141, 'content': 'c'})
        call.assert_not_called()


class ListTests(SimpleTestCase):
    def test_list_projects_and_scopes_tenant(self):
        with mock.patch.object(
            memory_graph, 'list_memory_nodes', return_value=[_node()],
        ) as call:
            payload = memory_ops.list_memories(
                {'username': 'alice', 'tenant_id': 'tenant-a'},
                {'memory_type': 'semantic', 'limit': '20'},
            )
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['tags'], ['change', 'window'])
        self.assertNotIn('tenant_id', item)
        self.assertEqual(call.call_args.kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(call.call_args.kwargs['memory_type'], 'semantic')
        self.assertEqual(call.call_args.kwargs['limit'], 20)

    def test_defaults(self):
        with mock.patch.object(
            memory_graph, 'list_memory_nodes', return_value=[],
        ) as call:
            memory_ops.list_memories({}, {})
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['tenant_id'], 'tenant-default')
        self.assertIsNone(kwargs['memory_type'])
        self.assertEqual(kwargs['limit'], 50)


class CreateTests(SimpleTestCase):
    def test_create_calls_engine_with_normalized_payload(self):
        with mock.patch.object(
            memory_graph, 'save_memory_node', return_value=_node(),
        ) as call:
            item = memory_ops.create_memory(
                {'username': 'alice', 'tenant_id': 'tenant-a'},
                {
                    'title': ' 核心交换机变更窗口 ',
                    'content': ' 每周四 02:00-04:00 ',
                    'memory_type': 'episodic',
                    'entity_key': 'device:sw1',
                    'tags': [' change ', 'change'],
                    'related_entity': ' device:sw2 ',
                    'relation': 'ha_peer_of',
                },
            )
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['title'], '核心交换机变更窗口')
        self.assertEqual(kwargs['content'], '每周四 02:00-04:00')
        self.assertEqual(kwargs['memory_type'], 'episodic')
        self.assertEqual(kwargs['entity_key'], 'device:sw1')
        self.assertEqual(kwargs['tags'], ['change'])
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(kwargs['created_by'], 'alice')
        self.assertEqual(kwargs['related_entities'], [('ha_peer_of', 'device:sw2')])
        self.assertEqual(item['title'], '核心交换机变更窗口')
        self.assertNotIn('tenant_id', item)

    def test_create_maps_engine_secret_error(self):
        with mock.patch.object(
            memory_graph, 'save_memory_node',
            side_effect=ValueError('memory content contains prohibited secret material'),
        ):
            with self.assertRaisesMessage(ValueError, 'prohibited secret'):
                memory_ops.create_memory({}, {'title': 't', 'content': 'pwd=abc123'})


class MutateTests(SimpleTestCase):
    def test_reinforce_success(self):
        with mock.patch.object(
            memory_graph, 'reinforce_memory_node', return_value=True,
        ) as call:
            payload = memory_ops.reinforce_memory({'tenant_id': 'tenant-a'}, 'mem_abc123')
        self.assertEqual(payload['status'], 'reinforced')
        self.assertEqual(call.call_args.kwargs['tenant_id'], 'tenant-a')

    def test_reinforce_missing_raises_lookup_error(self):
        with mock.patch.object(memory_graph, 'reinforce_memory_node', return_value=False):
            with self.assertRaisesMessage(LookupError, '记忆不存在'):
                memory_ops.reinforce_memory({}, 'mem_missing')

    def test_delete_success(self):
        with mock.patch.object(
            memory_graph, 'delete_memory_node', return_value=True,
        ) as call:
            payload = memory_ops.delete_memory({'tenant_id': 'tenant-a'}, 'mem_abc123')
        self.assertEqual(payload['status'], 'deleted')
        self.assertEqual(call.call_args.kwargs['tenant_id'], 'tenant-a')

    def test_delete_missing_raises_lookup_error(self):
        with mock.patch.object(memory_graph, 'delete_memory_node', return_value=False):
            with self.assertRaisesMessage(LookupError, '记忆不存在'):
                memory_ops.delete_memory({}, 'mem_missing')


class ViewTests(SimpleTestCase):
    _ACTOR = {'username': 'alice', 'tenant_id': 'tenant-a'}

    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def _actor(self, cls):
        return mock.patch.object(cls, 'netops_user', return_value=dict(self._ACTOR))

    def test_list_returns_payload(self):
        request = _request(query={'memory_type': 'semantic'})
        with mock.patch.object(
            memory_ops, 'list_memories', return_value={'items': [], 'total': 0},
        ) as call:
            with self._actor(AiMemoryListView):
                response = self._view(AiMemoryListView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(call.call_args.args[1], {'memory_type': 'semantic'})

    def test_create_returns_201_and_mirrors(self):
        request = _request('POST', {'title': 't', 'content': 'c'})
        with mock.patch.object(memory_ops, 'create_memory', return_value=_node()):
            with mock.patch.object(memory_views, 'mirror_event') as mirror:
                with self._actor(AiMemoryListView):
                    response = self._view(AiMemoryListView, request).post(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.memory.create')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'mem_abc123')

    def test_create_maps_validation_error(self):
        request = _request('POST', {})
        with mock.patch.object(
            memory_ops, 'create_memory', side_effect=ValueError('title 不能为空。'),
        ):
            with self._actor(AiMemoryListView):
                with self.assertRaisesMessage(ValidationError, 'title 不能为空'):
                    self._view(AiMemoryListView, request).post(request)

    def test_reinforce_maps_lookup_error_to_404(self):
        request = _request('POST')
        with mock.patch.object(memory_ops, 'reinforce_memory', side_effect=LookupError('记忆不存在。')):
            with self._actor(AiMemoryReinforceView):
                with self.assertRaises(NotFound):
                    self._view(AiMemoryReinforceView, request).post(
                        request, memory_id='mem_missing',
                    )

    def test_reinforce_mirrors(self):
        request = _request('POST')
        with mock.patch.object(
            memory_ops, 'reinforce_memory',
            return_value={'id': 'mem_abc123', 'status': 'reinforced'},
        ):
            with mock.patch.object(memory_views, 'mirror_event') as mirror:
                with self._actor(AiMemoryReinforceView):
                    response = self._view(AiMemoryReinforceView, request).post(
                        request, memory_id='mem_abc123',
                    )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.memory.reinforce')

    def test_delete_mirrors(self):
        request = _request('DELETE')
        with mock.patch.object(
            memory_ops, 'delete_memory',
            return_value={'id': 'mem_abc123', 'status': 'deleted'},
        ):
            with mock.patch.object(memory_views, 'mirror_event') as mirror:
                with self._actor(AiMemoryDetailView):
                    response = self._view(AiMemoryDetailView, request).delete(
                        request, memory_id='mem_abc123',
                    )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.memory.delete')
