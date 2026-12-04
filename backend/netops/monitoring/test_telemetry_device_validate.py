"""Telemetry 设备配置预校验的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.engine.services.telemetry_config_service import TelemetryServiceError
from netops.monitoring import telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet

DEVICE = 'device-1'
URL = f'/api/netops/telemetry/devices/{DEVICE}/validate/'
USER = {
    'id': 'u1',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_payload(**overrides):
    payload = {
        'valid': True,
        'device_id': DEVICE,
        'tenant_id': 'tenant-default',
        'profile_id': 'profile-1',
        'support_status': 'supported',
        'estimated_series': 12,
        'estimated_samples_per_second': 24.0,
        'allowed_source_count': 1,
        'ready_to_collect': False,
        'state': 'AWAITING_DEVICE',
        'profile_match_state': 'MATCHED',
        'profile_match_fields': ['model', 'version'],
        'version_confirmation_required': True,
        'profile_match_message': '设备型号和软件版本符合协议档案范围。',
        'device_source_address': '',
        'target_address': 'telemetry.example.com',
        'grpc_port': 10051,
        'endpoint_configured': True,
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_device_validate_route_reverses(self):
        self.assertEqual(
            reverse(
                'netops-telemetry-device-validate',
                kwargs={'device_id': DEVICE},
            ),
            URL,
        )

    def test_device_validate_requires_manage_permission(self):
        self.assertEqual(
            TelemetryViewSet.rbac_permissions['device_validate'],
            'netops.monitoring.manage',
        )


class PayloadProjectionTests(SimpleTestCase):
    def test_keeps_whitelist_and_drops_internal_keys(self):
        result = telemetry_views._device_validation_payload(
            _engine_payload(secret='drop-me', credential_id='drop-me-too'),
        )
        self.assertEqual(result, {
            'valid': True,
            'device_id': DEVICE,
            'profile_id': 'profile-1',
            'support_status': 'supported',
            'estimated_series': 12,
            'estimated_samples_per_second': 24,
            'allowed_source_count': 1,
            'ready_to_collect': False,
            'state': 'AWAITING_DEVICE',
            'profile_match_state': 'MATCHED',
            'profile_match_fields': ['model', 'version'],
            'version_confirmation_required': True,
            'profile_match_message': '设备型号和软件版本符合协议档案范围。',
            'device_source_address': '',
            'target_address': 'telemetry.example.com',
            'grpc_port': 10051,
            'endpoint_configured': True,
        })
        self.assertNotIn('tenant_id', result)
        self.assertNotIn('secret', result)
        self.assertNotIn('credential_id', result)

    def test_normalizes_invalid_values(self):
        result = telemetry_views._device_validation_payload({
            'estimated_series': 'abc',
            'estimated_samples_per_second': '2.5',
            'allowed_source_count': None,
            'profile_match_fields': 'model',
            'grpc_port': 'nope',
        })
        self.assertEqual(result['estimated_series'], 0)
        self.assertEqual(result['estimated_samples_per_second'], 2.5)
        self.assertEqual(result['allowed_source_count'], 0)
        self.assertEqual(result['profile_match_fields'], [])
        self.assertIsNone(result['grpc_port'])

    def test_non_dict_payload_falls_back(self):
        result = telemetry_views._device_validation_payload(None)
        self.assertFalse(result['valid'])
        self.assertEqual(result['device_id'], '')
        self.assertFalse(result['endpoint_configured'])


class ViewTests(SimpleTestCase):
    def _call(self, service_result=None, service_error=None):
        view = TelemetryViewSet()
        view.request = _request({'profile_id': 'profile-1', 'collector_id': 'c1'})
        view.netops_user = lambda: USER
        service = SimpleNamespace()
        if service_error is not None:
            service.validate_device_config = mock.Mock(side_effect=service_error)
        else:
            service.validate_device_config = mock.Mock(
                return_value=service_result or _engine_payload(),
            )
        sentinel = object()
        with mock.patch.object(TelemetryViewSet, '_service', return_value=service), \
                mock.patch.object(telemetry_views, '_require_manage'), \
                mock.patch.object(
                    telemetry_views, '_payload', return_value=sentinel,
                ) as payload_call:
            response = view.device_validate(view.request, device_id=DEVICE)
        return response, service.validate_device_config, sentinel, payload_call

    def test_view_forwards_payload_and_returns_projection(self):
        response, call, sentinel, payload_call = self._call(
            service_result=_engine_payload(extra='drop-me'),
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['valid'])
        self.assertNotIn('extra', response.data)
        payload_call.assert_called_once_with(
            'TelemetryDeviceConfigUpsert', {'profile_id': 'profile-1', 'collector_id': 'c1'},
        )
        call.assert_called_once_with(DEVICE, sentinel, USER)

    def test_view_maps_missing_device_to_404(self):
        error = TelemetryServiceError('TELEMETRY_DEVICE_NOT_FOUND', 'Device not found', 404)
        with self.assertRaisesMessage(NotFound, 'Device not found'):
            self._call(service_error=error)

    def test_view_maps_unavailable_collector_to_409(self):
        error = TelemetryServiceError(
            'TELEMETRY_COLLECTOR_UNAVAILABLE', 'Telemetry collector is disabled', 409,
        )
        with self.assertRaises(NetopsConflict):
            self._call(service_error=error)

    def test_view_requires_manage(self):
        view = TelemetryViewSet()
        view.request = _request({})
        view.netops_user = lambda: USER
        with mock.patch.object(
            telemetry_views, '_require_manage',
            side_effect=PermissionDenied('没有管理网络监控配置的权限。'),
        ):
            with self.assertRaises(PermissionDenied):
                view.device_validate(view.request, device_id=DEVICE)

    def test_payload_rejects_incomplete_body(self):
        with self.assertRaises(ValidationError):
            telemetry_views._payload('TelemetryDeviceConfigUpsert', {})
