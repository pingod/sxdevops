"""AI 分析、用量与审计接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import ai_analysis_ops, ai_analysis_views
from netops.knowledge.ai_analysis_views import (
    AIAuditView,
    AIStatusView,
    AIUsageView,
    AlarmAnalysisView,
    CommandAnalysisView,
    ConfigAnalysisView,
    DiffAnalysisView,
)


@contextmanager
def _connection(conn):
    yield conn


class _Result:
    def __init__(self, rows=None, row=None):
        self._rows = list(rows or [])
        self._row = row

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._row


class _FakeConn:
    def __init__(self, handler=None):
        self.handler = handler or (lambda sql, params: _Result())
        self.calls = []

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        self.calls.append((normalized, list(params or [])))
        return self.handler(normalized, list(params or []))


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _call_view(view, request):
    view.request = request
    view.args = ()
    view.kwargs = {}
    return getattr(view, request.method.lower())(request)


class AIRouteTests(SimpleTestCase):
    def test_analysis_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ai-analysis-command'), '/api/netops/ai/analysis/command/',
        )
        self.assertEqual(
            reverse('netops-ai-analysis-config'), '/api/netops/ai/analysis/config/',
        )
        self.assertEqual(
            reverse('netops-ai-analysis-diff'), '/api/netops/ai/analysis/diff/',
        )
        self.assertEqual(
            reverse('netops-ai-analysis-alarm'), '/api/netops/ai/analysis/alarm/',
        )

    def test_read_routes_are_reversible(self):
        self.assertEqual(reverse('netops-ai-usage'), '/api/netops/ai/usage/')
        self.assertEqual(reverse('netops-ai-audit'), '/api/netops/ai/audit/')
        self.assertEqual(reverse('netops-ai-status'), '/api/netops/ai/status/')

    def test_permission_codes(self):
        self.assertEqual(
            CommandAnalysisView.required_permissions, ('aiops.chat.analyze',),
        )
        self.assertEqual(ConfigAnalysisView.required_permissions, ('aiops.chat.analyze',))
        self.assertEqual(DiffAnalysisView.required_permissions, ('aiops.chat.analyze',))
        self.assertEqual(AlarmAnalysisView.required_permissions, ('aiops.chat.analyze',))
        self.assertEqual(AIUsageView.required_permissions, ('aiops.chat.view',))
        self.assertEqual(AIAuditView.required_permissions, ('aiops.audit.view',))
        self.assertEqual(AIStatusView.get_permissions.__qualname__.split('.')[0], 'APIView')

    def test_analysis_kinds_match_services(self):
        self.assertEqual(
            set(ai_analysis_ops.ANALYSIS_KINDS),
            set(ai_analysis_ops.ANALYSIS_SERVICES),
        )


class AIRequestBuildTests(SimpleTestCase):
    def test_command_requires_command_and_output(self):
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('command', {'command': 'show version'})
        request = ai_analysis_ops.build_request(
            'command',
            {'command': 'show version', 'output': 'Cisco IOS', 'device_id': 'd1'},
        )
        self.assertEqual(request.command, 'show version')
        self.assertEqual(request.output, 'Cisco IOS')
        self.assertEqual(request.device_id, 'd1')

    def test_config_and_diff_require_body(self):
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('config', {})
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('diff', {'config_text': 'x'})
        self.assertEqual(
            ai_analysis_ops.build_request('config', {'config_text': 'hostname a'}).config_text,
            'hostname a',
        )
        self.assertEqual(
            ai_analysis_ops.build_request('diff', {'diff_text': '- a\n+ b'}).diff_text,
            '- a\n+ b',
        )

    def test_alarm_parses_context_and_requires_title(self):
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('alarm', {'severity': 'major'})
        request = ai_analysis_ops.build_request('alarm', {
            'alarm_title': '端口抖动', 'severity': 'major',
            'context_data': '{"interface": "Gi0/1"}',
        })
        self.assertEqual(request.context_data, {'interface': 'Gi0/1'})
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('alarm', {
                'alarm_title': '端口抖动', 'severity': 'major', 'context_data': '[1]',
            })

    def test_unknown_kind_raises_lookup_error(self):
        with self.assertRaises(LookupError):
            ai_analysis_ops.build_request('shell', {})

    def test_body_length_guard(self):
        with self.assertRaises(ValueError):
            ai_analysis_ops.build_request('config', {'config_text': 'x' * (200000 + 1)})


class AIAnalyzeTests(SimpleTestCase):
    def test_analyze_bridges_async_service(self):
        calls = {}

        class _Response:
            def model_dump(self):
                return {'request_id': 'req-1', 'summary': 'ok'}

        async def fake_analyze(request, user_id=None, tenant_id=None, roles=None):
            calls.update({
                'request': request, 'user_id': user_id,
                'tenant_id': tenant_id, 'roles': roles,
            })
            return _Response()

        service = SimpleNamespace(analyze=fake_analyze)
        with mock.patch.object(ai_analysis_ops, '_service', return_value=service):
            result = ai_analysis_ops.analyze(
                'config', {'config_text': 'hostname a'},
                {'id': 'u1', 'tenant_id': 't1', 'role': 'admin'},
            )
        self.assertEqual(result['request_id'], 'req-1')
        self.assertEqual(calls['user_id'], 'u1')
        self.assertEqual(calls['tenant_id'], 't1')
        self.assertEqual(calls['roles'], ['admin'])
        self.assertEqual(calls['request'].config_text, 'hostname a')

    def test_analyze_without_user_passes_none(self):
        seen = {}

        async def fake_analyze(request, user_id=None, tenant_id=None, roles=None):
            seen.update({'user_id': user_id, 'roles': roles})
            return {'request_id': 'req-2'}

        with mock.patch.object(
            ai_analysis_ops, '_service', return_value=SimpleNamespace(analyze=fake_analyze),
        ):
            result = ai_analysis_ops.analyze('diff', {'diff_text': '- a'})
        self.assertEqual(result['request_id'], 'req-2')
        self.assertIsNone(seen['user_id'])
        self.assertIsNone(seen['roles'])


class AIAnalysisViewTests(SimpleTestCase):
    def test_disabled_returns_403_before_engine(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(
            ai_analysis_views, 'settings', SimpleNamespace(AI_ENABLED=False),
        ), mock.patch.object(ai_analysis_ops, 'analyze') as analyze:
            with self.assertRaises(PermissionDenied) as ctx:
                _call_view(CommandAnalysisView(), _request({'command': 'x', 'output': 'y'}))
        self.assertIn('AI 默认关闭', str(ctx.exception))
        analyze.assert_not_called()

    def test_enabled_calls_engine_and_mirrors(self):
        request = _request({'command': 'show ip route', 'output': 'C 10.0.0.0/8'})
        view = CommandAnalysisView()
        view.netops_user = lambda: {'id': 'u1', 'role': 'admin'}
        with mock.patch.object(
            ai_analysis_views, 'settings', SimpleNamespace(AI_ENABLED=True),
        ), mock.patch.object(
            ai_analysis_ops, 'analyze',
            return_value={'request_id': 'req-9', 'summary': 'ok'},
        ) as analyze, mock.patch.object(ai_analysis_views, 'mirror_event') as mirror:
            response = _call_view(view, request)
        self.assertEqual(response.data['kind'], 'command')
        self.assertEqual(response.data['result']['request_id'], 'req-9')
        self.assertEqual(analyze.call_args.args[0], 'command')
        self.assertEqual(analyze.call_args.args[1]['command'], 'show ip route')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ai.analysis.command')
        self.assertEqual(mirror.call_args.kwargs['metadata'], {'scene': 'command'})

    def test_engine_value_error_becomes_400(self):
        from rest_framework.exceptions import ValidationError

        view = AlarmAnalysisView()
        view.netops_user = lambda: {}
        with mock.patch.object(
            ai_analysis_views, 'settings', SimpleNamespace(AI_ENABLED=True),
        ), mock.patch.object(
            ai_analysis_ops, 'analyze', side_effect=ValueError('severity 不能为空'),
        ):
            with self.assertRaises(ValidationError) as ctx:
                _call_view(view, _request({'alarm_title': 'x'}))
        self.assertIn('severity 不能为空', str(ctx.exception))


class AIUsageTests(SimpleTestCase):
    def test_usage_aggregates_totals(self):
        def handler(sql, params):
            if 'GROUP BY date' in sql:
                return _Result(rows=[
                    {'date': '2026-12-01', 'requests': 2, 'input_tokens': 10,
                     'output_tokens': 4, 'estimated_cost': 0.000012,
                     'success_count': 2, 'error_count': 0},
                    {'date': '2026-12-02', 'requests': 3, 'input_tokens': 20,
                     'output_tokens': 6, 'estimated_cost': 0.0003,
                     'success_count': 2, 'error_count': 1},
                ])
            return _Result(rows=[
                {'scene': 'command', 'requests': 5, 'input_tokens': 30,
                 'output_tokens': 10, 'estimated_cost': 0.000312},
            ])

        conn = _FakeConn(handler)
        payload = ai_analysis_ops.usage_summary(conn, 7)
        self.assertEqual(payload['days'], 7)
        self.assertEqual(payload['totals']['requests'], 5)
        self.assertEqual(payload['totals']['error_count'], 1)
        self.assertEqual(payload['totals']['estimated_cost'], 0.000312)
        self.assertEqual(len(payload['by_date']), 2)
        self.assertEqual(payload['by_scene'][0]['scene'], 'command')
        self.assertIn('GROUP BY scene', conn.calls[1][0])

    def test_usage_view_uses_normalized_days(self):
        conn = _FakeConn()
        with mock.patch.object(
            ai_analysis_views, 'engine_connection', return_value=_connection(conn),
        ), mock.patch.object(
            ai_analysis_ops, 'usage_summary',
            return_value={'days': 30, 'totals': {}, 'by_date': [], 'by_scene': []},
        ) as summary:
            response = _call_view(AIUsageView(), _request(params={'days': '30'}, method='GET'))
        self.assertEqual(response.data['days'], 30)
        self.assertEqual(summary.call_args.args[1], 30)

    def test_usage_view_rejects_bad_days(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            _call_view(AIUsageView(), _request(params={'days': 'x'}, method='GET'))
        with self.assertRaises(ValidationError):
            _call_view(AIUsageView(), _request(params={'days': '400'}, method='GET'))


class AIAuditTests(SimpleTestCase):
    def test_filters_default_to_outbound(self):
        filters = ai_analysis_ops.normalize_audit_filters({})
        self.assertEqual(filters['source'], 'outbound')
        self.assertEqual(filters['page'], 1)
        self.assertEqual(filters['page_size'], 20)

    def test_filters_reject_unknown_source(self):
        with self.assertRaises(ValueError):
            ai_analysis_ops.normalize_audit_filters({'source': 'dns'})

    def test_outbound_audit_applies_filters_and_paging(self):
        calls = []

        def handler(sql, params):
            calls.append((sql, params))
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 3})
            return _Result(rows=[{
                'id': 'a1', 'request_id': 'r1', 'scene': 'command',
                'provider_type': 'local', 'model_code': 'm1', 'decision': 'allow',
                'max_data_level': 'INTERNAL', 'status': 'success', 'error_code': '',
                'input_tokens': 1, 'output_tokens': 2, 'payload_bytes': 10,
                'created_at': '2026-12-02T00:00:00+00:00',
            }])

        filters = ai_analysis_ops.normalize_audit_filters({
            'scene': 'command', 'decision': 'allow', 'page': '2', 'page_size': '10',
        })
        payload = ai_analysis_ops.list_audit(_FakeConn(handler), filters)
        self.assertEqual(payload['source'], 'outbound')
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['total_pages'], 1)
        count_sql, count_params = calls[0]
        self.assertIn('scene = ?', count_sql)
        self.assertIn('decision = ?', count_sql)
        self.assertEqual(count_params[-2:], ['command', 'allow'])
        self.assertEqual(calls[1][1][-2:], [10, 10])

    def test_event_audit_filters_ai_targets_and_categories(self):
        calls = []

        def handler(sql, params):
            calls.append((sql, params))
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 1})
            return _Result(rows=[{
                'id': 'e1', 'event_type': 'netops.prompt.update', 'category': 'ai',
                'severity': 'info', 'status': 'success', 'actor_username': 'tester',
                'target_type': 'ai_prompt', 'target_id': 'p1', 'target_name': '命令解释',
                'summary': '更新', 'created_at': '2026-12-02T00:00:00+00:00',
            }])

        filters = ai_analysis_ops.normalize_audit_filters({'source': 'events', 'status': 'success'})
        payload = ai_analysis_ops.list_audit(_FakeConn(handler), filters)
        self.assertEqual(payload['source'], 'events')
        self.assertEqual(payload['items'][0]['target_type'], 'ai_prompt')
        count_sql, count_params = calls[0]
        self.assertIn('target_type IN', count_sql)
        self.assertIn('category IN', count_sql)
        self.assertIn('status = ?', count_sql)
        self.assertEqual(count_params[-1], 'success')
        self.assertIn('ai_prompt', count_params)
        self.assertIn('knowledge_document', count_params)

    def test_audit_view_returns_payload(self):
        conn = _FakeConn()
        with mock.patch.object(
            ai_analysis_views, 'engine_connection', return_value=_connection(conn),
        ), mock.patch.object(
            ai_analysis_ops, 'list_audit',
            return_value={'source': 'outbound', 'items': [], 'total': 0},
        ):
            response = _call_view(AIAuditView(), _request(method='GET'))
        self.assertEqual(response.data['source'], 'outbound')


class AIStatusTests(SimpleTestCase):
    def test_status_reports_flags(self):
        with mock.patch.object(
            ai_analysis_views, 'settings',
            SimpleNamespace(AI_ENABLED=False, EXTERNAL_AI_ENABLED=False),
        ), mock.patch(
            'netops.knowledge.ai_config.get_ai_status',
            return_value={'enabled': False, 'ready': False, 'message': 'AI 默认关闭'},
        ):
            response = _call_view(AIStatusView(), _request(method='GET'))
        self.assertFalse(response.data['ai_enabled'])
        self.assertFalse(response.data['external_enabled'])
        self.assertEqual(response.data['status']['message'], 'AI 默认关闭')

    def test_status_falls_back_when_query_fails(self):
        with mock.patch.object(
            ai_analysis_views, 'settings',
            SimpleNamespace(AI_ENABLED=True, EXTERNAL_AI_ENABLED=True),
        ), mock.patch(
            'netops.knowledge.ai_config.get_ai_status', side_effect=RuntimeError('db down'),
        ):
            response = _call_view(AIStatusView(), _request(method='GET'))
        self.assertTrue(response.data['ai_enabled'])
        self.assertFalse(response.data['status']['ready'])
        self.assertIn('db down', response.data['status']['message'])
