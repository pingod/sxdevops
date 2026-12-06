"""故障事件 Playbook 联动执行：建议白名单、审批前置校验与审计入口。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import incident_views
from netops.monitoring.incident_views import IncidentViewSet


@contextmanager
def _connection():
    yield object()


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _payload(*, manual=True, device_id='dev-1'):
    return {
        'items': [{
            'scenario_id': 'readonly-check',
            'name_zh': '只读检查',
            'device_id': device_id,
            'manual_execution_allowed': manual,
            'execution_allowed': False,
        }],
    }


def _body(**overrides):
    data = {
        'confirmed': True,
        'reason': '排查链路抖动',
        'change_order_id': 'CO-1',
        'dry_run': True,
    }
    data.update(overrides)
    return data


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-incident-execute-playbook', kwargs={
                'pk': 'i1', 'scenario_id': 'readonly-check',
            }),
            '/api/netops/incidents/i1/playbooks/readonly-check/execute/',
        )

    def test_requires_playbook_execute(self):
        self.assertEqual(
            IncidentViewSet.rbac_permissions['execute_playbook'],
            'netops.playbook.execute',
        )


class ExecutePlaybookTests(SimpleTestCase):
    def _post(self, data, payload=None, create=None):
        request = _request(data)
        view = IncidentViewSet()
        view.request = request
        with mock.patch.object(incident_views, '_require_permission'), \
                mock.patch.object(IncidentViewSet, 'netops_user', return_value={'username': 'alice'}), \
                mock.patch.object(incident_views, 'engine_connection', _connection), \
                mock.patch.object(
                    incident_views._incidents(), 'recommend_incident_playbooks',
                    return_value=payload if payload is not None else _payload(),
                ), \
                mock.patch.object(incident_views, 'mirror_event') as mirror, \
                mock.patch(
                    'netops.automation.playbook_runs.create_execution',
                    return_value=create if create is not None else {
                        'id': 'run-1', 'scenario_name': '只读检查',
                        'change_order_number': 'CO-1', 'status': 'pending',
                    },
                ) as service:
            response = view.execute_playbook(request, 'i1', 'readonly-check')
        return response, service, mirror

    def test_requires_confirmation_reason_and_change_order(self):
        cases = (
            (_body(confirmed=False), '请先确认执行影响'),
            (_body(reason='  '), '请填写执行说明'),
            (_body(change_order_id=''), '必须关联实施中的配置变更工单'),
        )
        for data, message in cases:
            with self.assertRaisesMessage(ValidationError, message):
                self._post(data)

    def test_rejects_scenario_outside_recommendations(self):
        with self.assertRaisesMessage(ValidationError, '不在当前故障事件的建议列表'):
            self._post(_body(), payload={'items': []})

    def test_rejects_manual_execution_disallowed(self):
        with self.assertRaisesMessage(ValidationError, '不允许手动执行'):
            self._post(_body(), payload=_payload(manual=False))

    def test_success_uses_recommended_device_and_audits(self):
        response, service, mirror = self._post(_body())
        self.assertEqual(response.status_code, 201)
        kwargs = service.call_args.kwargs
        self.assertEqual(kwargs['user'], {'username': 'alice'})
        payload = service.call_args.args[0]
        self.assertEqual(payload['device_ids'], ['dev-1'])
        self.assertEqual(payload['scenario_id'], 'readonly-check')
        self.assertEqual(payload['change_order_id'], 'CO-1')
        self.assertTrue(payload['dry_run'])
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.incident.playbook.execute',
        )
