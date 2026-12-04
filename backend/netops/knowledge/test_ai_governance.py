"""AI 配置生成与变更草稿接口的单元测试（不调用真实模型与数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.services import change_governance, config_generation
from netops.knowledge import governance_ops, governance_views
from netops.knowledge.governance_views import AiConfigDraftView, AiConfigGenerateView

ACTOR = {
    'id': 'u1', 'username': 'alice', 'tenant_id': 'tenant-a', 'role': 'operator',
}
COMMANDS = ['interface GigabitEthernet0/0/1', 'description uplink']
VERIFY = ['display interface GigabitEthernet0/0/1']
ROLLBACK = ['undo description']

GENERATED = {
    'intent': '给上联口加描述',
    'vendor': 'Huawei',
    'platform': 'huawei_vrp',
    'commands': COMMANDS,
    'verification_commands': VERIFY,
    'rollback_commands': ROLLBACK,
    'summary': '新增上联口描述',
    'safety_warnings': [],
    'requires_approval': True,
    'request_id': 'req_1',
}


def _request(method='POST', data=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(
            reverse('netops-ai-governance-generate'),
            '/api/netops/ai/governance/generate-config/',
        )
        self.assertEqual(
            reverse('netops-ai-governance-draft'),
            '/api/netops/ai/governance/create-draft/',
        )

    def test_permissions(self):
        self.assertEqual(AiConfigGenerateView.required_permissions, ('aiops.chat.analyze',))
        self.assertEqual(AiConfigDraftView.required_permissions, ('aiops.chat.analyze',))


class TokenTests(SimpleTestCase):
    def _issue(self, user=ACTOR, warnings=False):
        return governance_ops.issue_plan_token(user, COMMANDS, VERIFY, ROLLBACK, warnings)

    def test_valid_token_roundtrip(self):
        token = self._issue()
        claims = governance_ops.verify_plan_token(ACTOR, token, COMMANDS, VERIFY, ROLLBACK)
        self.assertEqual(claims['u'], 'u1')
        self.assertEqual(claims['t'], 'tenant-a')
        self.assertFalse(claims['w'])

    def test_warning_flag_is_bound(self):
        token = self._issue(warnings=True)
        claims = governance_ops.verify_plan_token(ACTOR, token, COMMANDS, VERIFY, ROLLBACK)
        self.assertTrue(claims['w'])

    def test_tampered_commands_are_rejected(self):
        token = self._issue()
        with self.assertRaisesMessage(governance_ops.PlanTokenError, '不一致'):
            governance_ops.verify_plan_token(
                ACTOR, token, ['shutdown'], VERIFY, ROLLBACK,
            )

    def test_wrong_user_is_rejected(self):
        token = self._issue()
        with self.assertRaisesMessage(governance_ops.PlanTokenError, '不匹配'):
            governance_ops.verify_plan_token(
                {**ACTOR, 'id': 'u2'}, token, COMMANDS, VERIFY, ROLLBACK,
            )

    def test_garbage_token_is_rejected(self):
        with self.assertRaisesMessage(governance_ops.PlanTokenError, '无效'):
            governance_ops.verify_plan_token(ACTOR, 'not-a-token', COMMANDS, VERIFY, ROLLBACK)

    def test_expired_token_is_rejected(self):
        with mock.patch.object(governance_ops.time, 'time', return_value=1000):
            token = self._issue()
        with mock.patch.object(governance_ops.time, 'time', return_value=1000 + 1801):
            with self.assertRaisesMessage(governance_ops.PlanTokenError, '已过期'):
                governance_ops.verify_plan_token(ACTOR, token, COMMANDS, VERIFY, ROLLBACK)


class GenerateTests(SimpleTestCase):
    def test_validation_rejects_before_engine(self):
        with mock.patch.object(
            config_generation.config_generation_service, 'generate_config',
        ) as call:
            with self.assertRaisesMessage(ValueError, 'intent 不能为空'):
                governance_ops.generate_config(ACTOR, {})
            with self.assertRaisesMessage(ValueError, 'intent 不能超过 2000'):
                governance_ops.generate_config(ACTOR, {'intent': 'x' * 2001})
            with self.assertRaisesMessage(ValueError, 'vendor 不能超过 64'):
                governance_ops.generate_config(ACTOR, {'intent': 'i', 'vendor': 'v' * 65})
            with self.assertRaisesMessage(ValueError, 'platform 不能超过 64'):
                governance_ops.generate_config(ACTOR, {'intent': 'i', 'platform': 'p' * 65})
        call.assert_not_called()

    def test_generate_projects_and_signs(self):
        with mock.patch.object(
            config_generation.config_generation_service, 'generate_config',
            new=mock.AsyncMock(return_value=dict(GENERATED)),
        ) as call:
            payload = governance_ops.generate_config(
                ACTOR, {'intent': ' 给上联口加描述 '},
            )
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['intent'], '给上联口加描述')
        self.assertEqual(kwargs['vendor'], 'Huawei')
        self.assertEqual(kwargs['platform'], 'huawei_vrp')
        self.assertEqual(kwargs['user_id'], 'alice')
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(kwargs['roles'], ['operator'])
        self.assertEqual(payload['commands'], COMMANDS)
        self.assertTrue(payload['requires_approval'])
        self.assertEqual(payload['expires_in'], 1800)
        self.assertTrue(payload['plan_token'])
        claims = governance_ops.verify_plan_token(
            ACTOR, payload['plan_token'], COMMANDS, VERIFY, ROLLBACK,
        )
        self.assertEqual(claims['u'], 'u1')

    def test_generate_without_commands_has_no_token(self):
        with mock.patch.object(
            config_generation.config_generation_service, 'generate_config',
            new=mock.AsyncMock(return_value={'commands': [], 'request_id': 'req_0'}),
        ):
            payload = governance_ops.generate_config(ACTOR, {'intent': 'i'})
        self.assertEqual(payload['commands'], [])
        self.assertEqual(payload['plan_token'], '')


class DraftTests(SimpleTestCase):
    def _payload(self, warnings=False, **overrides):
        token = governance_ops.issue_plan_token(
            ACTOR, COMMANDS, VERIFY, ROLLBACK, warnings,
        )
        payload = {
            'title': '变更上联口描述',
            'device_id': 'dev_1',
            'commands': COMMANDS,
            'verification_commands': VERIFY,
            'rollback_commands': ROLLBACK,
            'plan_token': token,
            'risk_acknowledged': False,
        }
        payload.update(overrides)
        return payload

    def test_draft_calls_engine_with_requester(self):
        with mock.patch.object(
            change_governance.change_governance_service, 'create_change_draft',
            return_value={
                'change_id': 'chg_1', 'order_number': 'CO-1', 'title': '变更上联口描述',
                'device_id': 'dev_1', 'status': 'draft',
                'requires_human_approval': True,
                'created_at': '2026-12-04T00:00:00+00:00',
            },
        ) as call:
            result = governance_ops.create_draft(ACTOR, self._payload())
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['title'], '变更上联口描述')
        self.assertEqual(kwargs['device_id'], 'dev_1')
        self.assertEqual(kwargs['commands'], COMMANDS)
        self.assertEqual(kwargs['created_by'], 'alice')
        self.assertEqual(kwargs['requester_id'], 'u1')
        self.assertEqual(kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(result['change_id'], 'chg_1')
        self.assertEqual(result['command_count'], 2)
        self.assertTrue(result['requires_human_approval'])

    def test_warnings_require_risk_acknowledgement(self):
        with mock.patch.object(
            change_governance.change_governance_service, 'create_change_draft',
        ) as call:
            with self.assertRaisesMessage(
                governance_ops.DraftRiskNotAcknowledged, '确认风险',
            ):
                governance_ops.create_draft(ACTOR, self._payload(warnings=True))
        call.assert_not_called()

    def test_acknowledged_warnings_are_accepted(self):
        with mock.patch.object(
            change_governance.change_governance_service, 'create_change_draft',
            return_value={'change_id': 'chg_2', 'status': 'draft'},
        ) as call:
            governance_ops.create_draft(
                ACTOR, self._payload(warnings=True, risk_acknowledged=True),
            )
        call.assert_called_once()

    def test_draft_validation(self):
        with mock.patch.object(
            change_governance.change_governance_service, 'create_change_draft',
        ) as call:
            with self.assertRaisesMessage(ValueError, 'title 不能为空'):
                governance_ops.create_draft(ACTOR, {})
            with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
                governance_ops.create_draft(ACTOR, {'title': 't'})
            with self.assertRaisesMessage(ValueError, 'commands 不能为空'):
                governance_ops.create_draft(
                    ACTOR, {'title': 't', 'device_id': 'd', 'commands': [], 'plan_token': 'x' * 20},
                )
            with self.assertRaisesMessage(ValueError, 'commands 不能超过 500 条'):
                governance_ops.create_draft(ACTOR, {
                    'title': 't', 'device_id': 'd',
                    'commands': ['c'] * 501, 'plan_token': 'x' * 20,
                })
            with self.assertRaisesMessage(governance_ops.PlanTokenError, '无效'):
                governance_ops.create_draft(
                    ACTOR, {'title': 't', 'device_id': 'd', 'commands': ['c'], 'plan_token': 'x'},
                )
        call.assert_not_called()


class ViewTests(SimpleTestCase):
    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def _actor(self, cls):
        return mock.patch.object(cls, 'netops_user', return_value=dict(ACTOR))

    def test_generate_denied_when_ai_disabled(self):
        request = _request(data={'intent': 'i'})
        with mock.patch.object(governance_views, 'ai_enabled', return_value=False):
            with mock.patch.object(governance_ops, 'generate_config') as call:
                with self.assertRaises(PermissionDenied):
                    self._view(AiConfigGenerateView, request).post(request)
        call.assert_not_called()

    def test_generate_mirrors_event(self):
        request = _request(data={'intent': 'i'})
        result = {
            'vendor': 'Huawei', 'request_id': 'req_1', 'commands': COMMANDS,
            'safety_warnings': [], 'plan_token': 'token',
        }
        with mock.patch.object(governance_views, 'ai_enabled', return_value=True):
            with mock.patch.object(governance_ops, 'generate_config', return_value=result):
                with mock.patch.object(governance_views, 'mirror_event') as mirror:
                    with self._actor(AiConfigGenerateView):
                        response = self._view(AiConfigGenerateView, request).post(request)
        self.assertEqual(response.status_code, 200)
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'netops.ai.governance.generate')
        self.assertEqual(kwargs['metadata']['command_count'], 2)

    def test_draft_token_error_maps_403(self):
        request = _request(data={})
        with mock.patch.object(
            governance_ops, 'create_draft',
            side_effect=governance_ops.PlanTokenError('令牌无效'),
        ):
            with self._actor(AiConfigDraftView):
                with self.assertRaisesMessage(PermissionDenied, '令牌无效'):
                    self._view(AiConfigDraftView, request).post(request)

    def test_draft_risk_error_maps_409(self):
        request = _request(data={})
        with mock.patch.object(
            governance_ops, 'create_draft',
            side_effect=governance_ops.DraftRiskNotAcknowledged('请确认风险'),
        ):
            with self._actor(AiConfigDraftView):
                response_exc = None
                try:
                    self._view(AiConfigDraftView, request).post(request)
                except Exception as exc:  # noqa: BLE001 - 断言状态码
                    response_exc = exc
        self.assertIsNotNone(response_exc)
        self.assertEqual(response_exc.status_code, 409)

    def test_draft_validation_maps_400(self):
        request = _request(data={})
        with mock.patch.object(
            governance_ops, 'create_draft', side_effect=ValueError('title 不能为空。'),
        ):
            with self._actor(AiConfigDraftView):
                with self.assertRaisesMessage(ValidationError, 'title 不能为空'):
                    self._view(AiConfigDraftView, request).post(request)

    def test_draft_returns_201_and_mirrors(self):
        request = _request(data={})
        result = {
            'change_id': 'chg_1', 'order_number': 'CO-1', 'title': '变更',
            'status': 'draft', 'command_count': 2,
        }
        with mock.patch.object(governance_ops, 'create_draft', return_value=result):
            with mock.patch.object(governance_views, 'mirror_event') as mirror:
                with self._actor(AiConfigDraftView):
                    response = self._view(AiConfigDraftView, request).post(request)
        self.assertEqual(response.status_code, 201)
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'netops.ai.governance.draft')
        self.assertEqual(kwargs['resource_id'], 'chg_1')
