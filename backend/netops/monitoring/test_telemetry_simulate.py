"""Telemetry 订阅模拟推送的单元测试（不访问 nexora 数据库，不连接设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import telemetry_simulate_ops, telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet

ENGINE_RESULT = {
    'subscription_id': 'sub-1',
    'device_id': 'device-1',
    'hostname': 'edge-' + 'sw',
    'vendor': 'vendor-a',
    'protocol_profile': 'profile-a',
    'wire_format': 'huawei_dialout.gRPCDataservice / serviceArgs(packed_data_json)',
    'simulated_paths': ['/ifmgr/interface-statistics', '/devmgr/device'],
    'decoded_frames': [
        {
            'encoding': 'JSON',
            'sensor_path': '/ifmgr/interface-statistics',
            'wire_bytes': 128,
            'sample_count': 4,
        },
        {
            'request_id': 1001,
            'sensor_path': '/devmgr/device',
            'wire_bytes': 96,
            'sample_count': 2,
        },
    ],
    'active_series': 6,
    'sample_rate': 0.6,
    'metrics_written_to_vm': True,
    'vm_import_url': 'http://127.0.0.1:8428/api/v1/import/prometheus',
    'normalized_samples': ['if_octets{device="edge-sw"} 12 1700000000'],
    'runtime': {'data_state': 'FRESH', 'connection_state': 'CONNECTED'},
}

USER = {'id': 1, 'username': 'tester', 'role': 'Operator'}


class _ServiceError(Exception):
    def __init__(self, detail='Telemetry subscription not found', status_code=404):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class _View(TelemetryViewSet):
    def netops_user(self):
        return USER


def _request():
    return SimpleNamespace(
        method='POST',
        query_params={},
        data={},
        user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
    )


class SummarizeTests(SimpleTestCase):
    def test_summary_keeps_only_whitelist_fields(self):
        summary = telemetry_simulate_ops.summarize(ENGINE_RESULT)
        self.assertNotIn('normalized_samples', summary)
        self.assertNotIn('vm_import_url', summary)
        self.assertEqual(summary['hostname'], 'edge-sw')
        self.assertEqual(summary['wire_format'], ENGINE_RESULT['wire_format'])
        self.assertEqual(summary['simulated_paths'], ENGINE_RESULT['simulated_paths'])
        self.assertEqual(summary['active_series'], 6)
        self.assertEqual(summary['sample_rate'], 0.6)
        self.assertTrue(summary['metrics_written_to_vm'])
        self.assertTrue(summary['success'])
        self.assertEqual(summary['runtime']['data_state'], 'FRESH')
        self.assertEqual(summary['frame_count'], 2)
        self.assertEqual(summary['decoded_frames'][1]['request_id'], 1001)
        self.assertNotIn('producer', summary['decoded_frames'][0])

    def test_summary_tolerates_missing_fields(self):
        summary = telemetry_simulate_ops.summarize({})
        self.assertEqual(summary['simulated_paths'], [])
        self.assertEqual(summary['decoded_frames'], [])
        self.assertEqual(summary['active_series'], 0)
        self.assertEqual(summary['sample_rate'], 0.0)
        self.assertFalse(summary['metrics_written_to_vm'])
        self.assertEqual(summary['runtime'], {})

    def test_summary_caps_frames_and_paths(self):
        result = {
            'simulated_paths': [f'/path/{index}' for index in range(100)],
            'decoded_frames': [
                {'sensor_path': f'/path/{index}', 'wire_bytes': 1, 'sample_count': 1}
                for index in range(100)
            ],
        }
        summary = telemetry_simulate_ops.summarize(result)
        self.assertEqual(len(summary['simulated_paths']), 64)
        self.assertEqual(len(summary['decoded_frames']), 32)
        self.assertEqual(summary['frame_count'], 32)

    def test_metrics_url_is_never_returned(self):
        summary = telemetry_simulate_ops.summarize(ENGINE_RESULT)
        serialized = repr(summary)
        self.assertNotIn('8428', serialized)
        self.assertNotIn('127.0.0.1', serialized)


class SimulateOpsTests(SimpleTestCase):
    def test_subscription_id_is_required(self):
        with self.assertRaisesMessage(ValueError, '订阅 ID 不能为空'):
            telemetry_simulate_ops.simulate('   ', USER)

    def test_calls_engine_and_returns_summary(self):
        with mock.patch(
            'netops.engine.services.telemetry_config_service.simulate_subscription_push',
            return_value=ENGINE_RESULT,
        ) as engine:
            result = telemetry_simulate_ops.simulate(' sub-1 ', USER)
        engine.assert_called_once_with('sub-1', USER)
        self.assertEqual(result['subscription_id'], 'sub-1')
        self.assertNotIn('normalized_samples', result)

    def test_engine_error_is_propagated(self):
        with mock.patch(
            'netops.engine.services.telemetry_config_service.simulate_subscription_push',
            side_effect=_ServiceError(),
        ):
            with self.assertRaisesMessage(_ServiceError, 'Telemetry subscription not found'):
                telemetry_simulate_ops.simulate('sub-x', USER)


class RouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-telemetry-simulate', args=['sub-1']),
            '/api/netops/telemetry/sub-1/simulate/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            TelemetryViewSet.rbac_permissions['simulate'],
            'netops.monitoring.manage',
        )

    def test_view_returns_summary_and_mirrors_event(self):
        view = _View()
        view.request = _request()
        with mock.patch.object(
            telemetry_views.telemetry_simulate_ops,
            'simulate',
            return_value=telemetry_simulate_ops.summarize(ENGINE_RESULT),
        ) as simulate, mock.patch.object(telemetry_views, 'mirror_event') as event:
            response = view.simulate(view.request, pk='sub-1')
        simulate.assert_called_once_with('sub-1', USER)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['active_series'], 6)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.telemetry.sub.simulate',
        )
        self.assertEqual(event.call_args.kwargs['resource_id'], 'sub-1')

    def test_view_maps_not_found_and_records_failure(self):
        view = _View()
        view.request = _request()
        with mock.patch.object(
            telemetry_views.telemetry_simulate_ops,
            'simulate',
            side_effect=_ServiceError(),
        ), mock.patch.object(telemetry_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(NotFound, 'Telemetry subscription not found'):
                view.simulate(view.request, pk='sub-x')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.telemetry.sub.simulate',
        )
        self.assertEqual(failure.call_args.kwargs['resource_id'], 'sub-x')

    def test_view_maps_validation_error(self):
        view = _View()
        view.request = _request()
        with mock.patch.object(
            telemetry_views.telemetry_simulate_ops,
            'simulate',
            side_effect=ValueError('订阅 ID 不能为空。'),
        ), mock.patch.object(telemetry_views, 'mirror_failure'):
            with self.assertRaisesMessage(ValidationError, '订阅 ID 不能为空。'):
                view.simulate(view.request, pk='')
