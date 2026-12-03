"""IP 定位 V2 持久任务与运行健康接口的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ip_locator_run_ops
from netops.network import views as network_views
from netops.network.views import IpLocatorViewSet


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _connection():
    conn = mock.MagicMock()
    manager = mock.MagicMock()
    manager.__enter__.return_value = conn
    manager.__exit__.return_value = False
    return mock.patch.object(network_views, 'engine_connection', return_value=manager)


def _trace_result(**overrides):
    payload = {
        'run_id': 'trace-1',
        'target_ip': '10.0.0.9',
        'vrf': 'default',
        'status': 'completed',
        'conclusion': 'managed_access_confirmed',
        'found': True,
        'source': 'cli',
        'trace_status': 'terminal',
        'created_at': '2026-12-03T10:00:00+00:00',
        'started_at': '2026-12-03T10:00:00+00:00',
        'completed_at': '2026-12-03T10:00:05+00:00',
        'scope': {
            'tenant_id': 'tenant-default',
            'site_id': 'site-1',
            'vrf': 'default',
            'start_device_id': '',
            'network_domain_id': '',
            'authorization_scope_hash': 'deadbeef',
        },
        'l3_paths': [
            {
                'device_id': 'dev-1',
                'device': 'core-1',
                'vrf': 'default',
                'prefix': '10.0.0.0/24',
                'protocol': 'direct',
                'next_hop': '',
                'interface': 'Vlan20',
                'source': 'cli',
                'collected_at': '2026-12-03T10:00:01+00:00',
                'age_seconds': 3,
            },
        ],
        'gateway_candidates': [],
        'arp_evidence': [
            {
                'device_id': 'dev-1',
                'device': 'core-1',
                'interface': 'Vlan20',
                'vlan': '20',
                'mac': 'aa:bb:cc:dd:ee:ff',
                'ip': '10.0.0.9',
                'source': 'cli',
                'collected_at': '2026-12-03T10:00:02+00:00',
                'is_proxy': False,
            },
        ],
        'l2_paths': [
            {
                'l3_path': {'device_id': 'dev-1', 'device': 'core-1', 'prefix': '10.0.0.0/24'},
                'hops': [
                    {
                        'device_id': 'dev-1',
                        'device': 'core-1',
                        'port': 'Gi1/0/9',
                        'vlan': '20',
                        'mac': 'aa:bb:cc:dd:ee:ff',
                    },
                ],
            },
        ],
        'terminal_candidates': [
            {
                'device_id': 'dev-1',
                'device': 'core-1',
                'port': 'Gi1/0/9',
                'vlan': '20',
                'mac': 'aa:bb:cc:dd:ee:ff',
                'confidence': 'high',
                'l3_path': {'device_id': 'dev-1', 'device': 'core-1'},
                'l2_path': [{'device_id': 'dev-1', 'port': 'Gi1/0/9'}],
            },
        ],
        'queried_devices': {'route': ['dev-1'], 'arp': ['dev-1'], 'mac': ['dev-1'], 'lldp': []},
        'searched_devices': {'arp': ['dev-1'], 'mac': ['dev-1'], 'lldp': []},
        'locations': [
            {
                'switch_id': 'dev-1',
                'switch_name': 'core-1',
                'port': 'Gi1/0/9',
                'vlan': '20',
                'type': 'PATH_TRACED',
                'is_uplink': False,
                'note': '物理接入口已确认',
            },
        ],
        'arp_source': {'device_id': 'dev-1', 'device': 'core-1', 'interface': 'Vlan20', 'vlan': '20'},
        'mac': 'aa:bb:cc:dd:ee:ff',
        'mac_display': 'AA:BB:CC:DD:EE:FF',
        'mac_lookup': {'status': 'found'},
        'coverage_gaps': ['route_discard:dev-2:0.0.0.0/0'],
        'errors': [],
        'warnings': [],
        'trace_steps': ['[core-1] 路由命中 10.0.0.0/24'],
        'freshness': {'route': 3, 'arp': 2, 'mac': 2, 'topology': None},
        'cache': {'route': 'miss', 'arp': 'miss', 'mac': 'miss', 'result': 'miss'},
        'limits': {'max_l3_hops': 8},
        'dependency_manifest': {'version': 1},
        'evidence_collected_at': '2026-12-03T10:00:02+00:00',
        'timestamp': '2026-12-03T10:00:05+00:00',
    }
    payload.update(overrides)
    return payload


def _run_row(**overrides):
    row = {
        'id': 'locator-run-abc',
        'owner_id': 'sx-tester',
        'deployment_id': 'deploy-1',
        'tenant_id': 'tenant-default',
        'scope_hash': 'scope-hash',
        'network_domain_id': '',
        'site_id': 'site-1',
        'vrf_name': 'default',
        'target_ip': '10.0.0.9',
        'start_device_id': '',
        'mode': 'normal',
        'force_refresh': False,
        'authorization_scope_hash': 'scope-hash',
        'status': 'queued',
        'deadline_at': '2026-12-03T10:03:00+00:00',
        'result': {},
        'stats': {'authorized_device_ids': ['dev-1', 'dev-2']},
        'error_code': '',
        'error_message': '',
        'version': 1,
        'cancel_requested_at': None,
        'created_at': '2026-12-03T10:00:00+00:00',
        'started_at': None,
        'completed_at': None,
        'updated_at': '2026-12-03T10:00:00+00:00',
        'lease_owner': 'worker-1',
        'lease_token': 'token-1',
        'lease_until': '2026-12-03T10:00:30+00:00',
        'dependency_manifest': {},
    }
    row.update(overrides)
    return row


class IpLocatorRunRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        cases = {
            'netops-ip-locator-trace': '/api/netops/ip-locator/trace/',
            'netops-ip-locator-runs': '/api/netops/ip-locator/runs/',
            'netops-ip-locator-run-detail': '/api/netops/ip-locator/runs/locator-run-abc/',
            'netops-ip-locator-run-cancel': '/api/netops/ip-locator/runs/locator-run-abc/cancel/',
            'netops-ip-locator-health': '/api/netops/ip-locator/health/',
        }
        for name, expected in cases.items():
            kwargs = {'run_id': 'locator-run-abc'} if 'run' in name and name != 'netops-ip-locator-runs' else {}
            self.assertEqual(reverse(name, kwargs=kwargs), expected)

    def test_actions_are_registered_for_rbac_surface(self):
        mapping = IpLocatorViewSet.rbac_permissions
        for action in ('trace', 'runs', 'run_detail', 'run_cancel'):
            self.assertEqual(mapping[action], 'netops.locate.operate')
        self.assertEqual(mapping['health'], 'netops.locate.view')


class IpLocatorParamTests(SimpleTestCase):
    def test_target_ip_is_normalized(self):
        self.assertEqual(
            ip_locator_run_ops.normalize_target_ip(' 10.0.0.9 '),
            '10.0.0.9',
        )

    def test_invalid_ip_is_rejected(self):
        for value in ('', '   ', 'not-an-ip', '10.0.0.999', '1' * 80):
            with self.assertRaisesMessage(ValueError, ''):
                ip_locator_run_ops.normalize_target_ip(value)

    def test_network_domain_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '网络域'):
            ip_locator_run_ops.normalize_params({'ip': '10.0.0.9', 'network_domain_id': 'nd-1'})

    def test_overlong_scope_fields_are_rejected(self):
        for field in ('site_id', 'start_device_id', 'vrf'):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    ip_locator_run_ops.normalize_params({'ip': '10.0.0.9', field: 'x' * 200})

    def test_vrf_defaults(self):
        params = ip_locator_run_ops.normalize_params({'ip': '10.0.0.9'})
        self.assertEqual(params['vrf'], 'default')
        self.assertFalse(params['force_refresh'])

    def test_run_id_is_required_and_bounded(self):
        with self.assertRaises(ValueError):
            ip_locator_run_ops.normalize_run_id('')
        with self.assertRaises(ValueError):
            ip_locator_run_ops.normalize_run_id('x' * 300)
        self.assertEqual(ip_locator_run_ops.normalize_run_id(' locator-run:1 '), 'locator-run:1')


class IpLocatorScopeTests(SimpleTestCase):
    def test_empty_scope_is_404_semantics(self):
        with mock.patch.object(
            network_views.mac_locate_ops, 'resolve_authorized_device_ids', return_value=[],
        ):
            with self.assertRaisesMessage(LookupError, '没有可访问的在线网络设备'):
                ip_locator_run_ops.resolve_scope(mock.MagicMock(), {'id': 'u'})

    def test_start_device_outside_scope_is_404_semantics(self):
        with mock.patch.object(
            network_views.mac_locate_ops, 'resolve_authorized_device_ids',
            return_value=['dev-1'],
        ):
            with self.assertRaisesMessage(LookupError, '超出当前授权范围'):
                ip_locator_run_ops.resolve_scope(
                    mock.MagicMock(), {'id': 'u'}, start_device_id='dev-9',
                )


class IpLocatorResultProjectionTests(SimpleTestCase):
    def test_result_whitelist_drops_internal_fields(self):
        payload = ip_locator_run_ops.project_result(_trace_result())
        self.assertEqual(payload['target_ip'], '10.0.0.9')
        self.assertTrue(payload['found'])
        self.assertEqual(payload['trace_status'], 'terminal')
        for forbidden in ('dependency_manifest', 'authorized_device_ids', 'tenant_id', 'deployment_id'):
            self.assertNotIn(forbidden, payload)
        self.assertNotIn('authorization_scope_hash', payload['scope'])
        self.assertNotIn('tenant_id', payload['scope'])
        self.assertEqual(payload['scope']['site_id'], 'site-1')
        self.assertNotIn('is_proxy', payload['arp_evidence'][0])
        self.assertEqual(payload['locations'][0]['switch_name'], 'core-1')
        self.assertEqual(payload['l2_paths'][0]['hops'][0]['port'], 'Gi1/0/9')
        self.assertEqual(payload['terminal_candidates'][0]['l2_path'][0]['port'], 'Gi1/0/9')
        self.assertEqual(payload['queried_devices']['route'], ['dev-1'])
        self.assertEqual(payload['coverage_gaps'], ['route_discard:dev-2:0.0.0.0/0'])

    def test_missing_result_is_normalized(self):
        payload = ip_locator_run_ops.project_result(None)
        self.assertEqual(payload['l3_paths'], [])
        self.assertFalse(payload['found'])
        self.assertEqual(payload['errors'], [])

    def test_run_projection_drops_lease_and_scope_fields(self):
        payload = ip_locator_run_ops.project_run(_run_row())
        for forbidden in ('owner_id', 'tenant_id', 'scope_hash', 'authorization_scope_hash',
                          'deployment_id', 'lease_owner', 'lease_token', 'lease_until',
                          'updated_at', 'dependency_manifest'):
            self.assertNotIn(forbidden, payload)
        self.assertEqual(payload['status_label'], '排队中')
        self.assertNotIn('authorized_device_ids', payload['stats'])
        self.assertEqual(payload['stats']['coverage_gaps'], [])

    def test_run_projection_includes_result_when_present(self):
        payload = ip_locator_run_ops.project_run(_run_row(
            status='completed', result=_trace_result(),
            stats={'authorized_device_ids': ['dev-1'], 'conclusion': 'managed_access_confirmed',
                   'queried_devices': {'route': ['dev-1']}, 'coverage_gaps': []},
        ))
        self.assertEqual(payload['status_label'], '已完成')
        self.assertEqual(payload['result']['conclusion'], 'managed_access_confirmed')
        self.assertEqual(payload['stats']['conclusion'], 'managed_access_confirmed')


class IpLocatorTraceTests(SimpleTestCase):
    def _trace(self, data=None):
        return ip_locator_run_ops.trace(
            mock.MagicMock(), {'id': 'sx-tester', 'tenant_id': ''}, data or {'ip': '10.0.0.9'},
            runner=lambda coroutine: coroutine,
        )

    def test_trace_calls_engine_with_scope(self):
        with mock.patch.object(
            network_views.mac_locate_ops, 'resolve_authorized_device_ids',
            return_value=['dev-1', 'dev-2'],
        ), mock.patch.object(
            ip_locator_run_ops, '_trace_service',
        ) as service, mock.patch.object(
            ip_locator_run_ops, '_deadline_seconds', return_value=120,
        ):
            service.return_value.trace_ip_async.return_value = _trace_result()
            payload, audit = self._trace({'ip': '10.0.0.9', 'site_id': 'site-1', 'vrf': 'MGMT'})
        self.assertEqual(payload, ip_locator_run_ops.project_result(_trace_result()))
        kwargs = service.return_value.trace_ip_async.call_args.kwargs
        self.assertEqual(service.return_value.trace_ip_async.call_args.args, ('10.0.0.9',))
        self.assertEqual(kwargs['authorized_device_ids'], ['dev-1', 'dev-2'])
        self.assertEqual(kwargs['vrf'], 'MGMT')
        self.assertEqual(kwargs['site_id'], 'site-1')
        self.assertEqual(kwargs['deadline_seconds'], 120)
        self.assertEqual(audit['authorized_device_count'], 2)

    def test_trace_view_returns_payload_and_mirrors_event(self):
        payload = ip_locator_run_ops.project_result(_trace_result())
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'trace', return_value=(
                payload, {'authorized_device_count': 2, 'site_id': 'site-1', 'vrf': 'default', 'force_refresh': False},
            ),
        ) as traced, _connection(), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirrored:
            response = IpLocatorViewSet().trace(_request({'ip': '10.0.0.9'}))
        self.assertEqual(response.data, payload)
        self.assertTrue(traced.called)
        self.assertEqual(mirrored.call_args.kwargs['action'], 'netops.locate.trace')
        self.assertEqual(mirrored.call_args.kwargs['metadata']['conclusion'], 'managed_access_confirmed')

    def test_trace_failure_mirrors_failure(self):
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'trace', side_effect=TimeoutError('boom'),
        ), _connection(), mock.patch.object(
            network_views, 'mirror_failure',
        ) as failed:
            with self.assertRaises(Exception):
                IpLocatorViewSet().trace(_request({'ip': '10.0.0.9'}))
        self.assertEqual(failed.call_args.kwargs['action'], 'netops.locate.trace')


class IpLocatorRunTests(SimpleTestCase):
    def test_create_run_returns_202_and_starts_worker(self):
        run = _run_row()
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'create_run',
            return_value=({'site_id': '', 'vrf': 'default', 'force_refresh': False, 'ip': '10.0.0.9'},
                          ['dev-1'], run),
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'start_run_background',
        ) as started, _connection(), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirrored:
            response = IpLocatorViewSet().runs(_request({'ip': '10.0.0.9'}))
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data['id'], 'locator-run-abc')
        started.assert_called_once_with('locator-run-abc')
        self.assertEqual(mirrored.call_args.kwargs['action'], 'netops.locate.run_create')

    def test_create_run_rejects_bad_ip_before_engine(self):
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.mac_locate_ops, 'resolve_authorized_device_ids',
        ) as resolved, _connection(), mock.patch.object(
            network_views, 'mirror_failure',
        ):
            with self.assertRaises(ValidationError):
                IpLocatorViewSet().runs(_request({'ip': 'bad'}))
        resolved.assert_not_called()

    def test_get_run_returns_projected_row(self):
        payload = ip_locator_run_ops.project_run(_run_row())
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'get_run', return_value=payload,
        ) as fetched, _connection():
            response = IpLocatorViewSet().run_detail(_request(method='GET'), run_id='locator-run-abc')
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.args[2], 'locator-run-abc')

    def test_cancel_run_returns_row_and_mirrors(self):
        payload = ip_locator_run_ops.project_run(_run_row(status='cancelled'))
        with mock.patch.object(
            IpLocatorViewSet, 'netops_user', return_value={'id': 'sx-tester'},
        ), mock.patch.object(
            network_views.ip_locator_run_ops, 'cancel_run', return_value=(['dev-1'], payload),
        ) as cancelled, _connection(), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirrored:
            response = IpLocatorViewSet().run_cancel(_request({}), run_id='locator-run-abc')
        self.assertEqual(response.data, payload)
        self.assertTrue(cancelled.called)
        self.assertEqual(mirrored.call_args.kwargs['action'], 'netops.locate.run_cancel')


class IpLocatorRunServiceTests(SimpleTestCase):
    def _user(self):
        return {'id': 'sx-tester', 'username': 'tester'}

    def test_get_run_revalidates_current_scope(self):
        with mock.patch.object(
            ip_locator_run_ops, '_task_service',
        ) as service, mock.patch.object(
            ip_locator_run_ops, 'resolve_scope', return_value=['dev-9'],
        ):
            service.return_value.get_locator_run.return_value = _run_row()
            with self.assertRaisesMessage(LookupError, '定位任务不存在或无权访问'):
                ip_locator_run_ops.get_run(mock.MagicMock(), self._user(), 'locator-run-abc')

    def test_get_run_not_found(self):
        with mock.patch.object(ip_locator_run_ops, '_task_service') as service:
            service.return_value.get_locator_run.return_value = None
            with self.assertRaisesMessage(LookupError, '定位任务不存在或无权访问'):
                ip_locator_run_ops.get_run(mock.MagicMock(), self._user(), 'locator-run-abc')

    def test_get_run_permission_error_is_404(self):
        from netops.engine.services.ip_locator_task_service import LocatorPermissionError

        with mock.patch.object(ip_locator_run_ops, '_task_service') as service:
            service.return_value.get_locator_run.side_effect = LocatorPermissionError('nope')
            with self.assertRaises(LookupError):
                ip_locator_run_ops.get_run(mock.MagicMock(), self._user(), 'locator-run-abc')

    def test_postgres_unavailable_is_503(self):
        with mock.patch.object(ip_locator_run_ops, '_task_service') as service:
            service.return_value.get_locator_run.side_effect = RuntimeError(
                'The V2 IP locator task service requires PostgreSQL',
            )
            with self.assertRaises(ip_locator_run_ops.LocatorRunUnavailable) as raised:
                ip_locator_run_ops.get_run(mock.MagicMock(), self._user(), 'locator-run-abc')
        self.assertEqual(raised.exception.status_code, 503)

    def test_cancel_returns_projected_row(self):
        with mock.patch.object(ip_locator_run_ops, '_task_service') as service, mock.patch.object(
            ip_locator_run_ops, 'resolve_scope', return_value=['dev-1', 'dev-2'],
        ):
            service.return_value.get_locator_run.return_value = _run_row()
            service.return_value.cancel_locator_run.return_value = _run_row(status='cancelled')
            authorized, payload = ip_locator_run_ops.cancel_run(
                mock.MagicMock(), self._user(), 'locator-run-abc',
            )
        self.assertEqual(authorized, ['dev-1', 'dev-2'])
        self.assertEqual(payload['status'], 'cancelled')
        self.assertEqual(payload['status_label'], '已取消')

    def test_create_run_requires_owner(self):
        with mock.patch.object(
            ip_locator_run_ops, 'resolve_scope', return_value=['dev-1'],
        ):
            with self.assertRaises(ValueError):
                ip_locator_run_ops.create_run(mock.MagicMock(), {}, {'ip': '10.0.0.9'})

    def test_create_run_passes_authorized_ids_in_stats(self):
        with mock.patch.object(
            ip_locator_run_ops, 'resolve_scope', return_value=['dev-1', 'dev-2'],
        ), mock.patch.object(
            ip_locator_run_ops, '_task_service',
        ) as service:
            service.return_value.create_locator_run.return_value = _run_row()
            params, authorized, run = ip_locator_run_ops.create_run(
                mock.MagicMock(), self._user(), {'ip': '10.0.0.9'},
            )
        kwargs = service.return_value.create_locator_run.call_args.kwargs
        self.assertEqual(kwargs['initial_stats']['authorized_device_ids'], ['dev-1', 'dev-2'])
        self.assertEqual(kwargs['owner_id'], 'sx-tester')
        self.assertEqual(authorized, ['dev-1', 'dev-2'])
        self.assertEqual(params['ip'], '10.0.0.9')


class IpLocatorHealthTests(SimpleTestCase):
    def test_health_reports_cache_and_pool(self):
        cache = mock.MagicMock()
        cache.health_summary.return_value = {
            'backend': 'redis',
            'configured': True,
            'namespace': 'ip-locator',
            'status': 'ok',
            'available': True,
            'degraded': False,
            'host': 'cache.internal',
            'port': 6379,
            'db': 0,
            'tls': False,
            'latency_ms': 1.5,
            'checked_at': '2026-12-03T10:00:00+00:00',
            'error_kind': '',
        }
        pool = mock.MagicMock()
        pool.snapshot.return_value = {
            'active_sessions': 2, 'active_commands': 1,
            'idle_timeout_seconds': 15, 'max_sessions': 5,
        }
        with mock.patch(
            'netops.engine.services.ip_locator_cache_service.get_locator_cache',
            return_value=cache,
        ), mock.patch(
            'netops.engine.services.ip_locator_session_pool.get_ip_locator_session_pool',
            return_value=pool,
        ):
            payload = ip_locator_run_ops.health()
        self.assertTrue(payload['feature_enabled'])
        self.assertEqual(payload['transport'], 'ssh_cli_only')
        self.assertFalse(payload['snmp_used'])
        self.assertTrue(payload['redis']['available'])
        self.assertEqual(payload['redis']['status_label'], '正常')
        self.assertNotIn('host', payload['redis'])
        self.assertNotIn('port', payload['redis'])
        self.assertEqual(payload['ssh_session_pool']['active_sessions'], 2)

    def test_health_degrades_without_raising(self):
        with mock.patch(
            'netops.engine.services.ip_locator_cache_service.get_locator_cache',
            side_effect=RuntimeError('boom'),
        ), mock.patch(
            'netops.engine.services.ip_locator_session_pool.get_ip_locator_session_pool',
            side_effect=RuntimeError('boom'),
        ):
            payload = ip_locator_run_ops.health()
        self.assertFalse(payload['redis']['available'])
        self.assertTrue(payload['redis']['degraded'])
        self.assertEqual(payload['ssh_session_pool']['active_sessions'], 0)

    def test_health_view_returns_payload(self):
        payload = {'feature_enabled': True, 'redis': {}, 'ssh_session_pool': {}}
        with mock.patch.object(
            network_views.ip_locator_run_ops, 'health', return_value=payload,
        ) as helper:
            response = IpLocatorViewSet().health(_request(method='GET'))
        self.assertEqual(response.data, payload)
        self.assertTrue(helper.called)
