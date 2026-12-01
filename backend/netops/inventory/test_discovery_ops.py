"""设备主动发现：单台同步执行与批量入队单元测试（不连接真实设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import discovery_ops, views as inventory_views
from netops.inventory.views import DeviceViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class _FakeDiscovery:
    def __init__(self, result=None):
        self.result = result if result is not None else {
            'success': True,
            'device_id': 'd1',
            'platform': 'cisco_ios',
            'discovery_run_id': 'run-1',
            'reconciliation_run_id': 'rec-1',
            'observations': 12,
            'findings': 3,
            'authoritative_write': False,
        }
        self.calls = []

    def discover_device(self, device_id, *, requested_by='system', requested_by_user=None):
        self.calls.append((device_id, requested_by, requested_by_user))
        return self.result


class _FakeJobs:
    def __init__(self):
        self.calls = []

    def create_job(self, **kwargs):
        self.calls.append(kwargs)
        return {'id': 'job-1', 'status': 'queued'}


class _FakeManager:
    def __init__(self, device):
        self.device = device

    def filter(self, **kwargs):
        return self

    def first(self):
        return self.device


class DiscoveryPayloadTests(SimpleTestCase):
    def test_success_payload_is_sanitized_and_expanded(self):
        fake = _FakeDiscovery()
        with mock.patch.object(discovery_ops, '_discovery_service', return_value=fake):
            payload = discovery_ops.discover_device('d1', 'tester', USER)
        self.assertEqual(payload, {
            'success': True,
            'device_id': 'd1',
            'discovery_run_id': 'run-1',
            'reconciliation_run_id': 'rec-1',
            'observations': 12,
            'findings': 3,
            'authoritative_write': False,
            'platform': 'cisco_ios',
        })
        self.assertEqual(fake.calls, [('d1', 'tester', USER)])

    def test_failure_hides_underlying_error(self):
        fake = _FakeDiscovery({
            'success': False,
            'discovery_run_id': 'run-2',
            'error': 'ssh to 192.0.2.1 timed out with credential secret',
        })
        with mock.patch.object(discovery_ops, '_discovery_service', return_value=fake):
            payload = discovery_ops.discover_device('d1', 'tester', USER)
        self.assertFalse(payload['success'])
        self.assertEqual(payload['discovery_run_id'], 'run-2')
        self.assertEqual(
            payload['error'],
            '设备发现失败，请检查平台档案、已发布命令与设备凭据。',
        )
        self.assertNotIn('192.0.2.1', payload['error'])
        self.assertNotIn('secret', payload['error'])

    def test_requires_device_id(self):
        with self.assertRaisesMessage(ValueError, '设备 ID 不能为空'):
            discovery_ops.discover_device('  ', 'tester', USER)


class BatchDiscoveryTests(SimpleTestCase):
    def test_creates_discovery_job_with_deduplicated_targets(self):
        fake = _FakeJobs()
        with mock.patch.object(discovery_ops, '_job_service', return_value=fake):
            payload = discovery_ops.start_discovery(['d1', 'd1', ' d2 ', ''], 'tester')
        self.assertEqual(payload, {
            'job_id': 'job-1',
            'status': 'queued',
            'device_ids': ['d1', 'd2'],
            'device_count': 2,
        })
        kwargs = fake.calls[0]
        self.assertEqual(kwargs['job_type'], 'discovery')
        self.assertEqual(kwargs['created_by'], 'tester')
        self.assertEqual(kwargs['steps'], ['connect', 'collect', 'normalize', 'reconcile'])
        self.assertEqual(kwargs['concurrency_limit'], 2)
        self.assertEqual(kwargs['retry_limit'], 1)
        self.assertEqual(kwargs['timeout_seconds'], 600)
        self.assertEqual(kwargs['scope'], {'device_ids': ['d1', 'd2']})
        self.assertEqual(
            kwargs['targets'],
            [
                {'target_type': 'device', 'target_id': 'd1'},
                {'target_type': 'device', 'target_id': 'd2'},
            ],
        )

    def test_concurrency_is_capped_at_ten(self):
        fake = _FakeJobs()
        with mock.patch.object(discovery_ops, '_job_service', return_value=fake):
            discovery_ops.start_discovery([f'd{index}' for index in range(20)], 'tester')
        self.assertEqual(fake.calls[0]['concurrency_limit'], 10)

    def test_validation_happens_before_job_creation(self):
        fake = _FakeJobs()
        with mock.patch.object(discovery_ops, '_job_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, 'device_ids 必须是数组'):
                discovery_ops.start_discovery('d1', 'tester')
            with self.assertRaisesMessage(ValueError, '请至少选择一台设备'):
                discovery_ops.start_discovery([], 'tester')
            with self.assertRaisesMessage(ValueError, '单次最多发现 50 台设备'):
                discovery_ops.start_discovery([f'd{index}' for index in range(51)], 'tester')
        self.assertFalse(fake.calls)


class DiscoveryRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-device-discover', args=['d1']),
            '/api/netops/devices/d1/discover/',
        )
        self.assertEqual(
            reverse('netops-device-discover-batch'),
            '/api/netops/devices/discover-batch/',
        )
        match = resolve('/api/netops/devices/d1/discover/')
        self.assertIs(match.func.cls, DeviceViewSet)
        self.assertEqual(match.func.actions, {'post': 'discover'})
        match = resolve('/api/netops/devices/discover-batch/')
        self.assertIs(match.func.cls, DeviceViewSet)
        self.assertEqual(match.func.actions, {'post': 'discover_batch'})

    def test_permissions(self):
        self.assertEqual(DeviceViewSet.rbac_permissions['discover'], 'netops.device.manage')
        self.assertEqual(
            DeviceViewSet.rbac_permissions['discover_batch'], 'netops.device.manage',
        )


class DiscoveryViewTests(SimpleTestCase):
    def _request(self, data=None):
        return SimpleNamespace(
            data=data or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_discover_mirrors_result(self):
        device = SimpleNamespace(id='d1', hostname='core-1')
        payload = {
            'success': True,
            'device_id': 'd1',
            'discovery_run_id': 'run-1',
            'reconciliation_run_id': 'rec-1',
            'observations': 12,
            'findings': 3,
            'authoritative_write': False,
        }
        with mock.patch.object(
            inventory_views.Device, 'objects', new=_FakeManager(device),
        ), mock.patch.object(
            inventory_views.discovery_ops, 'discover_device', return_value=payload,
        ) as discover, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            request = self._request()
            view = DeviceViewSet()
            view.request = request
            response = view.discover(request, pk='d1')
        self.assertEqual(response.data, payload)
        discover.assert_called_once_with('d1', 'tester', USER)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.discover')
        self.assertEqual(mirror.call_args.kwargs['result'], 'success')
        self.assertEqual(mirror.call_args.kwargs['metadata']['findings'], 3)

    def test_discover_returns_404_for_missing_device(self):
        with mock.patch.object(
            inventory_views.Device, 'objects', new=_FakeManager(None),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().discover(self._request(), pk='missing')

    def test_discover_batch_mirrors_job(self):
        payload = {
            'job_id': 'job-1',
            'status': 'queued',
            'device_ids': ['d1', 'd2'],
            'device_count': 2,
        }
        with mock.patch.object(
            inventory_views.discovery_ops, 'start_discovery', return_value=payload,
        ) as start, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = DeviceViewSet().discover_batch(
                self._request({'device_ids': ['d1', 'd2']}),
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data, payload)
        start.assert_called_once_with(['d1', 'd2'], 'tester')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.discover_batch')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'job-1')

    def test_view_translates_validation_errors(self):
        with mock.patch.object(
            inventory_views.discovery_ops, 'start_discovery',
            side_effect=ValueError('请至少选择一台设备。'),
        ):
            with self.assertRaisesMessage(ValidationError, '请至少选择一台设备'):
                DeviceViewSet().discover_batch(self._request({'device_ids': []}))