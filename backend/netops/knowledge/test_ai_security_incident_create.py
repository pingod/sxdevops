"""AI 安全事件工单手动创建的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import security_service
from netops.knowledge import security_ops, security_views
from netops.knowledge.security_views import AiSecurityIncidentView


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _created(**overrides):
    payload = {
        'id': 'sec_inc_1',
        'tenant_id': 'tenant-a',
        'incident_type': 'secret_egress',
        'severity': 'high',
        'category': 'policy',
        'status': 'open',
        'evidence_keys': ['request_id', 'decision'],
        'created_at': '2026-12-04T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class PermissionTests(SimpleTestCase):
    def test_read_and_write_permissions(self):
        self.assertEqual(
            AiSecurityIncidentView.required_permissions, ('aiops.audit.view',),
        )
        self.assertEqual(
            AiSecurityIncidentView.required_write_permissions,
            ('aiops.audit.manage',),
        )


class CreateIncidentTests(SimpleTestCase):
    def test_defaults_and_projection_drop_tenant(self):
        with mock.patch.object(
            security_service, 'create_security_incident', return_value=_created(),
        ) as create:
            payload = security_ops.create_incident({'tenant_id': 'tenant-a'}, {})
        create.assert_called_once_with(
            tenant_id='tenant-a',
            incident_type='policy_violation',
            severity='high',
            category='policy',
            task_id=None,
            request_id=None,
            evidence={},
        )
        self.assertEqual(payload['id'], 'sec_inc_1')
        self.assertEqual(payload['incident_type'], 'secret_egress')
        self.assertEqual(payload['evidence_keys'], ['request_id', 'decision'])
        self.assertNotIn('tenant_id', payload)

    def test_fields_are_normalized_and_forwarded(self):
        with mock.patch.object(
            security_service, 'create_security_incident', return_value=_created(),
        ) as create:
            security_ops.create_incident({'tenant_id': 'tenant-a'}, {
                'incident_type': ' ATTACHMENT ',
                'severity': 'Critical',
                'category': ' attachment ',
                'task_id': ' task-1 ',
                'request_id': ' req-1 ',
                'evidence': {'request_id': 'req-1', 'decision': 'BLOCK'},
            })
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs['incident_type'], 'attachment')
        self.assertEqual(kwargs['severity'], 'critical')
        self.assertEqual(kwargs['category'], 'attachment')
        self.assertEqual(kwargs['task_id'], 'task-1')
        self.assertEqual(kwargs['request_id'], 'req-1')
        self.assertEqual(
            kwargs['evidence'], {'request_id': 'req-1', 'decision': 'BLOCK'},
        )

    def test_unknown_type_and_severity_are_rejected(self):
        with mock.patch.object(security_service, 'create_security_incident') as create:
            with self.assertRaisesMessage(ValueError, 'incident_type 仅支持'):
                security_ops.create_incident({}, {'incident_type': 'unknown'})
            with self.assertRaisesMessage(ValueError, 'severity 仅支持'):
                security_ops.create_incident({}, {'severity': 'urgent'})
        create.assert_not_called()

    def test_field_limits_are_enforced(self):
        base = {'incident_type': 'policy_violation'}
        with mock.patch.object(security_service, 'create_security_incident') as create:
            with self.assertRaisesMessage(ValueError, 'category 不能超过'):
                security_ops.create_incident(
                    {}, {**base, 'category': 'c' * 65},
                )
            with self.assertRaisesMessage(ValueError, 'task_id 不能超过'):
                security_ops.create_incident(
                    {}, {**base, 'task_id': 't' * 129},
                )
            with self.assertRaisesMessage(ValueError, 'request_id 不能超过'):
                security_ops.create_incident(
                    {}, {**base, 'request_id': 'r' * 257},
                )
            with self.assertRaisesMessage(ValueError, 'evidence 必须是对象'):
                security_ops.create_incident({}, {**base, 'evidence': []})
            with self.assertRaisesMessage(ValueError, 'evidence 不能超过'):
                security_ops.create_incident(
                    {}, {**base, 'evidence': {
                        f'k{index}': 'v'
                        for index in range(
                            security_ops.MAX_INCIDENT_EVIDENCE_KEYS + 1
                        )
                    }},
                )
        create.assert_not_called()

    def test_evidence_keys_are_bounded(self):
        keys = [f'key-{index}' for index in range(80)]
        with mock.patch.object(
            security_service, 'create_security_incident',
            return_value=_created(evidence_keys=keys),
        ):
            payload = security_ops.create_incident({}, {})
        self.assertEqual(
            len(payload['evidence_keys']), security_ops.MAX_INCIDENT_EVIDENCE_KEYS,
        )


class CreateIncidentViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityIncidentView()
        view.request = request
        return view

    def test_post_returns_created_and_mirrors_event(self):
        request = _request({'incident_type': 'secret_egress'})
        created = {
            'id': 'sec_inc_1',
            'incident_type': 'secret_egress',
            'severity': 'high',
            'category': 'policy',
            'status': 'open',
            'evidence_keys': ['request_id'],
            'created_at': '2026-12-04T10:00:00+00:00',
        }
        with mock.patch.object(
            AiSecurityIncidentView, 'netops_user', return_value={'tenant_id': 'tenant-a'},
        ):
            with mock.patch.object(
                security_ops, 'create_incident', return_value=created,
            ) as create:
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(request).post(request)
        create.assert_called_once_with(
            {'tenant_id': 'tenant-a'}, {'incident_type': 'secret_egress'},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, created)
        mirror.assert_called_once()
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'aiops.security.incident.create')
        self.assertEqual(kwargs['resource_id'], 'sec_inc_1')
        self.assertEqual(kwargs['metadata']['evidence_key_count'], 1)

    def test_post_maps_validation_error(self):
        request = _request({'incident_type': 'unknown'})
        with mock.patch.object(
            AiSecurityIncidentView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'create_incident',
                side_effect=ValueError('incident_type 仅支持 policy_violation。'),
            ):
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    with self.assertRaisesMessage(ValidationError, 'incident_type 仅支持'):
                        self._view(request).post(request)
        mirror.assert_not_called()
