"""PAM 行为风险识别接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import behavior_risk_ops
from netops.pam import behavior_risk_views
from netops.pam.behavior_risk_views import PamBehaviorRiskView

ENGINE = 'netops.engine.services.pam_audit_service.detect_behavior_risk'
URL = '/api/netops/pam/behavior-risk/'


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_result(**overrides):
    payload = {
        'id': 'beh_1',
        'tenant_id': 'tenant-default',
        'user_id': 'tester',
        'session_id': 's1',
        'risk_level': 'L2',
        'risk_score': 45,
        'signals': {'many_sessions': True, 'off_hours': False, 'bulk_download': True},
        'state': 'open',
        'created_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_behavior_risk_route_reverses(self):
        self.assertEqual(reverse('netops-pam-behavior-risk'), URL)

    def test_behavior_risk_requires_operate(self):
        self.assertEqual(
            PamBehaviorRiskView.required_permissions, ('netops.pam.operate',),
        )


class NormalizeTests(SimpleTestCase):
    def test_metrics_default_to_zero_and_false(self):
        metrics = behavior_risk_ops.normalize_metrics(None)
        self.assertEqual(metrics['concurrent_sessions'], 0)
        self.assertEqual(metrics['blocked_commands'], 0)
        self.assertFalse(metrics['off_hours'])
        self.assertFalse(metrics['critical_asset'])

    def test_metrics_accept_numeric_strings_and_truthy_flags(self):
        metrics = behavior_risk_ops.normalize_metrics({
            'concurrent_sessions': '6',
            'blocked_commands': 2,
            'downloads': '12',
            'write_commands': 0,
            'off_hours': 'yes',
            'critical_asset': True,
        })
        self.assertEqual(metrics['concurrent_sessions'], 6)
        self.assertEqual(metrics['downloads'], 12)
        self.assertTrue(metrics['off_hours'])
        self.assertTrue(metrics['critical_asset'])

    def test_count_metrics_reject_negative_bool_or_text(self):
        for value in (True, 'abc', 1.5):
            with self.assertRaisesMessage(ValueError, '必须是非负整数'):
                behavior_risk_ops.normalize_metrics({'downloads': value})
        for value in (-1, 1_000_001):
            with self.assertRaisesMessage(ValueError, '必须在 0–1000000 之间'):
                behavior_risk_ops.normalize_metrics({'downloads': value})

    def test_flag_metrics_reject_other_values(self):
        with self.assertRaisesMessage(ValueError, 'off_hours 必须是布尔值'):
            behavior_risk_ops.normalize_metrics({'off_hours': 'maybe'})

    def test_metrics_must_be_object(self):
        for value in ('raw', [1, 2], 3):
            with self.assertRaisesMessage(ValueError, 'metrics 必须是 JSON 对象'):
                behavior_risk_ops.normalize_metrics(value)

    def test_session_id_is_bounded(self):
        self.assertEqual(behavior_risk_ops.normalize_session_id(' s1 '), 's1')
        self.assertIsNone(behavior_risk_ops.normalize_session_id(''))
        with self.assertRaisesMessage(ValueError, '不能超过 128 个字符'):
            behavior_risk_ops.normalize_session_id('s' * 129)


class DetectTests(SimpleTestCase):
    def test_calls_engine_with_tenant_user_and_metrics(self):
        with mock.patch(ENGINE, return_value=_engine_result()) as call:
            payload = behavior_risk_ops.detect(
                {'username': 'tester', 'tenant_id': 'tenant-a'},
                {'session_id': 's1', 'metrics': {'concurrent_sessions': 5}},
            )
        call.assert_called_once_with(
            tenant_id='tenant-a',
            user_id='tester',
            session_id='s1',
            metrics={
                'concurrent_sessions': 5,
                'blocked_commands': 0,
                'downloads': 0,
                'write_commands': 0,
                'off_hours': False,
                'critical_asset': False,
            },
        )
        self.assertEqual(payload['risk_level'], 'L2')
        self.assertEqual(payload['risk_score'], 45)
        self.assertEqual(payload['signals'], {'many_sessions': True, 'bulk_download': True})
        self.assertNotIn('tenant_id', payload)

    def test_tenant_defaults_and_user_falls_back_to_id(self):
        with mock.patch(ENGINE, return_value=_engine_result()) as call:
            behavior_risk_ops.detect({'id': 'u-1'}, {})
        self.assertEqual(call.call_args.kwargs['tenant_id'], 'tenant-default')
        self.assertEqual(call.call_args.kwargs['user_id'], 'u-1')
        self.assertIsNone(call.call_args.kwargs['session_id'])

    def test_score_is_clamped(self):
        with mock.patch(ENGINE, return_value=_engine_result(risk_score='180')):
            payload = behavior_risk_ops.detect({}, {})
        self.assertEqual(payload['risk_score'], 100)

    def test_invalid_metrics_do_not_reach_engine(self):
        with mock.patch(ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'metrics 必须是 JSON 对象'):
                behavior_risk_ops.detect({}, {'metrics': 'raw'})
        call.assert_not_called()


class ViewTests(SimpleTestCase):
    def _call(self, data):
        view = PamBehaviorRiskView()
        request = _request(data)
        with mock.patch.object(PamBehaviorRiskView, 'netops_user', return_value={'username': 'tester'}):
            with mock.patch.object(behavior_risk_views, 'mirror_event') as mirror:
                response = view.post(request)
        return response, mirror

    def test_view_returns_payload_and_writes_event_wall(self):
        projected = behavior_risk_ops._project(_engine_result())
        with mock.patch.object(behavior_risk_ops, 'detect', return_value=projected) as detect:
            response, mirror = self._call({'metrics': {'downloads': 12}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, projected)
        self.assertEqual(detect.call_args.args[1], {'metrics': {'downloads': 12}})
        self.assertEqual(mirror.call_args.kwargs['action'], 'pam.behavior_risk.detect')

    def test_view_maps_validation_error_to_400(self):
        with mock.patch.object(behavior_risk_ops, 'detect', side_effect=ValueError('metrics 必须是 JSON 对象。')):
            with self.assertRaisesMessage(ValidationError, 'metrics 必须是 JSON 对象'):
                self._call({'metrics': 'raw'})

    def test_view_maps_permission_error_to_403(self):
        with mock.patch.object(behavior_risk_ops, 'detect', side_effect=PermissionError('没有识别行为风险的权限。')):
            with self.assertRaisesMessage(PermissionDenied, '没有识别行为风险的权限'):
                self._call({})
