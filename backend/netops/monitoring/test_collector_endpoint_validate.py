"""Telemetry 采集器目标端点校验的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services.telemetry_config_service import TelemetryServiceError
from netops.monitoring import telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet

COLLECTOR = 'telemetry-collector-local'
URL = f'/api/netops/telemetry/collectors/{COLLECTOR}/endpoint/validate/'
USER = {
    'id': 'u1',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


def _request():
    return SimpleNamespace(
        method='POST',
        data={},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _configured_payload(**overrides):
    payload = {
        'collector_id': COLLECTOR,
        'valid': True,
        'target_address': 'telemetry.example.com',
        'grpc_port': 10051,
        'endpoint_configured': True,
        'error_code': '',
        'message': '',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_endpoint_validate_route_reverses(self):
        self.assertEqual(
            reverse(
                'netops-telemetry-collector-endpoint-validate',
                kwargs={'collector_id': COLLECTOR},
            ),
            URL,
        )

    def test_endpoint_validate_requires_manage_permission(self):
        self.assertEqual(
            TelemetryViewSet.rbac_permissions['collector_endpoint_validate'],
            'netops.monitoring.manage',
        )


class PayloadProjectionTests(SimpleTestCase):
    def test_keeps_configured_whitelist_fields(self):
        payload = telemetry_views._collector_endpoint_payload(_configured_payload())
        self.assertEqual(payload, _configured_payload())

    def test_unconfigured_payload_marks_error_code(self):
        payload = telemetry_views._collector_endpoint_payload({
            'collector_id': COLLECTOR,
            'valid': False,
            'target_address': '',
            'grpc_port': None,
            'endpoint_configured': False,
            'error_code': 'TELEMETRY_COLLECTOR_ENDPOINT_UNCONFIGURED',
            'message': 'endpoint not configured',
        })
        self.assertFalse(payload['valid'])
        self.assertFalse(payload['endpoint_configured'])
        self.assertIsNone(payload['grpc_port'])
        self.assertEqual(
            payload['error_code'], 'TELEMETRY_COLLECTOR_ENDPOINT_UNCONFIGURED',
        )

    def test_drops_unknown_fields(self):
        payload = telemetry_views._collector_endpoint_payload(
            _configured_payload(secret='should-not-leak', env_path='/tmp/x.env'),
        )
        self.assertNotIn('secret', payload)
        self.assertNotIn('env_path', payload)
        self.assertEqual(set(payload), {
            'collector_id', 'valid', 'target_address', 'grpc_port',
            'endpoint_configured', 'error_code', 'message',
        })

    def test_normalizes_port_and_missing_values(self):
        payload = telemetry_views._collector_endpoint_payload({
            'grpc_port': 'not-a-port',
        })
        self.assertIsNone(payload['grpc_port'])
        self.assertEqual(payload['collector_id'], '')
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['target_address'], '')

    def test_non_dict_payload_falls_back_to_empty_projection(self):
        payload = telemetry_views._collector_endpoint_payload(None)
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['message'], '')


class ViewTests(SimpleTestCase):
    def _call(self, service_result=None, service_error=None):
        view = TelemetryViewSet()
        view.request = _request()
        view.netops_user = lambda: USER
        service = SimpleNamespace()
        if service_error is not None:
            service.validate_collector_endpoint = mock.Mock(side_effect=service_error)
        else:
            service.validate_collector_endpoint = mock.Mock(
                return_value=service_result or _configured_payload(),
            )
        with mock.patch.object(TelemetryViewSet, '_service', return_value=service), \
                mock.patch.object(telemetry_views, '_require_manage'):
            response = view.collector_endpoint_validate(view.request, collector_id=COLLECTOR)
        return response, service.validate_collector_endpoint

    def test_view_returns_projected_payload(self):
        response, call = self._call(
            service_result=_configured_payload(extra='drop-me'),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, _configured_payload())
        call.assert_called_once_with(COLLECTOR, USER)

    def test_view_maps_missing_collector_to_404(self):
        error = TelemetryServiceError(
            'TELEMETRY_COLLECTOR_NOT_FOUND', 'Telemetry collector not found', 404,
        )
        with self.assertRaisesMessage(NotFound, 'Telemetry collector not found'):
            self._call(service_error=error)

    def test_view_maps_disabled_collector_to_409(self):
        from netops.core.views import NetopsConflict

        error = TelemetryServiceError(
            'TELEMETRY_COLLECTOR_UNAVAILABLE', 'Telemetry collector is disabled', 409,
        )
        with self.assertRaises(NetopsConflict):
            self._call(service_error=error)

    def test_view_requires_manage(self):
        view = TelemetryViewSet()
        view.request = _request()
        view.netops_user = lambda: USER
        with mock.patch.object(
            telemetry_views, '_require_manage',
            side_effect=PermissionDenied('没有管理网络监控配置的权限。'),
        ):
            with self.assertRaises(PermissionDenied):
                view.collector_endpoint_validate(view.request, collector_id=COLLECTOR)
