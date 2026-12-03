"""CMDB 接口批量采集同步的单元测试（不访问数据库、不连接设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.network import interface_sync_ops
from netops.network import views as network_views
from netops.network.views import (
    CmdbInterfaceSyncStatusView,
    CmdbInterfaceSyncView,
)


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, active_id='', devices=None):
        self.active_id = active_id
        self.devices = devices or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID FROM JOBS'):
            return _Result([{'id': self.active_id}] if self.active_id else [])
        if text.startswith('SELECT D.ID'):
            return _Result(self.devices)
        return _Result()

    def commit(self):
        pass


class _JobService:
    def __init__(self, job=None, detail=None, missing=False):
        self.job = job or {}
        self.detail = detail or {}
        self.missing = missing
        self.created = None

    def get_job(self, job_id, **kwargs):
        if self.missing:
            raise ValueError('Job not found')
        return self.detail

    def create_job(self, **kwargs):
        self.created = kwargs
        return self.job


def _job(**overrides):
    payload = {
        'id': 'job-1',
        'job_type': 'interface_collection',
        'task_name': 'CMDB接口状态采集',
        'status': 'queued',
        'created_by': 'tester',
        'created_at': '2026-12-03T00:00:00Z',
        'started_at': None,
        'finished_at': None,
        'updated_at': '2026-12-03T00:00:00Z',
        'progress': 0,
        'total_targets': 1,
        'success_count': 0,
        'failed_count': 0,
        'error_summary': '',
        'concurrency_limit': 3,
        'retry_limit': 0,
        'timeout_seconds': 180,
        'scope_json': '{"collector": "cmdb_cli_snapshot_v1"}',
        'target_status_counts': {'queued': 1},
        'targets_truncated': False,
        'targets': [{
            'target_id': 'device-1',
            'target_type': 'device',
            'site_id': 'site-1',
            'vendor': 'vendor-a',
            'status': 'queued',
            'started_at': None,
            'finished_at': None,
            'error_message': '',
            'target_hostname': 'edge-sw',
            'target_ip': '192.0.2.10',
            'result_json': '{}',
        }],
        'steps': [{'step_name': 'collect_interface_status', 'step_order': 0, 'status': 'queued', 'result_json': '{}'}],
        'events': [{'message': 'Job created with 1 targets'}],
    }
    payload.update(overrides)
    return payload


def _collection_service(eligible=None):
    eligible = eligible or (lambda device: True)
    return SimpleNamespace(
        is_online_network_device_for_interface_collection=eligible,
    )


def _request(data=None, method='POST'):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-interface-sync'),
            '/api/netops/cmdb/interfaces/sync/',
        )
        self.assertEqual(
            reverse('netops-cmdb-interface-sync-status', args=['job-1']),
            '/api/netops/cmdb/interfaces/sync/job-1/',
        )

    def test_permissions_split_manage_and_view(self):
        self.assertEqual(
            CmdbInterfaceSyncView.required_permissions,
            ('netops.cmdb.manage',),
        )
        self.assertEqual(
            CmdbInterfaceSyncStatusView.required_permissions,
            ('netops.cmdb.view',),
        )


class StartSyncTests(SimpleTestCase):
    def test_reuses_active_job(self):
        service = _JobService(detail=_job())
        conn = _Conn(active_id='job-1')
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ), mock.patch.object(
            interface_sync_ops, '_load_targets', side_effect=AssertionError,
        ):
            payload = interface_sync_ops.start_sync(conn, {'username': 'tester'})
        self.assertTrue(payload['reused'])
        self.assertFalse(payload['started'])
        self.assertEqual(payload['job_id'], 'job-1')
        self.assertIsNone(service.created)
        self.assertIn('正在执行', payload['message'])

    def test_without_online_devices_raises_conflict(self):
        service = _JobService()
        conn = _Conn(devices=[{'id': 'device-srv', 'status': 'online'}])
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ), mock.patch.object(
            interface_sync_ops, '_collection_service',
            return_value=_collection_service(lambda device: False),
        ):
            with self.assertRaisesMessage(NetopsConflict, '没有在线网络设备'):
                interface_sync_ops.start_sync(conn, {'username': 'tester'})
        self.assertIsNone(service.created)

    def test_creates_job_for_eligible_devices(self):
        service = _JobService(job=_job())
        devices = [
            {'id': 'device-1', 'site_id': 'site-1', 'vendor': 'vendor-a', 'status': 'online'},
            {'id': 'device-srv', 'site_id': 'site-1', 'vendor': 'vendor-b', 'status': 'online'},
        ]
        conn = _Conn(devices=devices)
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ), mock.patch.object(
            interface_sync_ops, '_collection_service',
            return_value=_collection_service(
                lambda device: device['id'] == 'device-1',
            ),
        ), mock.patch.object(
            interface_sync_ops, '_concurrency_limit', return_value=7,
        ):
            payload = interface_sync_ops.start_sync(conn, {'username': 'tester'})
        created = service.created
        self.assertEqual(created['job_type'], 'interface_collection')
        self.assertEqual(created['task_name'], 'CMDB接口状态采集')
        self.assertEqual(created['created_by'], 'tester')
        self.assertEqual(created['concurrency_limit'], 7)
        self.assertEqual(created['timeout_seconds'], 180)
        self.assertEqual(created['retry_limit'], 0)
        self.assertEqual(created['steps'], ['collect_interface_status'])
        self.assertEqual(len(created['targets']), 1)
        self.assertEqual(created['targets'][0]['target_id'], 'device-1')
        self.assertTrue(created['scope']['cmdb_cli_only'])
        self.assertEqual(payload['target_count'], 1)
        self.assertTrue(payload['started'])
        self.assertEqual(payload['job_id'], 'job-1')


class SyncStatusTests(SimpleTestCase):
    def test_missing_job_raises_lookup(self):
        service = _JobService(missing=True)
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ):
            with self.assertRaisesMessage(LookupError, '接口采集任务不存在'):
                interface_sync_ops.sync_status(_Conn(), 'job-x')

    def test_wrong_job_type_raises_lookup(self):
        service = _JobService(detail=_job(job_type='discovery'))
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ):
            with self.assertRaisesMessage(LookupError, '接口采集任务不存在'):
                interface_sync_ops.sync_status(_Conn(), 'job-1')

    def test_projects_whitelist_fields(self):
        service = _JobService(detail=_job())
        with mock.patch.object(
            interface_sync_ops, '_service', return_value=service,
        ):
            payload = interface_sync_ops.sync_status(_Conn(), 'job-1')
        self.assertEqual(payload['id'], 'job-1')
        self.assertEqual(payload['concurrency_limit'], 3)
        self.assertEqual(payload['target_status_counts'], {'queued': 1})
        self.assertNotIn('scope_json', payload)
        target = payload['targets'][0]
        self.assertEqual(target['target_hostname'], 'edge-sw')
        self.assertNotIn('site_id', target)
        self.assertNotIn('vendor', target)
        self.assertNotIn('result_json', target)
        self.assertEqual(
            payload['steps'][0]['step_name'], 'collect_interface_status',
        )
        self.assertNotIn('events', payload)


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


class ViewTests(SimpleTestCase):
    def test_trigger_returns_202_and_mirrors_event(self):
        request = _request()
        view = CmdbInterfaceSyncView()
        view.request = request
        payload = {
            'started': True, 'reused': False, 'job_id': 'job-1',
            'collector': 'cmdb_cli_snapshot_v1', 'target_count': 2,
        }
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            network_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            interface_sync_ops, 'start_sync', return_value=payload,
        ), mock.patch.object(network_views, 'mirror_event') as event:
            response = view.post(request)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data['job_id'], 'job-1')
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.cmdb.interface_sync',
        )

    def test_trigger_failure_mirrors_and_translates(self):
        request = _request()
        view = CmdbInterfaceSyncView()
        view.request = request
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            network_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            interface_sync_ops, 'start_sync', side_effect=ValueError('参数非法'),
        ), mock.patch.object(network_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '参数非法'):
                view.post(request)
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.cmdb.interface_sync',
        )

    def test_status_returns_job(self):
        request = _request(method='GET')
        view = CmdbInterfaceSyncStatusView()
        view.request = request
        with mock.patch.object(
            network_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            interface_sync_ops, 'sync_status',
            return_value={'id': 'job-1', 'status': 'running'},
        ):
            response = view.get(request, 'job-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'running')
