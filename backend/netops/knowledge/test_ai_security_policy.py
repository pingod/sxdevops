"""AI 安全策略只读视图的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import dev_passthrough as passthrough_module, gateway
from netops.knowledge import security_ops
from netops.knowledge.security_views import AiSecurityPolicyView


def _request(method='GET'):
    return SimpleNamespace(
        method=method,
        query_params={},
        data={},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _policy(**overrides):
    payload = {
        'policy_version': 'sec-v2.0',
        'external_ai_enabled': True,
        'kill_switch': False,
        'max_payload_bytes': 256000,
        'identifiers_must_be_tokenized': True,
        'allow_sensitive_minimization': True,
        'allowed_provider_types': ('anthropic', 'openai'),
        'allowed_classifications': ('PUBLIC', 'INTERNAL'),
        'allowed_data_regions': ('cn', 'global'),
        'provider_kill_switches': {'openai': True},
        'tenant_kill_switches': {'tenant-a': False},
        'scope_rules': {'tenant': ['tenant-a'], 'site': 'site-1'},
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def _passthrough(**overrides):
    payload = {
        'supported': True,
        'configured': True,
        'enabled': False,
        'expires_at': '',
        'remaining_seconds': 0,
        'max_minutes': 15,
        'environment': 'production',
        'mode': 'blacklist',
        'secret': 'dropped',
    }
    payload.update(overrides)
    return payload


def _deployment(**overrides):
    payload = {
        'ai_enabled': True,
        'external_ai_enabled': False,
        'kill_switch': True,
        'egress_allowed': False,
        'network_write_enabled': False,
        'production_credentials_allowed': False,
    }
    payload.update(overrides)
    return payload


def _patch(stored, effective, *, passthrough=None, deployment=None):
    return (
        mock.patch.object(gateway.ai_security_gateway, 'policy', stored),
        mock.patch.object(
            gateway.ai_security_gateway, 'effective_policy', return_value=effective,
        ),
        mock.patch.object(
            passthrough_module.dev_passthrough, 'status',
            return_value=passthrough if passthrough is not None else _passthrough(),
        ),
        mock.patch.object(
            security_ops, 'deployment_status',
            return_value=deployment if deployment is not None else _deployment(),
        ),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_policy_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-security-policy'),
            '/api/netops/ai/security/policy/',
        )

    def test_policy_requires_audit_view(self):
        self.assertEqual(
            AiSecurityPolicyView.required_permissions, ('aiops.audit.view',),
        )


class PolicyProjectionTests(SimpleTestCase):
    def test_policy_projects_stored_and_effective_values(self):
        stored = _policy()
        effective = SimpleNamespace(external_ai_enabled=False, kill_switch=True)
        patches = _patch(stored, effective)
        with patches[0], patches[1], patches[2], patches[3]:
            payload = security_ops.policy()
        self.assertEqual(payload['policy_version'], 'sec-v2.0')
        self.assertTrue(payload['external_ai_enabled'])
        self.assertFalse(payload['effective']['external_ai_enabled'])
        self.assertTrue(payload['effective']['kill_switch'])
        self.assertEqual(payload['max_payload_bytes'], 256000)
        self.assertTrue(payload['identifiers_must_be_tokenized'])
        self.assertEqual(
            payload['allowed_provider_types'], ['anthropic', 'openai'],
        )
        self.assertEqual(payload['allowed_classifications'], ['PUBLIC', 'INTERNAL'])
        self.assertEqual(payload['allowed_data_regions'], ['cn', 'global'])
        self.assertEqual(payload['provider_kill_switches'], {'openai': True})
        self.assertEqual(payload['tenant_kill_switches'], {'tenant-a': False})
        self.assertEqual(
            payload['scope_rules'],
            {'tenant': ['tenant-a'], 'site': ['site-1']},
        )
        self.assertEqual(payload['deployment'], _deployment())

    def test_policy_bounds_and_filters_unexpected_values(self):
        stored = _policy(
            policy_version='v' * 200,
            allowed_provider_types=[f'p{i}' for i in range(80)],
            allowed_classifications='SECRET',
            allowed_data_regions=None,
            provider_kill_switches={f'k{i}': True for i in range(130)},
            tenant_kill_switches='bad',
            scope_rules=['bad'],
            max_payload_bytes=-5,
        )
        effective = SimpleNamespace(external_ai_enabled=True, kill_switch=False)
        patches = _patch(stored, effective)
        with patches[0], patches[1], patches[2], patches[3]:
            payload = security_ops.policy()
        self.assertEqual(len(payload['policy_version']), security_ops.MAX_POLICY_TEXT)
        self.assertEqual(
            len(payload['allowed_provider_types']), security_ops.MAX_POLICY_ITEMS,
        )
        self.assertEqual(payload['allowed_classifications'], [])
        self.assertEqual(payload['allowed_data_regions'], [])
        self.assertEqual(
            len(payload['provider_kill_switches']), security_ops.MAX_POLICY_KEYS,
        )
        self.assertEqual(payload['tenant_kill_switches'], {})
        self.assertEqual(payload['scope_rules'], {})
        self.assertEqual(payload['max_payload_bytes'], 0)

    def test_policy_degrades_when_missing_fields(self):
        stored = SimpleNamespace()
        effective = SimpleNamespace()
        patches = _patch(stored, effective, passthrough={}, deployment={})
        with patches[0], patches[1], patches[2], patches[3]:
            payload = security_ops.policy()
        self.assertEqual(payload['policy_version'], '')
        self.assertFalse(payload['external_ai_enabled'])
        self.assertEqual(payload['allowed_provider_types'], [])
        self.assertEqual(payload['provider_kill_switches'], {})
        self.assertEqual(payload['scope_rules'], {})
        self.assertEqual(payload['dev_passthrough']['max_minutes'], 0)
        self.assertEqual(payload['deployment'], {})

    def test_dev_passthrough_projection_is_bounded(self):
        status = _passthrough(
            environment='e' * 200,
            remaining_seconds=-3,
            max_minutes=-1,
            extra_field='dropped',
        )
        stored = _policy()
        patches = _patch(
            stored,
            SimpleNamespace(external_ai_enabled=True, kill_switch=False),
            passthrough=status,
        )
        with patches[0], patches[1], patches[2], patches[3]:
            payload = security_ops.policy()
        passthrough = payload['dev_passthrough']
        self.assertEqual(passthrough['remaining_seconds'], 0)
        self.assertEqual(passthrough['max_minutes'], 0)
        self.assertEqual(len(passthrough['environment']), security_ops.MAX_POLICY_TEXT)
        self.assertNotIn('extra_field', passthrough)
        self.assertNotIn('secret', passthrough)

    def test_policy_does_not_touch_database_or_gateway_state(self):
        stored = _policy()
        patches = _patch(
            stored, SimpleNamespace(external_ai_enabled=True, kill_switch=False),
        )
        with patches[0], patches[1], patches[2], patches[3]:
            security_ops.policy()
            self.assertIs(gateway.ai_security_gateway.policy, stored)


class PolicyViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityPolicyView()
        view.request = request
        return view

    def test_policy_view_returns_payload(self):
        payload = {'policy_version': 'sec-v2.0', 'effective': {'kill_switch': False}}
        with mock.patch.object(security_ops, 'policy', return_value=payload) as call:
            response = self._view(_request()).get(_request())
        call.assert_called_once_with()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)

    def test_policy_view_maps_value_error(self):
        with mock.patch.object(
            security_ops, 'policy', side_effect=ValueError('policy 读取失败。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'policy 读取失败'):
                self._view(_request()).get(_request())
