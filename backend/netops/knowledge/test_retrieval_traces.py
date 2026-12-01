"""知识检索轨迹只读接口单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import traces
from netops.knowledge.views import KnowledgeRetrievalTraceViewSet


TRACE = {
    'trace_id': 'rt_abc123',
    'tenant_id': 'tenant-default',
    'status': 'hit',
    'source': 'local_rag',
    'created_at': '2026-12-01T00:00:00Z',
    'query_hash': 'a' * 64,
    'candidate_count': 8,
    'final_document_count': 3,
    'redaction': {'default': True, 'raw_query_included': False},
}


class _FakeStore:
    def __init__(self, items=None, item=None):
        self.items = items or []
        self.item = item
        self.calls = []

    def list_retrieval_traces(self, *, tenant_id, limit, status):
        self.calls.append(('list', tenant_id, limit, status))
        return self.items

    def get_retrieval_trace(self, *, tenant_id, trace_id):
        self.calls.append(('get', tenant_id, trace_id))
        return self.item


class RetrievalTraceRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-retrieval-trace-list'),
            '/api/netops/knowledge/retrieval-traces/',
        )
        self.assertEqual(
            reverse('netops-knowledge-retrieval-trace-detail', kwargs={'pk': 'rt_abc123'}),
            '/api/netops/knowledge/retrieval-traces/rt_abc123/',
        )

    def test_routes_resolve_to_viewset(self):
        match = resolve('/api/netops/knowledge/retrieval-traces/')
        self.assertIs(match.func.cls, KnowledgeRetrievalTraceViewSet)
        self.assertEqual(match.func.actions, {'get': 'list'})
        match = resolve('/api/netops/knowledge/retrieval-traces/rt_abc123/')
        self.assertIs(match.func.cls, KnowledgeRetrievalTraceViewSet)
        self.assertEqual(match.func.actions, {'get': 'retrieve'})

    def test_permissions_are_read_only(self):
        self.assertEqual(
            KnowledgeRetrievalTraceViewSet.rbac_permissions,
            {
                'list': 'netops.knowledge.view',
                'retrieve': 'netops.knowledge.view',
            },
        )


class RetrievalTraceValidationTests(SimpleTestCase):
    def test_limit_defaults_and_bounds(self):
        self.assertEqual(traces._limit({}), 50)
        self.assertEqual(traces._limit({'limit': ''}), 50)
        self.assertEqual(traces._limit({'limit': '20'}), 20)
        with self.assertRaisesMessage(ValueError, 'limit 必须是整数'):
            traces._limit({'limit': 'abc'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            traces._limit({'limit': '0'})
        with self.assertRaisesMessage(ValueError, '1 到 200'):
            traces._limit({'limit': '201'})

    def test_status_accepts_known_values_only(self):
        self.assertEqual(traces._status({}), 'all')
        self.assertEqual(traces._status({'status': 'HIT'}), 'hit')
        self.assertEqual(traces._status({'status': 'clarification_required'}), 'clarification_required')
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            traces._status({'status': 'unknown'})


class RetrievalTraceServiceTests(SimpleTestCase):
    def test_list_traces_forwards_filters(self):
        store = _FakeStore(items=[TRACE])
        with mock.patch.object(traces, '_store', return_value=store):
            payload = traces.list_traces({'limit': '7', 'status': 'hit'})
        self.assertEqual(store.calls, [('list', None, 7, 'hit')])
        self.assertEqual(payload['items'], [TRACE])
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['limit'], 7)
        self.assertEqual(payload['status'], 'hit')
        self.assertTrue(payload['redacted'])

    def test_list_traces_uses_defaults(self):
        store = _FakeStore()
        with mock.patch.object(traces, '_store', return_value=store):
            payload = traces.list_traces({})
        self.assertEqual(store.calls, [('list', None, 50, 'all')])
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 0)

    def test_get_trace_returns_item(self):
        store = _FakeStore(item=TRACE)
        with mock.patch.object(traces, '_store', return_value=store):
            item = traces.get_trace('rt_abc123')
        self.assertEqual(item, TRACE)
        self.assertEqual(store.calls, [('get', None, 'rt_abc123')])

    def test_get_trace_validates_id_and_missing(self):
        with self.assertRaisesMessage(ValueError, '3 到 64'):
            traces.get_trace('ab')
        with self.assertRaisesMessage(ValueError, '3 到 64'):
            traces.get_trace('x' * 65)
        store = _FakeStore(item=None)
        with mock.patch.object(traces, '_store', return_value=store):
            with self.assertRaisesMessage(LookupError, '检索轨迹不存在'):
                traces.get_trace('rt_missing')


class RetrievalTraceViewTests(SimpleTestCase):
    def test_list_returns_redacted_payload(self):
        store = _FakeStore(items=[TRACE])
        view = KnowledgeRetrievalTraceViewSet()
        with mock.patch.object(traces, '_store', return_value=store):
            response = view.list(SimpleNamespace(query_params={'limit': '5', 'status': 'hit'}))
        self.assertEqual(response.data['total'], 1)
        self.assertTrue(response.data['redacted'])
        self.assertEqual(response.data['items'][0]['trace_id'], 'rt_abc123')

    def test_list_translates_validation_error(self):
        view = KnowledgeRetrievalTraceViewSet()
        with self.assertRaisesMessage(ValidationError, 'limit 必须是整数'):
            view.list(SimpleNamespace(query_params={'limit': 'abc'}))
        with self.assertRaisesMessage(ValidationError, 'status 仅支持'):
            view.list(SimpleNamespace(query_params={'status': 'bad'}))

    def test_retrieve_returns_item_and_translates_missing(self):
        store = _FakeStore(item=TRACE)
        view = KnowledgeRetrievalTraceViewSet()
        with mock.patch.object(traces, '_store', return_value=store):
            response = view.retrieve(SimpleNamespace(), pk='rt_abc123')
        self.assertEqual(response.data['trace_id'], 'rt_abc123')

        store = _FakeStore(item=None)
        with mock.patch.object(traces, '_store', return_value=store):
            with self.assertRaisesMessage(NotFound, '检索轨迹不存在'):
                view.retrieve(SimpleNamespace(), pk='rt_missing')