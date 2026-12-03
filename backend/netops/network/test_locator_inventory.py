"""ARP 手动采集与 IP 资产明细的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import locator_inventory_ops
from netops.network import views as network_views
from netops.network.views import IpLocatorViewSet


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _runner(payload):
    """模拟异步桥：关闭未等待的协程并直接返回给定结果。"""

    def run(coroutine):
        coroutine.close()
        return payload

    return run


def _sweep(**overrides):
    payload = {
        'collection_run_id': 'run-1',
        'eligible_devices': 3,
        'total_eligible_devices': 3,
        'skipped_backoff_devices': 0,
        'batch_size': 3,
        'max_batch_size': 50,
        'devices_with_entries': 2,
        'collected_entries': 12,
        'elapsed_seconds': 1.5,
        'skipped': False,
        'skip_reason': '',
        'device_results': [
            {
                'device_id': 'd1', 'device': 'sw-core-01', 'entry_count': 8,
                'transport': 'snmp', 'status': 'success', 'failure_class': '',
                'error_message': 'should be dropped',
            },
            {
                'device_id': 'd2', 'device': 'sw-acc-02', 'entry_count': 0,
                'transport': 'snmp', 'status': 'failed', 'failure_class': 'timeout',
            },
            {
                'device_id': 'd3', 'device': 'sw-acc-03', 'entry_count': 4,
                'transport': 'cli', 'status': 'success', 'failure_class': '',
            },
        ],
        'tenant_id': 'tenant-default',
    }
    payload.update(overrides)
    return payload


def _arp_table():
    return {
        'total': 2,
        'out_of_scope_total': 1,
        'ttl_seconds': 300,
        'sweep_interval_seconds': 900,
        'timestamp': '2026-12-03T10:00:00+08:00',
        'entries': [
            {
                'ip': '192.0.2.10', 'mac': '02:00:00:00:00:01', 'vlan_id': 10,
                'vrf': 'default', 'vendor': 'Example', 'interface': 'Gi0/1',
                'device': 'sw-core-01', 'device_id': 'd1', 'source': 'arp_table',
                'collection_scope': 'in_scope', 'cached_at': '2026-12-03T09:59:00+08:00',
                'freshness': 'fresh', 'mac_raw': '020000000001',
                'resolved_addresses': ['10.0.0.1'], 'tenant_id': 'tenant-default',
            },
            {
                'ip': '192.0.2.11', 'mac': '02:00:00:00:00:02', 'vlan_id': 20,
                'vrf': 'default', 'vendor': 'Example', 'interface': 'Gi0/2',
                'device': 'fw-edge-01', 'device_id': 'd9', 'source': 'arp_cache',
                'collection_scope': 'out_of_scope', 'cached_at': '2026-12-03T09:58:00+08:00',
                'freshness': 'stale',
            },
        ],
    }


class LocatorInventoryRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ip-locator-arp-sweep'), '/api/netops/ip-locator/arp-sweep/',
        )
        self.assertEqual(
            reverse('netops-ip-locator-ip-inventory'), '/api/netops/ip-locator/ip-inventory/',
        )

    def test_actions_are_registered_for_rbac_surface(self):
        self.assertEqual(IpLocatorViewSet.rbac_permissions['arp_sweep'], 'netops.locate.operate')
        self.assertEqual(IpLocatorViewSet.rbac_permissions['ip_inventory'], 'netops.locate.view')


class ArpSweepOpsTests(SimpleTestCase):
    def test_sweep_projects_evidence_and_returns_table(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.project_endpoint_evidence',
        ) as project, mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            payload = locator_inventory_ops.trigger_arp_sweep(_runner(_sweep()))
        self.assertTrue(project.called)
        self.assertTrue(payload['success'])
        self.assertIn('采集到 12 条 ARP 记录', payload['message'])
        self.assertIn('1 台失败', payload['message'])
        self.assertEqual(payload['data']['total'], 2)
        self.assertEqual(payload['data']['out_of_scope_total'], 1)

    def test_sweep_projection_drops_internal_fields(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.project_endpoint_evidence',
        ), mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            payload = locator_inventory_ops.trigger_arp_sweep(_runner(_sweep()))
        self.assertNotIn('tenant_id', payload['sweep'])
        self.assertNotIn('tenant_id', payload['data']['entries'][0])
        self.assertNotIn('resolved_addresses', payload['data']['entries'][0])
        self.assertNotIn('mac_raw', payload['data']['entries'][0])
        self.assertNotIn('error_message', payload['sweep']['device_results'][0])
        self.assertEqual(payload['data']['entries'][0]['device_name'], 'sw-core-01')

    def test_sweep_skipped_message(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            payload = locator_inventory_ops.trigger_arp_sweep(
                _runner(_sweep(skipped=True, skip_reason='already_running')),
            )
        self.assertIn('已跳过', payload['message'])
        self.assertTrue(payload['sweep']['skipped'])

    def test_sweep_without_new_entries_keeps_history(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.project_endpoint_evidence',
        ), mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            payload = locator_inventory_ops.trigger_arp_sweep(
                _runner(_sweep(
                    collected_entries=0, devices_with_entries=0,
                    device_results=[{'status': 'no_data'}, {'status': 'failed'}],
                )),
            )
        self.assertIn('没有解析到新的 ARP 记录', payload['message'])
        self.assertIn('保留 2 条历史数据', payload['message'])

    def test_sweep_without_devices(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            payload = locator_inventory_ops.trigger_arp_sweep(
                _runner(_sweep(eligible_devices=0, collected_entries=0, device_results=[])),
            )
        self.assertIn('没有配置可用于 ARP 采集的在线设备', payload['message'])

    def test_sweep_does_not_project_when_skipped(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.project_endpoint_evidence',
        ) as project, mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ):
            locator_inventory_ops.trigger_arp_sweep(_runner(_sweep(skipped=True)))
        self.assertFalse(project.called)


class IpInventoryOpsTests(SimpleTestCase):
    def _engine_payload(self):
        return {
            'total': 2,
            'type_stats': {'dynamic': 1, 'static': 1},
            'site_stats': {'站点 A': 2},
            'table_name': 'ip_inventory',
            'columns': ['ip', 'mask', 'device_id'],
            'timestamp': '2026-12-03T10:00:00+08:00',
            'entries': [
                {
                    'ip': '192.0.2.20', 'mask': '255.255.255.0', 'device_id': 'd1',
                    'device_name': 'sw-core-01', 'interface': 'Vlan10', 'type': 'static',
                    'last_seen': '2026-12-03T09:00:00+08:00', 'site_name': '站点 A',
                    'tenant_id': 'tenant-default', 'resolved_addresses': ['10.0.0.1'],
                },
                {
                    'ip': '192.0.2.21', 'mask': '255.255.255.0', 'device_id': 'd2',
                    'device_name': '', 'interface': 'Gi0/3', 'type': 'dynamic',
                    'last_seen': '2026-12-03T09:30:00+08:00', 'site_name': '站点 A',
                },
            ],
        }

    def test_inventory_projects_entries(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.get_ip_inventory',
            return_value=self._engine_payload(),
        ):
            payload = locator_inventory_ops.ip_inventory()
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['type_stats']['dynamic'], 1)
        self.assertEqual(payload['table_name'], 'ip_inventory')
        self.assertEqual(payload['generated_at'], '2026-12-03T10:00:00+08:00')
        first = payload['entries'][0]
        self.assertEqual(first['device_name'], 'sw-core-01')
        self.assertNotIn('tenant_id', first)
        self.assertNotIn('resolved_addresses', first)

    def test_inventory_empty_table(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.get_ip_inventory',
            return_value={},
        ):
            payload = locator_inventory_ops.ip_inventory()
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['entries'], [])
        self.assertEqual(payload['type_stats'], {})
        self.assertEqual(payload['table_name'], 'ip_inventory')


class IpLocatorInventoryViewTests(SimpleTestCase):
    def test_arp_sweep_mirrors_event(self):
        with mock.patch.object(
            IpLocatorViewSet, '_run_async', side_effect=_runner(_sweep()),
        ), mock.patch(
            'netops.engine.services.ip_locator_service.project_endpoint_evidence',
        ), mock.patch(
            'netops.engine.services.ip_locator_service.get_arp_table',
            return_value=_arp_table(),
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            response = IpLocatorViewSet().arp_sweep(_request(method='POST'))
        self.assertTrue(response.data['success'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.locate.arp_sweep')
        self.assertEqual(mirror.call_args.kwargs['metadata']['collected_entries'], 12)

    def test_arp_sweep_failure_mirrors_and_returns_502(self):
        from netops.core.views import NetopsEngineError

        with mock.patch.object(
            IpLocatorViewSet, '_run_async', side_effect=RuntimeError('sweep boom'),
        ), mock.patch.object(network_views, 'mirror_failure') as failure:
            with self.assertRaises(NetopsEngineError) as raised:
                IpLocatorViewSet().arp_sweep(_request(method='POST'))
        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.locate.arp_sweep')

    def test_ip_inventory_returns_payload(self):
        payload = {'total': 0, 'entries': [], 'type_stats': {}, 'site_stats': {}}
        with mock.patch.object(
            locator_inventory_ops, 'ip_inventory', return_value=payload,
        ):
            response = IpLocatorViewSet().ip_inventory(_request())
        self.assertEqual(response.data, payload)
