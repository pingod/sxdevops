"""IP 定位扩展动作的单元测试：诊断、连通性探测、NSOT 同步与路由上下文。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import views as network_views
from netops.network.views import IpLocatorViewSet


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class IpLocatorActionRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        cases = {
            'netops-ip-locator-diagnose': '/api/netops/ip-locator/diagnose/',
            'netops-ip-locator-probe': '/api/netops/ip-locator/probe/',
            'netops-ip-locator-nsot-sync': '/api/netops/ip-locator/nsot-sync/',
            'netops-ip-locator-routing-contexts': '/api/netops/ip-locator/routing-contexts/',
        }
        for name, expected in cases.items():
            self.assertEqual(reverse(name), expected)

    def test_actions_are_registered_for_rbac_surface(self):
        self.assertEqual(IpLocatorViewSet.rbac_permissions['diagnose'], 'netops.locate.operate')
        self.assertEqual(IpLocatorViewSet.rbac_permissions['probe'], 'netops.locate.operate')
        self.assertEqual(IpLocatorViewSet.rbac_permissions['nsot_sync'], 'netops.ipam.manage')
        self.assertEqual(IpLocatorViewSet.rbac_permissions['routing_contexts'], 'netops.locate.view')


class IpLocatorDiagnoseTests(SimpleTestCase):
    def test_diagnose_requires_source_and_target(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().diagnose(_request({'source_ip': '10.0.0.1'}))

    def test_diagnose_rejects_bad_protocol(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().diagnose(_request({
                'source_ip': '10.0.0.1', 'target_ip': '10.0.0.2', 'protocol': 'SCTP',
            }))

    def test_diagnose_runs_async_bridge(self):
        payload = {'diagnosis_run_id': 'run-1', 'steps': [], 'hops': []}
        with mock.patch.object(IpLocatorViewSet, '_run_async', return_value=payload) as bridged, \
                mock.patch(
                    'netops.engine.services.diagnose_service.run_diagnose_async',
                ) as async_fn:
            response = IpLocatorViewSet().diagnose(_request({
                'source_ip': '10.0.0.1',
                'target_ip': '10.0.0.2',
                'port': 22,
                'protocol': 'tcp',
                'vrf': 'MGMT',
            }))
        self.assertEqual(response.data, payload)
        self.assertTrue(bridged.called)
        self.assertEqual(async_fn.call_args.args, ('10.0.0.1', '10.0.0.2'))
        self.assertEqual(async_fn.call_args.kwargs['port'], 22)
        self.assertEqual(async_fn.call_args.kwargs['protocol'], 'TCP')
        self.assertEqual(async_fn.call_args.kwargs['vrf'], 'MGMT')


class IpLocatorProbeTests(SimpleTestCase):
    def test_probe_requires_target(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().probe(_request({}))

    def test_probe_rejects_unknown_test(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().probe(_request({'target': '10.0.0.2', 'tests': ['mtr']}))

    def test_probe_rejects_bad_ports(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().probe(_request({'target': '10.0.0.2', 'tcp_ports': [0]}))

    def test_probe_runs_async_bridge(self):
        payload = {'target': '10.0.0.2', 'tests': {}}
        with mock.patch.object(IpLocatorViewSet, '_run_async', return_value=payload) as bridged, \
                mock.patch(
                    'netops.engine.services.connectivity_service.run_probe_async',
                ) as async_fn:
            response = IpLocatorViewSet().probe(_request({
                'target': '10.0.0.2',
                'tests': ['ping', 'tcp'],
                'tcp_ports': [22, 443],
                'ping_count': 3,
            }))
        self.assertEqual(response.data, payload)
        self.assertTrue(bridged.called)
        self.assertEqual(async_fn.call_args.args[0], '10.0.0.2')
        self.assertEqual(async_fn.call_args.kwargs['tcp_ports'], [22, 443])
        self.assertEqual(async_fn.call_args.kwargs['ping_count'], 3)


class IpLocatorNsotSyncTests(SimpleTestCase):
    def test_nsot_sync_passes_device_ids_and_mirrors(self):
        result = {'devices': 2, 'created': 1}
        with mock.patch(
            'netops.engine.services.ip_locator_service.run_unified_nsot_sync',
            return_value=result,
        ) as synced, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = IpLocatorViewSet().nsot_sync(_request({'device_ids': ['d1', 'd2']}))
        self.assertEqual(response.data, result)
        self.assertEqual(synced.call_args.args[0], ['d1', 'd2'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.nsot_sync')

    def test_nsot_sync_without_ids_means_all(self):
        with mock.patch(
            'netops.engine.services.ip_locator_service.run_unified_nsot_sync',
            return_value={},
        ) as synced, mock.patch.object(network_views, 'mirror_event'):
            IpLocatorViewSet().nsot_sync(_request({}))
        self.assertIsNone(synced.call_args.args[0])

    def test_nsot_sync_rejects_non_list(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            IpLocatorViewSet().nsot_sync(_request({'device_ids': 'd1'}))


class IpLocatorRoutingContextTests(SimpleTestCase):
    def test_routing_contexts_wraps_items(self):
        items = [{'id': 'c1', 'local_context_key': 'default'}]
        with mock.patch(
            'netops.engine.services.ipam_routing_context_service.list_device_routing_contexts',
            return_value=items,
        ) as listed:
            response = IpLocatorViewSet().routing_contexts(
                _request(method='GET', params={'device_id': 'd1'}),
            )
        self.assertEqual(response.data, {'items': items, 'total': 1})
        self.assertEqual(listed.call_args.kwargs['device_id'], 'd1')

    def test_routing_contexts_empty(self):
        with mock.patch(
            'netops.engine.services.ipam_routing_context_service.list_device_routing_contexts',
            return_value=[],
        ):
            response = IpLocatorViewSet().routing_contexts(_request(method='GET'))
        self.assertEqual(response.data, {'items': [], 'total': 0})
