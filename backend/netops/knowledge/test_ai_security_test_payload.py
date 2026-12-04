"""AI 安全策略试运行的单元测试（不访问 nexora 数据库、模型或提供商）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import gateway
from netops.engine.ai.security.classification import DataLevel, Finding, SecurityAction
from netops.engine.ai.security.gateway import SecurityBlocked
from netops.knowledge import security_ops
from netops.knowledge.security_views import AiSecurityTestPayloadView


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _messages(count=1):
    return [{'role': 'user', 'content': f'content-{index}'} for index in range(count)]


def _result():
    return SimpleNamespace(
        action=SecurityAction.MINIMIZE,
        level=DataLevel.L2_IDENTIFIER,
        metadata={
            'finding_categories': ['secret', 'pii', 'secret'],
            'policy_version': 'sec-v2.0',
            'classification': 'INTERNAL',
            'security_mode': 'classification',
            'scope': {'tenant': 'tenant-a'},
        },
        as_provider_json=lambda: '{"messages":[]}',
    )


def _blocked():
    return SecurityBlocked(
        'sensitive context is not eligible',
        findings=[
            Finding(DataLevel.L3_SENSITIVE, 'secret'),
            Finding(DataLevel.L4_PROHIBITED, 'private_key'),
            Finding(DataLevel.L3_SENSITIVE, 'secret'),
        ],
        reason_code='AI_SECURITY_SENSITIVE_DATA',
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-security-test-payload'),
            '/api/netops/ai/security/test-payload/',
        )

    def test_requires_audit_view(self):
        self.assertEqual(
            AiSecurityTestPayloadView.required_permissions, ('aiops.audit.view',),
        )


class NormalizeTests(SimpleTestCase):
    def test_defaults_and_trimming(self):
        request = security_ops.normalize_test_payload({
            'messages': [{'role': ' user ', 'content': ' hello '}],
            'task_id': ' t1 ',
            'workspace_id': ' ws ',
        })
        self.assertEqual(request['messages'], [{'role': 'user', 'content': 'hello'}])
        self.assertEqual(request['task_id'], 't1')
        self.assertEqual(request['workspace_id'], 'ws')
        self.assertEqual(request['provider_type'], 'deepseek')
        self.assertIsNone(request['data_classification'])
        self.assertIsNone(request['data_region'])
        self.assertIsNone(request['site_id'])
        self.assertIsNone(request['document_scope'])
        self.assertEqual(
            security_ops.normalize_test_payload({'messages': _messages()})['task_id'],
            'dry-run',
        )

    def test_messages_are_required_and_bounded(self):
        with self.assertRaisesMessage(ValueError, 'messages 至少需要 1 条'):
            security_ops.normalize_test_payload({})
        with self.assertRaisesMessage(ValueError, 'messages 至少需要 1 条'):
            security_ops.normalize_test_payload({'messages': []})
        with self.assertRaisesMessage(ValueError, 'messages 至少需要 1 条'):
            security_ops.normalize_test_payload({'messages': 'hello'})
        with self.assertRaisesMessage(ValueError, 'messages 不能超过'):
            security_ops.normalize_test_payload(
                {'messages': _messages(security_ops.MAX_DRY_RUN_MESSAGES + 1)},
            )

    def test_message_fields_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'messages[1] 必须是对象'):
            security_ops.normalize_test_payload({'messages': ['hello']})
        with self.assertRaisesMessage(ValueError, 'messages[1].role 不能为空'):
            security_ops.normalize_test_payload(
                {'messages': [{'role': ' ', 'content': 'x'}]},
            )
        with self.assertRaisesMessage(ValueError, 'messages[1].content 不能为空'):
            security_ops.normalize_test_payload(
                {'messages': [{'role': 'user', 'content': ''}]},
            )
        with self.assertRaisesMessage(ValueError, 'messages[1].content 不能超过'):
            security_ops.normalize_test_payload({
                'messages': [{
                    'role': 'user',
                    'content': 'x' * (security_ops.MAX_MESSAGE_CONTENT + 1),
                }],
            })

    def test_optional_fields_are_validated(self):
        base = {'messages': _messages()}
        with self.assertRaisesMessage(ValueError, 'tools 必须是数组'):
            security_ops.normalize_test_payload({**base, 'tools': {}})
        with self.assertRaisesMessage(ValueError, 'tools 不能超过'):
            security_ops.normalize_test_payload({
                **base,
                'tools': [{}] * (security_ops.MAX_DRY_RUN_TOOLS + 1),
            })
        with self.assertRaisesMessage(ValueError, 'tools 的每一项都必须是对象'):
            security_ops.normalize_test_payload({**base, 'tools': ['x']})
        with self.assertRaisesMessage(ValueError, 'document_scope 必须是对象'):
            security_ops.normalize_test_payload({**base, 'document_scope': []})
        with self.assertRaisesMessage(ValueError, 'document_scope 不能超过'):
            security_ops.normalize_test_payload({
                **base,
                'document_scope': {
                    f'k{index}': 'v'
                    for index in range(security_ops.MAX_DRY_RUN_SCOPE_KEYS + 1)
                },
            })
        with self.assertRaisesMessage(ValueError, 'provider_type 不能超过'):
            security_ops.normalize_test_payload({
                **base,
                'provider_type': 'p' * (security_ops.MAX_DRY_RUN_PROVIDER + 1),
            })

    def test_tools_and_document_scope_pass_through(self):
        request = security_ops.normalize_test_payload({
            'messages': _messages(),
            'tools': [{'name': 'read_only'}],
            'document_scope': {'site': 'site-1'},
        })
        self.assertEqual(request['tools'], [{'name': 'read_only'}])
        self.assertEqual(request['document_scope'], {'site': 'site-1'})


class TestPayloadTests(SimpleTestCase):
    def test_success_projects_without_content(self):
        data = {
            'messages': [{'role': 'user', 'content': 'secret text'}],
            'tenant_id': 'tenant-evil',
            'provider_type': 'anthropic',
            'data_classification': 'INTERNAL',
            'data_region': 'cn',
            'workspace_id': 'ws-1',
            'site_id': 'site-1',
            'document_scope': {'site': 'site-1'},
        }
        with mock.patch.object(
            gateway.ai_security_gateway, 'protect', return_value=_result(),
        ) as protect:
            payload = security_ops.test_payload(
                {'username': 'auditor', 'tenant_id': 'tenant-a'}, data,
            )
        kwargs = protect.call_args.kwargs
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(kwargs['user_id'], 'auditor')
        self.assertEqual(kwargs['task_id'], 'dry-run')
        self.assertEqual(
            protect.call_args.args[0],
            [{'role': 'user', 'content': 'secret text'}],
        )
        self.assertEqual(kwargs['provider_type'], 'anthropic')
        self.assertEqual(kwargs['data_classification'], 'INTERNAL')
        self.assertEqual(kwargs['data_region'], 'cn')
        self.assertEqual(kwargs['document_scope'], {'site': 'site-1'})
        self.assertEqual(payload['decision'], 'MINIMIZE')
        self.assertEqual(payload['max_data_level'], 'L2')
        self.assertEqual(payload['finding_categories'], ['secret', 'pii'])
        self.assertEqual(payload['payload_bytes'], len('{"messages":[]}'.encode('utf-8')))
        self.assertFalse(payload['external_call_made'])
        self.assertEqual(payload['policy_version'], 'sec-v2.0')
        self.assertEqual(payload['classification'], 'INTERNAL')
        self.assertEqual(payload['security_mode'], 'classification')
        self.assertNotIn('messages', payload)
        self.assertNotIn('secret text', str(payload))

    def test_blocked_projection(self):
        with mock.patch.object(
            gateway.ai_security_gateway, 'protect', side_effect=_blocked(),
        ):
            payload = security_ops.test_payload({}, {'messages': _messages()})
        self.assertEqual(payload['decision'], 'BLOCK')
        self.assertEqual(payload['max_data_level'], 'L4')
        self.assertEqual(payload['finding_categories'], ['private_key', 'secret'])
        self.assertEqual(payload['reason_code'], 'AI_SECURITY_SENSITIVE_DATA')
        self.assertEqual(payload['reason'], payload['user_message'])
        self.assertTrue(payload['user_message'])
        self.assertFalse(payload['external_call_made'])

    def test_blocked_without_findings_keeps_unknown_level(self):
        error = SecurityBlocked('policy disabled', reason_code='AI_SECURITY_POLICY_DISABLED')
        with mock.patch.object(
            gateway.ai_security_gateway, 'protect', side_effect=error,
        ):
            payload = security_ops.test_payload({}, {'messages': _messages()})
        self.assertEqual(payload['decision'], 'BLOCK')
        self.assertEqual(payload['max_data_level'], 'unknown')
        self.assertEqual(payload['finding_categories'], [])
        self.assertEqual(payload['reason_code'], 'AI_SECURITY_POLICY_DISABLED')

    def test_validation_happens_before_engine_call(self):
        with mock.patch.object(gateway.ai_security_gateway, 'protect') as protect:
            with self.assertRaisesMessage(ValueError, 'messages 至少需要 1 条'):
                security_ops.test_payload({}, {})
        protect.assert_not_called()


class ViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityTestPayloadView()
        view.request = request
        return view

    def test_view_returns_payload(self):
        request = _request({'messages': _messages()})
        response_payload = {'decision': 'ALLOW', 'external_call_made': False}
        with mock.patch.object(AiSecurityTestPayloadView, 'netops_user', return_value={}):
            with mock.patch.object(
                security_ops, 'test_payload', return_value=response_payload,
            ) as call:
                response = self._view(request).post(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, response_payload)
        self.assertEqual(call.call_args.args[1], {'messages': _messages()})

    def test_view_maps_validation_error(self):
        request = _request({})
        with mock.patch.object(AiSecurityTestPayloadView, 'netops_user', return_value={}):
            with mock.patch.object(
                security_ops, 'test_payload', side_effect=ValueError('messages 至少需要 1 条。'),
            ):
                with self.assertRaisesMessage(ValidationError, 'messages 至少需要 1 条'):
                    self._view(request).post(request)
