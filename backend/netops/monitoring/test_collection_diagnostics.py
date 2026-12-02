"""设备采集诊断：参数校验、结果裁剪、路由与视图单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import collection_diagnostics_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import CollectionDiagnosticsView


def _engine_result():
    return {
        'device_id': 'd1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'status': 'failed',
        'checks': {
            'dns': {
                'status': 'success',
                'code': 'dns_resolved',
                'addresses': ['192.0.2.10'],
                'duration_ms': 1.2,
            },
            'ssh_tcp': {
                'status': 'failed',
                'code': 'tcp_unreachable',
                'transport_status': 'timeout',
                'port': 22,
                'duration_ms': 2001.0,
                'credential_configured': True,
                'error': 'x' * 300,
            },
            'snmp_udp': {
                'status': 'skipped',
                'code': 'snmp_collection_disabled',
                'port': 161,
            },
            'internal_extra': {'status': 'success', 'code': 'hidden'},
        },
    }


class _FakeService:
    def __init__(self, result=None, error=None):
        self.result = result if result is not None else _engine_result()
        self.error = error
        self.calls = []

    async def diagnose_device_collection(self, device_id, timeout_seconds=2.0):
        self.calls.append((device_id, timeout_seconds))
        if self.error:
            raise self.error
        return self.result


def _request(data=None):
    return SimpleNamespace(data=data or {}, query_params={}, user=SimpleNamespace())


class TimeoutTests(SimpleTestCase):
    def test_defaults_and_valid_values(self):
        self.assertEqual(collection_diagnostics_ops._timeout(None), 2.0)
        self.assertEqual(collection_diagnostics_ops._timeout(''), 2.0)
        self.assertEqual(collection_diagnostics_ops._timeout('5'), 5.0)
        self.assertEqual(collection_diagnostics_ops._timeout(0.5), 0.5)

    def test_rejects_invalid_values(self):
        with self.assertRaisesMessage(ValueError, '必须是数字'):
            collection_diagnostics_ops._timeout('slow')
        with self.assertRaisesMessage(ValueError, '必须在 0.5 到 10.0 之间'):
            collection_diagnostics_ops._timeout(0.1)
        with self.assertRaisesMessage(ValueError, '必须在 0.5 到 10.0 之间'):
            collection_diagnostics_ops._timeout(11)


class DiagnoseTests(SimpleTestCase):
    def _diagnose(self, fake, data):
        with mock.patch.object(
            collection_diagnostics_ops, '_service', return_value=fake,
        ):
            return collection_diagnostics_ops.diagnose(data)

    def test_requires_device_id(self):
        with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
            self._diagnose(_FakeService(), {})

    def test_passes_device_and_timeout(self):
        fake = _FakeService()
        self._diagnose(fake, {'device_id': 'd1', 'timeout_seconds': '3'})
        self.assertEqual(fake.calls, [('d1', 3.0)])

    def test_missing_device_raises_lookup(self):
        fake = _FakeService()
        fake.result = None
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            self._diagnose(fake, {'device_id': 'd1'})

    def test_payload_filters_and_truncates(self):
        payload = self._diagnose(_FakeService(), {'device_id': 'd1'})
        self.assertEqual(payload['status'], 'failed')
        self.assertEqual(payload['failed_checks'], ['ssh_tcp'])
        self.assertEqual(set(payload['checks']), {'dns', 'ssh_tcp', 'snmp_udp'})
        self.assertEqual(payload['checks']['dns']['addresses'], ['192.0.2.10'])
        self.assertEqual(
            len(payload['checks']['ssh_tcp']['error']),
            collection_diagnostics_ops.MAX_ERROR,
        )
        self.assertTrue(payload['checks']['ssh_tcp']['credential_configured'])
        self.assertEqual(payload['checks']['snmp_udp']['port'], 161)

    def test_success_status_without_failures(self):
        fake = _FakeService({
            'device_id': 'd1',
            'hostname': 'sw',
            'ip_address': '192.0.2.10',
            'checks': {
                'dns': {'status': 'success', 'code': 'dns_resolved'},
                'ssh_tcp': {'status': 'success', 'code': 'tcp_connected'},
                'snmp_udp': {'status': 'success', 'code': 'snmp_response'},
            },
        })
        payload = self._diagnose(fake, {'device_id': 'd1'})
        self.assertEqual(payload['status'], 'success')
        self.assertEqual(payload['failed_checks'], [])

    def test_propagates_engine_errors(self):
        fake = _FakeService(error=RuntimeError('boom'))
        with self.assertRaisesMessage(RuntimeError, 'boom'):
            self._diagnose(fake, {'device_id': 'd1'})


class CollectionDiagnosticsRouteTests(SimpleTestCase):
    def test_route_is_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-collection-diagnostics'),
            '/api/netops/monitoring/collection-diagnostics/',
        )
        match = resolve('/api/netops/monitoring/collection-diagnostics/')
        self.assertIs(match.func.cls, CollectionDiagnosticsView)

    def test_permission(self):
        self.assertEqual(
            CollectionDiagnosticsView.required_permissions,
            ('netops.monitoring.manage',),
        )
        self.assertEqual(CollectionDiagnosticsView.netops_module, 'monitoring')


class CollectionDiagnosticsViewTests(SimpleTestCase):
    def test_post_returns_payload_and_mirrors_event(self):
        payload = {
            'device_id': 'd1',
            'hostname': 'sw',
            'ip_address': '192.0.2.10',
            'status': 'failed',
            'checks': {
                'dns': {'status': 'success'},
                'ssh_tcp': {'status': 'failed'},
                'snmp_udp': {'status': 'skipped'},
            },
            'failed_checks': ['ssh_tcp'],
        }
        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, 'diagnose',
            return_value=payload,
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = CollectionDiagnosticsView().post(
                _request({'device_id': 'd1', 'timeout_seconds': 2}),
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.monitoring.collection_diagnostics',
        )
        self.assertEqual(mirror.call_args.kwargs['result'], 'failure')
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')
        self.assertEqual(mirror.call_args.kwargs['metadata']['failed_checks'], ['ssh_tcp'])

    def test_post_translates_validation_error(self):
        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, 'diagnose',
            side_effect=ValueError('device_id 不能为空。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'device_id'):
                CollectionDiagnosticsView().post(_request({}))

    def test_post_translates_missing_device(self):
        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, 'diagnose',
            side_effect=LookupError('设备不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                CollectionDiagnosticsView().post(_request({'device_id': 'd1'}))