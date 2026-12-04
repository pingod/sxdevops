"""Telemetry 发布任务详情的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services.telemetry_config_service import TelemetryServiceError
from netops.monitoring import telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet

JOB = 'job-1'
URL = f'/api/netops/telemetry/jobs/{JOB}/'
USER = {
    'id': 'u1',
    'username': 'tester',
    'role': 'Viewer',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


def _request():
    return SimpleNamespace(
        method='GET',
        data={},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _job_row(**overrides):
    payload = {
        'id': JOB,
        'tenant_id': 'tenant-default',
        'collector_id': 'telemetry-collector-local',
        'device_config_id': 'cfg-1',
        'subscription_id': None,
        'action': 'PUBLISH',
        'desired_version': 3,
        'idempotency_key': 'idem-should-not-leak',
        'state': 'FAILED',
        'attempt': 2,
        'lease_owner': 'worker-a',
        'lease_expires_at': '2026-12-04T10:05:00Z',
        'next_retry_at': '2026-12-04T10:06:00Z',
        'error_code': 'TELEMETRY_PUBLISH_FAILED',
        'created_at': '2026-12-04T10:00:00Z',
        'updated_at': '2026-12-04T10:01:00Z',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_job_detail_route_reverses(self):
        self.assertEqual(
            reverse('netops-telemetry-job-detail', kwargs={'job_id': JOB}),
            URL,
        )

    def test_job_detail_uses_view_permission(self):
        self.assertIn('netops.monitoring.view', TelemetryViewSet.required_permissions)
        self.assertNotIn('job_detail', TelemetryViewSet.rbac_permissions)


class PayloadProjectionTests(SimpleTestCase):
    def test_keeps_only_whitelist_fields(self):
        payload = telemetry_views._publish_job_payload(_job_row())
        self.assertEqual(payload, {
            'id': JOB,
            'collector_id': 'telemetry-collector-local',
            'device_config_id': 'cfg-1',
            'subscription_id': '',
            'action': 'PUBLISH',
            'desired_version': 3,
            'state': 'FAILED',
            'attempt': 2,
            'error_code': 'TELEMETRY_PUBLISH_FAILED',
            'created_at': '2026-12-04T10:00:00Z',
            'updated_at': '2026-12-04T10:01:00Z',
        })
        for key in ('tenant_id', 'idempotency_key', 'lease_owner',
                    'lease_expires_at', 'next_retry_at'):
            self.assertNotIn(key, payload)

    def test_normalizes_numeric_fields(self):
        payload = telemetry_views._publish_job_payload({
            'id': JOB,
            'desired_version': '7',
            'attempt': None,
        })
        self.assertEqual(payload['desired_version'], 7)
        self.assertEqual(payload['attempt'], 0)

    def test_non_dict_payload_falls_back_to_empty_projection(self):
        payload = telemetry_views._publish_job_payload(None)
        self.assertEqual(payload['id'], '')
        self.assertEqual(payload['state'], '')
        self.assertEqual(payload['desired_version'], 0)


class ViewTests(SimpleTestCase):
    def _call(self, service_result=None, service_error=None):
        view = TelemetryViewSet()
        view.request = _request()
        view.netops_user = lambda: USER
        service = SimpleNamespace()
        if service_error is not None:
            service.get_job = mock.Mock(side_effect=service_error)
        else:
            service.get_job = mock.Mock(return_value=service_result or _job_row())
        with mock.patch.object(TelemetryViewSet, '_service', return_value=service):
            response = view.job_detail(view.request, job_id=JOB)
        return response, service.get_job

    def test_view_returns_projected_payload(self):
        response, call = self._call(service_result=_job_row())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['id'], JOB)
        self.assertNotIn('idempotency_key', response.data)
        call.assert_called_once_with(JOB, USER)

    def test_view_maps_missing_job_to_404(self):
        error = TelemetryServiceError(
            'TELEMETRY_JOB_NOT_FOUND', 'Telemetry job not found', 404,
        )
        with self.assertRaisesMessage(NotFound, 'Telemetry job not found'):
            self._call(service_error=error)
