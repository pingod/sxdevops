"""PAM 命令事件风险解释的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import risk
from netops.pam import views as pam_views
from netops.pam.views import PamCommandEventRiskExplanationView

EVENT = 'ce1'
URL = f'/api/netops/pam/command-events/{EVENT}/risk-explanation/'


def _request():
    return SimpleNamespace(
        method='GET',
        data={},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_payload(**overrides):
    payload = {
        'command_event_id': EVENT,
        'tenant_id': 'tenant-default',
        'risk_level': 'l3',
        'policy_decision': 'confirm',
        'confirmation_required': 1,
        'reasons': ['command_changes_device_state'],
        'dimensions': {'asset_criticality': 'high'},
        'generated_by': 'deterministic_policy_explanation',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_risk_explanation_route_reverses(self):
        self.assertEqual(
            reverse(
                'netops-pam-command-risk-explanation',
                kwargs={'command_event_id': EVENT},
            ),
            URL,
        )

    def test_risk_explanation_requires_view_permission(self):
        self.assertEqual(
            PamCommandEventRiskExplanationView.required_permissions,
            ('netops.pam.view',),
        )


class ExplainCommandEventTests(SimpleTestCase):
    def _call(self, payload=None, error=None):
        kwargs = {}
        if error is not None:
            kwargs['side_effect'] = error
        else:
            kwargs['return_value'] = payload or _engine_payload()
        with mock.patch(
            'netops.engine.services.pam_audit_service.explain_command_risk',
            **kwargs,
        ) as call:
            result = risk.explain_command_event(EVENT)
        return result, call

    def test_projects_whitelist_and_normalizes_values(self):
        result, call = self._call()
        self.assertEqual(result, {
            'command_event_id': EVENT,
            'risk_level': 'L3',
            'policy_decision': 'CONFIRM',
            'confirmation_required': True,
            'reasons': ['command_changes_device_state'],
            'dimensions': {'asset_criticality': 'high'},
            'generated_by': 'deterministic_policy_explanation',
        })
        self.assertNotIn('tenant_id', result)
        call.assert_called_once_with(
            command_event_id=EVENT, tenant_id='tenant-default',
        )

    def test_invalid_reasons_and_dimensions_fall_back(self):
        result, _ = self._call(
            payload=_engine_payload(reasons='oops', dimensions='nope'),
        )
        self.assertEqual(result['reasons'], [])
        self.assertEqual(result['dimensions'], {})

    def test_missing_event_maps_value_error_to_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '命令事件不存在'):
            self._call(error=ValueError('command event not found'))

    def test_event_id_is_required_and_bounded(self):
        with self.assertRaisesMessage(ValueError, '不能为空'):
            risk.explain_command_event('')
        with self.assertRaisesMessage(ValueError, '不能超过 128 个字符'):
            risk.explain_command_event('x' * 129)


class ViewTests(SimpleTestCase):
    def _call(self, **patch_kwargs):
        view = PamCommandEventRiskExplanationView()
        view.request = _request()
        with mock.patch.object(
            pam_views.risk, 'explain_command_event', **patch_kwargs,
        ) as call:
            response = view.get(view.request, command_event_id=EVENT)
        return response, call

    def test_view_returns_payload_and_forwards_event_id(self):
        payload = {'command_event_id': EVENT, 'risk_level': 'L3'}
        response, call = self._call(return_value=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        call.assert_called_once_with(EVENT)

    def test_view_maps_missing_event_to_404(self):
        with self.assertRaisesMessage(NotFound, '命令事件不存在'):
            self._call(side_effect=LookupError('命令事件不存在'))

    def test_view_maps_validation_error_to_400(self):
        with self.assertRaisesMessage(ValidationError, '不能为空'):
            self._call(side_effect=ValueError('command_event_id 不能为空。'))
