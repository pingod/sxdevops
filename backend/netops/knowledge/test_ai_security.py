"""AI 安全网关审计接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import gateway, security_service
from netops.knowledge import security_ops, security_views
from netops.knowledge.security_views import (
    AiSecurityEventView,
    AiSecurityIncidentResolveView,
    AiSecurityIncidentView,
    AiSecurityStatusView,
)


def _request(method='GET', params=None, data=None):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _event(**overrides):
    payload = {
        'id': 'evt_1',
        'request_id': 'req_1',
        'policy_version': 'v3',
        'classification': 'CONFIDENTIAL',
        'data_region': 'cn',
        'decision': 'MINIMIZE',
        'disposition': 'prepared',
        'provider_id': 'p1',
        'model_id': 'm1',
        'finding_categories': ['secret', 'pii'],
        'payload_bytes': 128,
        'error_code': '',
        'created_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


def _incident(**overrides):
    payload = {
        'id': 'inc_1',
        'task_id': 'task_1',
        'request_id': 'req_1',
        'incident_type': 'secret_egress',
        'severity': 'high',
        'category': 'policy',
        'status': 'open',
        'created_at': '2026-12-03T10:00:00+00:00',
        'resolved_at': '',
        'resolved_by': '',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_security_routes_reverse(self):
        self.assertEqual(
            reverse('netops-ai-security-status'),
            '/api/netops/ai/security/status/',
        )
        self.assertEqual(
            reverse('netops-ai-security-events'),
            '/api/netops/ai/security/events/',
        )
        self.assertEqual(
            reverse('netops-ai-security-incidents'),
            '/api/netops/ai/security/incidents/',
        )
        self.assertEqual(
            reverse(
                'netops-ai-security-incident-resolve',
                kwargs={'incident_id': 'inc_1'},
            ),
            '/api/netops/ai/security/incidents/inc_1/resolve/',
        )

    def test_permissions(self):
        for view in (AiSecurityStatusView, AiSecurityEventView, AiSecurityIncidentView):
            self.assertEqual(view.required_permissions, ('aiops.audit.view',))
        self.assertEqual(
            AiSecurityIncidentResolveView.required_permissions,
            ('aiops.audit.manage',),
        )


class FilterTests(SimpleTestCase):
    def test_event_filters_default_and_bound(self):
        filters = security_ops.normalize_event_filters({})
        self.assertEqual(filters['page'], 1)
        self.assertEqual(filters['page_size'], 20)
        self.assertEqual(filters['decision'], '')
        filters = security_ops.normalize_event_filters(
            {'page': '2', 'page_size': '999', 'decision': 'block', 'classification': 'secret'},
        )
        self.assertEqual(filters['page'], 2)
        self.assertEqual(filters['page_size'], 200)
        self.assertEqual(filters['decision'], 'BLOCK')
        self.assertEqual(filters['classification'], 'SECRET')

    def test_event_filters_reject_unknown_values(self):
        with self.assertRaisesMessage(ValueError, 'decision 仅支持'):
            security_ops.normalize_event_filters({'decision': 'bad'})
        with self.assertRaisesMessage(ValueError, 'classification 仅支持'):
            security_ops.normalize_event_filters({'classification': 'bad'})
        with self.assertRaisesMessage(ValueError, 'page 必须大于 0'):
            security_ops.normalize_event_filters({'page': '0'})

    def test_incident_filters_validate_status_and_severity(self):
        filters = security_ops.normalize_incident_filters(
            {'status': 'RESOLVED', 'severity': 'Critical', 'search': ' req '},
        )
        self.assertEqual(filters['status'], 'resolved')
        self.assertEqual(filters['severity'], 'critical')
        self.assertEqual(filters['search'], 'req')
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            security_ops.normalize_incident_filters({'status': 'closed'})
        with self.assertRaisesMessage(ValueError, 'severity 仅支持'):
            security_ops.normalize_incident_filters({'severity': 'urgent'})


class StatusTests(SimpleTestCase):
    def test_deployment_status_projects_booleans(self):
        with mock.patch.object(gateway, 'deployment_status', return_value={
            'ai_enabled': True,
            'external_ai_enabled': False,
            'kill_switch': True,
            'egress_allowed': False,
            'network_write_enabled': True,
            'production_credentials_allowed': False,
            'extra': 'dropped',
        }):
            status = security_ops.deployment_status()
        self.assertTrue(status['ai_enabled'])
        self.assertFalse(status['egress_allowed'])
        self.assertNotIn('extra', status)


class EventListTests(SimpleTestCase):
    def test_list_events_uses_tenant_and_projects(self):
        with mock.patch.object(security_service, 'count_security_events', return_value=7) as count:
            with mock.patch.object(
                security_service, 'list_security_events', return_value=[_event()],
            ) as rows:
                payload = security_ops.list_events(
                    {'tenant_id': 'tenant-a'},
                    {'decision': 'block', 'search': 'req', 'page': '2', 'page_size': '10'},
                )
        count.assert_called_once_with(
            tenant_id='tenant-a', search='req', decision='BLOCK', classification='',
        )
        rows.assert_called_once_with(
            tenant_id='tenant-a', search='req', decision='BLOCK', classification='',
            limit=10, offset=10,
        )
        self.assertEqual(payload['total'], 7)
        self.assertEqual(payload['items'][0]['finding_categories'], ['secret', 'pii'])
        self.assertEqual(payload['items'][0]['payload_bytes'], 128)
        self.assertNotIn('tenant_id', payload['items'][0])


class IncidentListTests(SimpleTestCase):
    def test_list_incidents_passes_status_and_projects(self):
        with mock.patch.object(security_service, 'count_security_incidents', return_value=2) as count:
            with mock.patch.object(
                security_service, 'list_security_incidents', return_value=[_incident()],
            ) as rows:
                payload = security_ops.list_incidents(
                    {'tenant_id': 'tenant-a'},
                    {'status': 'open', 'severity': 'high', 'page': '1', 'page_size': '20'},
                )
        count.assert_called_once_with(
            tenant_id='tenant-a', search='', severity='high', status='open',
        )
        rows.assert_called_once_with(
            tenant_id='tenant-a', search='', severity='high', status='open',
            limit=20, offset=0,
        )
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['items'][0]['incident_type'], 'secret_egress')
        self.assertNotIn('evidence_json', payload['items'][0])


class ResolveTests(SimpleTestCase):
    def test_resolve_incident_uses_current_actor(self):
        with mock.patch.object(
            security_service, 'resolve_security_incident',
            return_value={'id': 'inc_1', 'status': 'resolved', 'resolved_at': '2026-12-03T11:00:00+00:00'},
        ) as call:
            payload = security_ops.resolve_incident(
                {'username': 'auditor', 'tenant_id': 'tenant-a'}, 'inc_1',
            )
        call.assert_called_once_with(
            tenant_id='tenant-a', incident_id='inc_1', resolved_by='auditor',
        )
        self.assertEqual(payload['status'], 'resolved')

    def test_resolve_requires_incident_id(self):
        with mock.patch.object(security_service, 'resolve_security_incident') as call:
            with self.assertRaisesMessage(ValueError, 'incident_id 不能为空'):
                security_ops.resolve_incident({}, '  ')
        call.assert_not_called()


class ViewTests(SimpleTestCase):
    def _view(self, cls, request):
        view = cls()
        view.request = request
        return view

    def test_status_returns_payload(self):
        request = _request()
        with mock.patch.object(security_views, 'security_ops') as ops:
            ops.deployment_status.return_value = {'ai_enabled': False}
            response = self._view(AiSecurityStatusView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {'ai_enabled': False})

    def test_events_view_returns_payload(self):
        request = _request(params={'decision': 'BLOCK'})
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20}
        with mock.patch.object(AiSecurityEventView, 'netops_user', return_value={}):
            with mock.patch.object(security_ops, 'list_events', return_value=payload) as call:
                response = self._view(AiSecurityEventView, request).get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(call.call_args.args[1], {'decision': 'BLOCK'})

    def test_events_view_maps_validation_error(self):
        request = _request()
        with mock.patch.object(AiSecurityEventView, 'netops_user', return_value={}):
            with mock.patch.object(
                security_ops, 'list_events', side_effect=ValueError('decision 仅支持 ALLOW。'),
            ):
                with self.assertRaisesMessage(ValidationError, 'decision 仅支持'):
                    self._view(AiSecurityEventView, request).get(request)

    def test_incidents_view_maps_permission_error(self):
        request = _request()
        with mock.patch.object(AiSecurityIncidentView, 'netops_user', return_value={}):
            with mock.patch.object(
                security_ops, 'list_incidents', side_effect=PermissionError('没有权限。'),
            ):
                with self.assertRaisesMessage(PermissionDenied, '没有权限'):
                    self._view(AiSecurityIncidentView, request).get(request)

    def test_resolve_view_mirrors_event(self):
        request = _request('POST')
        payload = {'id': 'inc_1', 'status': 'resolved', 'resolved_at': '2026-12-03T11:00:00+00:00'}
        with mock.patch.object(AiSecurityIncidentResolveView, 'netops_user', return_value={}):
            with mock.patch.object(security_ops, 'resolve_incident', return_value=payload):
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(
                        AiSecurityIncidentResolveView, request,
                    ).post(request, incident_id='inc_1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['action'], 'aiops.security.incident.resolve')
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')

    def test_resolve_view_maps_lookup_error_to_404(self):
        request = _request('POST')
        with mock.patch.object(AiSecurityIncidentResolveView, 'netops_user', return_value={}):
            with mock.patch.object(
                security_ops, 'resolve_incident', side_effect=LookupError('security incident not found'),
            ):
                with self.assertRaises(NotFound):
                    self._view(AiSecurityIncidentResolveView, request).post(
                        request, incident_id='missing',
                    )
