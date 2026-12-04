"""AI Agent 智能诊断接口的单元测试（不访问 nexora 数据库与模型）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.agents import runner as runner_module
from netops.engine.ai.agents.runner import AgentNotFoundError
from netops.engine.ai.tools import registry as registry_module
from netops.knowledge import agent_ops, agent_views
from netops.knowledge.agent_views import (
    AiAgentCancelView,
    AiAgentListView,
    AiAgentRunView,
    AiAgentToolListView,
    AiAgentTraceView,
)

RUN_URL = '/api/netops/ai/agents/run/'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, agents=None, run=None, steps=None, calls=None, evidence=None,
                 audit_error=False):
        self.agents = list(agents or [])
        self.run = run
        self.steps = list(steps or [])
        self.calls = list(calls or [])
        self.evidence = list(evidence or [])
        self.audit_error = audit_error
        self.queries = []
        self.updates = []
        self.committed = False

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.queries.append((text, tuple(params)))
        if 'FROM ai_agent_run' in text and text.startswith('SELECT'):
            return _Result([self.run] if self.run else [])
        if 'FROM ai_agent_step' in text:
            return _Result(self.steps)
        if 'FROM ai_tool_calls' in text:
            if self.audit_error:
                raise RuntimeError('no table')
            return _Result(self.calls)
        if 'FROM ai_evidence' in text:
            if self.audit_error:
                raise RuntimeError('no table')
            return _Result(self.evidence)
        if 'FROM ai_agent ' in text or text.endswith('FROM ai_agent ORDER BY enabled DESC, name ASC, code ASC'):
            return _Result(self.agents)
        if text.startswith('UPDATE ai_agent_run'):
            self.updates.append(tuple(params))
            return _Result()
        return _Result()

    def commit(self):
        self.committed = True


@contextmanager
def _connection(conn):
    yield conn


def _request(method='GET', data=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _agent(**overrides):
    payload = {
        'id': 'agent_1', 'code': 'troubleshooting_agent', 'name': '排障助手',
        'description': '只读排障', 'allowed_tools': '["search_ip", "get_asset"]',
        'max_steps': 6, 'timeout': 120, 'enabled': 1,
        'created_at': '2026-12-01T00:00:00+00:00', 'updated_at': '2026-12-01T00:00:00+00:00',
        'system_prompt': '内部提示词',
    }
    payload.update(overrides)
    return payload


def _run_row(**overrides):
    payload = {
        'id': 'run_1', 'agent_id': 'agent_1', 'question': '为什么 10.0.0.1 不通',
        'status': 'running', 'started_at': '2026-12-04T01:00:00+00:00',
        'finished_at': '', 'final_result': '',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_agent_routes_reverse(self):
        self.assertEqual(reverse('netops-ai-agent-list'), '/api/netops/ai/agents/')
        self.assertEqual(reverse('netops-ai-agent-tools'), '/api/netops/ai/agents/tools/')
        self.assertEqual(reverse('netops-ai-agent-run'), '/api/netops/ai/agents/run/')
        self.assertEqual(
            reverse('netops-ai-agent-trace', kwargs={'run_id': 'run_1'}),
            '/api/netops/ai/agents/runs/run_1/trace/',
        )
        self.assertEqual(
            reverse('netops-ai-agent-cancel', kwargs={'run_id': 'run_1'}),
            '/api/netops/ai/agents/runs/run_1/cancel/',
        )

    def test_permissions(self):
        for view in (AiAgentListView, AiAgentToolListView, AiAgentTraceView):
            self.assertEqual(view.required_permissions, ('aiops.chat.view',))
        for view in (AiAgentRunView, AiAgentCancelView):
            self.assertEqual(view.required_permissions, ('aiops.chat.analyze',))


class ValidationTests(SimpleTestCase):
    def test_int_bounds(self):
        self.assertEqual(agent_ops._int('', 'max_steps', 6, 1, 20), 6)
        self.assertEqual(agent_ops._int('20', 'max_steps', 6, 1, 20), 20)
        with self.assertRaisesMessage(ValueError, 'max_steps 必须在 1 到 20 之间'):
            agent_ops._int('0', 'max_steps', 6, 1, 20)
        with self.assertRaisesMessage(ValueError, 'max_steps 必须是整数'):
            agent_ops._int(True, 'max_steps', 6, 1, 20)

    def test_run_requires_question_and_bounds(self):
        with mock.patch.object(runner_module.agent_runner, 'run') as call:
            with self.assertRaisesMessage(ValueError, 'question 不能为空'):
                agent_ops.run_agent({}, {})
            with self.assertRaisesMessage(ValueError, 'question 不能超过 2000 个字符'):
                agent_ops.run_agent({}, {'question': 'x' * 2001})
            with self.assertRaisesMessage(ValueError, 'agent_code 不能超过 64 个字符'):
                agent_ops.run_agent({}, {'question': 'q', 'agent_code': 'x' * 65})
            with self.assertRaisesMessage(ValueError, 'timeout_seconds 必须在 5 到 900 之间'):
                agent_ops.run_agent({}, {'question': 'q', 'timeout_seconds': 1})
        call.assert_not_called()


class ListTests(SimpleTestCase):
    def test_list_agents_projects_and_drops_prompt(self):
        payload = agent_ops.list_agents(_Conn(agents=[_agent()]))
        item = payload['items'][0]
        self.assertEqual(payload['total'], 1)
        self.assertEqual(item['allowed_tools'], ['search_ip', 'get_asset'])
        self.assertTrue(item['enabled'])
        self.assertNotIn('system_prompt', item)

    def test_list_agents_tolerates_bad_tools_json(self):
        payload = agent_ops.list_agents(_Conn(agents=[_agent(allowed_tools='{bad')]))
        self.assertEqual(payload['items'][0]['allowed_tools'], [])

    def test_list_tools_projects_catalog(self):
        tools = [{
            'name': 'search_ip', 'display_name': '查询 IP', 'description': '只读',
            'category': 'Asset', 'risk_level': 'R0', 'read_only': True,
            'require_confirmation': False, 'permission_code': 'ai.assistant',
            'timeout_seconds': 8.0, 'input_schema': {'secret': 'dropped'},
        }]
        with mock.patch.object(registry_module.tool_registry, 'list_tools', return_value=tools):
            payload = agent_ops.list_tools()
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['name'], 'search_ip')
        self.assertNotIn('input_schema', payload['items'][0])


class RunTests(SimpleTestCase):
    def test_run_calls_runner_with_read_only_permissions(self):
        result = {'run_id': 'run_1', 'agent_code': 'troubleshooting_agent', 'status': 'finished'}
        with mock.patch.object(
            runner_module.agent_runner, 'run',
            new=mock.AsyncMock(return_value=result),
        ) as call:
            payload = agent_ops.run_agent(
                {'username': 'alice', 'tenant_id': 'tenant-a'},
                {'question': ' 为什么不通 ', 'max_steps': '4'},
            )
        self.assertEqual(payload['run_id'], 'run_1')
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['agent_code'], 'troubleshooting_agent')
        self.assertEqual(kwargs['question'], '为什么不通')
        self.assertEqual(kwargs['max_steps'], 4)
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(kwargs['user_id'], 'alice')
        self.assertEqual(kwargs['permissions'], {'ai.view', 'ai.assistant', 'ai.agent.use'})

    def test_run_maps_unknown_agent_to_lookup_error(self):
        with mock.patch.object(
            runner_module.agent_runner, 'run',
            new=mock.AsyncMock(side_effect=AgentNotFoundError('unknown agent')),
        ):
            with self.assertRaises(LookupError):
                agent_ops.run_agent({}, {'question': 'q'})


class TraceTests(SimpleTestCase):
    def test_trace_projects_steps_and_audit(self):
        conn = _Conn(
            run=_run_row(),
            steps=[{
                'step_no': 1, 'step_type': 'tool', 'tool_name': 'search_ip',
                'tool_input': '{"ip": "10.0.0.1"}', 'tool_output': '{"found": true}',
                'status': 'succeeded', 'started_at': '2026-12-04T01:00:01+00:00',
                'finished_at': '2026-12-04T01:00:02+00:00',
            }],
            calls=[{
                'id': 'tc_1', 'step_no': 1, 'tool_name': 'search_ip', 'status': 'succeeded',
                'policy_decision': 'ALLOW', 'source': 'cmdb', 'freshness': 'fresh',
            }],
            evidence=[{
                'id': 'ev_1', 'tool_call_id': 'tc_1', 'source_type': 'asset',
                'source_id': 'asset_1', 'citation': 'CMDB', 'confidence': 0.9,
                'collected_at': '2026-12-04T01:00:02+00:00',
            }],
        )
        payload = agent_ops.get_trace(conn, {'username': 'alice', 'tenant_id': 'tenant-a'}, 'run_1')
        self.assertEqual(payload['run_id'], 'run_1')
        self.assertEqual(payload['steps'][0]['tool_input'], {'ip': '10.0.0.1'})
        self.assertEqual(payload['tool_calls'][0]['policy_decision'], 'ALLOW')
        self.assertEqual(payload['evidence'][0]['confidence'], 0.9)
        run_query = conn.queries[0]
        self.assertIn('tenant_id = ?', run_query[0])
        self.assertIn('user_id_opaque = ?', run_query[0])
        self.assertEqual(run_query[1][0], 'run_1')
        self.assertEqual(run_query[1][1], 'tenant-a')

    def test_trace_tolerates_missing_audit_tables(self):
        payload = agent_ops.get_trace(
            _Conn(run=_run_row(), audit_error=True),
            {'username': 'alice'}, 'run_1',
        )
        self.assertEqual(payload['tool_calls'], [])
        self.assertEqual(payload['evidence'], [])

    def test_trace_missing_run_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, 'Agent 运行记录不存在'):
            agent_ops.get_trace(_Conn(), {'username': 'alice'}, 'run_missing')


class CancelTests(SimpleTestCase):
    def test_cancel_running_run_writes_flag(self):
        conn = _Conn(run=_run_row(status='running'))
        payload = agent_ops.cancel_run(conn, {'username': 'alice'}, 'run_1')
        self.assertTrue(payload['cancel_requested'])
        self.assertEqual(payload['status'], 'cancelling')
        self.assertEqual(len(conn.updates), 1)
        self.assertEqual(conn.updates[0][0], 'run_1')

    def test_cancel_terminal_run_is_noop(self):
        conn = _Conn(run=_run_row(status='finished'))
        payload = agent_ops.cancel_run(conn, {'username': 'alice'}, 'run_1')
        self.assertFalse(payload['cancel_requested'])
        self.assertEqual(payload['status'], 'finished')
        self.assertEqual(conn.updates, [])


class ViewTests(SimpleTestCase):
    _ACTOR = {'username': 'alice', 'tenant_id': 'tenant-a'}

    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def _actor(self, cls):
        return mock.patch.object(cls, 'netops_user', return_value=dict(self._ACTOR))

    def test_list_returns_payload(self):
        request = _request()
        with mock.patch.object(agent_views, 'engine_connection', lambda: _connection(_Conn())):
            with mock.patch.object(agent_ops, 'list_agents', return_value={'items': [], 'total': 0}):
                response = self._view(AiAgentListView, request).get(request)
        self.assertEqual(response.status_code, 200)

    def test_run_denied_when_ai_disabled(self):
        request = _request('POST', {'question': 'q'})
        with mock.patch.object(agent_views, 'ai_enabled', return_value=False):
            with mock.patch.object(agent_ops, 'run_agent') as call:
                with self.assertRaises(PermissionDenied):
                    self._view(AiAgentRunView, request).post(request)
        call.assert_not_called()

    def test_run_mirrors_event(self):
        request = _request('POST', {'question': 'q'})
        result = {'run_id': 'run_1', 'agent_code': 'troubleshooting_agent', 'status': 'finished'}
        with mock.patch.object(agent_views, 'ai_enabled', return_value=True):
            with mock.patch.object(agent_ops, 'run_agent', return_value=result):
                with mock.patch.object(agent_views, 'mirror_event') as mirror:
                    with self._actor(AiAgentRunView):
                        response = self._view(AiAgentRunView, request).post(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.agent.run')

    def test_run_maps_validation_error(self):
        request = _request('POST', {})
        with mock.patch.object(agent_views, 'ai_enabled', return_value=True):
            with mock.patch.object(agent_ops, 'run_agent', side_effect=ValueError('question 不能为空。')):
                with self._actor(AiAgentRunView):
                    with self.assertRaisesMessage(ValidationError, 'question 不能为空'):
                        self._view(AiAgentRunView, request).post(request)

    def test_trace_maps_lookup_error_to_404(self):
        request = _request()
        with mock.patch.object(agent_views, 'engine_connection', lambda: _connection(_Conn())):
            with mock.patch.object(agent_ops, 'get_trace', side_effect=LookupError('不存在')):
                with self._actor(AiAgentTraceView):
                    with self.assertRaises(NotFound):
                        self._view(AiAgentTraceView, request).get(request, run_id='run_1')

    def test_cancel_commits_and_mirrors(self):
        request = _request('POST')
        payload = {'run_id': 'run_1', 'status': 'cancelling', 'cancel_requested': True}
        conn = _Conn()
        with mock.patch.object(agent_views, 'engine_connection', lambda: _connection(conn)):
            with mock.patch.object(agent_ops, 'cancel_run', return_value=payload):
                with mock.patch.object(agent_views, 'mirror_event') as mirror:
                    with self._actor(AiAgentCancelView):
                        response = self._view(AiAgentCancelView, request).post(
                            request, run_id='run_1',
                        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(conn.committed)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.agent.cancel')
