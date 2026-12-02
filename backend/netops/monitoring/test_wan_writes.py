"""WAN 链路/电路写操作的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import views as monitoring_views
from netops.monitoring.views import WanLinkViewSet


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class WanWriteRouteTests(SimpleTestCase):
    def test_circuit_routes_are_reversible(self):
        cases = {
            'netops-wan-link-circuit': ('/api/netops/wan-links/l1/circuit/', {'pk': 'l1'}),
            'netops-wan-link-sla': ('/api/netops/wan-links/l1/sla/', {'pk': 'l1'}),
            'netops-wan-link-endpoints': ('/api/netops/wan-links/l1/endpoints/', {'pk': 'l1'}),
            'netops-wan-link-endpoint-history': (
                '/api/netops/wan-links/l1/endpoint-history/', {'pk': 'l1'},
            ),
            'netops-wan-link-archive': ('/api/netops/wan-links/l1/archive/', {'pk': 'l1'}),
            'netops-wan-link-test-config': ('/api/netops/wan-links/l1/test-config/', {'pk': 'l1'}),
            'netops-wan-link-test-collection': ('/api/netops/wan-links/l1/test/', {'pk': 'l1'}),
        }
        for name, (expected, kwargs) in cases.items():
            self.assertEqual(reverse(name, kwargs=kwargs), expected)

    def test_crud_routes_are_reversible(self):
        self.assertEqual(reverse('netops-wan-link-list'), '/api/netops/wan-links/')
        self.assertEqual(
            reverse('netops-wan-link-detail', kwargs={'pk': 'l1'}),
            '/api/netops/wan-links/l1/',
        )


class WanWritePermissionTests(SimpleTestCase):
    def test_write_actions_are_registered_for_rbac_surface(self):
        for action in ('create', 'update', 'partial_update', 'destroy',
                       'circuit', 'sla', 'endpoints', 'endpoint_history',
                       'archive', 'test_config', 'test_collection'):
            self.assertIn(action, WanLinkViewSet.rbac_permissions)

    def test_create_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanLinkViewSet().create(_request({}))
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')

    def test_destroy_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanLinkViewSet().destroy(_request(method='DELETE'), pk='l1')
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')


class WanCreateUpdateTests(SimpleTestCase):
    def test_create_returns_201_and_mirrors_event(self):
        payload = {'id': 'l1', 'link_name': 'ISP-A'}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_link_service.upsert_wan_link',
                    return_value=payload,
                ) as saved, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanLinkViewSet().create(_request({'link_name': 'ISP-A'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(saved.call_args.args[0]['link_name'], 'ISP-A')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.link.create')

    def test_partial_update_merges_current_values(self):
        current = {
            'id': 'l1', 'device_id': 'd1', 'interface_id': 'i1', 'site_id': 's1',
            'link_name': 'ISP-A', 'link_role': 'primary', 'direction_mode': 'normal',
            'contracted_download_bps': 100_000_000,
            'contracted_upload_bps': 50_000_000,
            'collection_interval_sec': 60, 'enabled': True,
        }
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_link_service.get_wan_link',
                    return_value=current,
                ), \
                mock.patch(
                    'netops.engine.services.wan_link_service.upsert_wan_link',
                    return_value=current,
                ) as saved, \
                mock.patch.object(monitoring_views, 'mirror_event'):
            WanLinkViewSet().partial_update(_request({'link_name': 'ISP-A2'}), pk='l1')
        merged = saved.call_args.args[0]
        self.assertEqual(merged['link_name'], 'ISP-A2')
        self.assertEqual(merged['device_id'], 'd1')
        self.assertEqual(merged['contracted_download_mbps'], 100)

    def test_partial_update_missing_link_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_link_service.get_wan_link',
                    return_value=None,
                ):
            with self.assertRaises(NotFound):
                WanLinkViewSet().partial_update(_request({'link_name': 'x'}), pk='missing')

    def test_destroy_missing_link_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_link_service.delete_wan_link',
                    return_value=False,
                ):
            with self.assertRaises(NotFound):
                WanLinkViewSet().destroy(_request(method='DELETE'), pk='missing')


class WanCircuitTests(SimpleTestCase):
    def test_circuit_get_returns_detail(self):
        payload = {'id': 'l1', 'configuration_version': 2, 'endpoints': []}
        with mock.patch(
            'netops.engine.services.wan_circuit_service.get_wan_circuit',
            return_value=payload,
        ) as fetched:
            response = WanLinkViewSet().circuit(_request(method='GET'), pk='l1')
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.args[0], 'l1')

    def test_circuit_get_missing_link_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.wan_circuit_service.get_wan_circuit',
            return_value=None,
        ):
            with self.assertRaises(NotFound):
                WanLinkViewSet().circuit(_request(method='GET'), pk='missing')

    def test_circuit_save_passes_actor_and_link(self):
        result = {'id': 'l1', 'link_name': 'ISP-A', 'configuration_version': 2}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_circuit_service.save_wan_circuit',
                    return_value=result,
                ) as saved, \
                mock.patch.object(monitoring_views, 'mirror_event'):
            response = WanLinkViewSet().circuit(_request({'link_name': 'ISP-A'}), pk='l1')
        self.assertEqual(response.data, result)
        self.assertEqual(saved.call_args.kwargs['link_id'], 'l1')
        self.assertEqual(saved.call_args.kwargs['actor_id'], 'tester')

    def test_version_conflict_maps_to_409(self):
        from rest_framework.exceptions import APIException

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_circuit_service.save_wan_circuit',
                    side_effect=ValueError('configuration_version_conflict'),
                ):
            with self.assertRaises(APIException) as ctx:
                WanLinkViewSet().circuit(_request({}), pk='l1')
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn('configuration_version_conflict', str(ctx.exception.detail))

    def test_sla_get_returns_insufficient_data(self):
        payload = {'link_id': 'l1', 'status': 'insufficient_data', 'policy': None}
        with mock.patch(
            'netops.engine.services.wan_circuit_service.get_wan_circuit_sla',
            return_value=payload,
        ) as fetched:
            response = WanLinkViewSet().sla(_request(params={'window': '7d'}, method='GET'), pk='l1')
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.kwargs['window'], '7d')

    def test_sla_put_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanLinkViewSet().sla(_request({}, method='PUT'), pk='l1')
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')

    def test_sla_missing_policy_version_is_surfaced(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_circuit_service.upsert_wan_circuit_sla_policy',
                    side_effect=ValueError('policy_version_required'),
                ):
            with self.assertRaises(ValidationError) as ctx:
                WanLinkViewSet().sla(_request({}, method='PUT'), pk='l1')
        self.assertIn('policy_version_required', str(ctx.exception.detail))

    def test_endpoints_requires_integer_version(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(monitoring_views, '_require_permission'):
            with self.assertRaises(ValidationError):
                WanLinkViewSet().endpoints(_request({'endpoints': []}), pk='l1')

    def test_endpoints_replaces_and_mirrors(self):
        result = {'id': 'l1', 'configuration_version': 3}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_circuit_service.replace_wan_circuit_endpoints',
                    return_value=result,
                ) as replaced, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanLinkViewSet().endpoints(
                _request({'expected_version': 2, 'endpoints': [{'side': 'A'}, {'side': 'Z'}]}),
                pk='l1',
            )
        self.assertEqual(response.data, result)
        self.assertEqual(replaced.call_args.kwargs['expected_version'], 2)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.endpoints.save')

    def test_endpoint_history_wraps_items(self):
        items = [{'side': 'A', 'endpoint_version': 2}]
        with mock.patch(
            'netops.engine.services.wan_circuit_service.list_wan_circuit_endpoint_history',
            return_value=items,
        ):
            response = WanLinkViewSet().endpoint_history(_request(method='GET'), pk='l1')
        self.assertEqual(response.data, {'items': items, 'total': 1})

    def test_archive_returns_detail(self):
        result = {'id': 'l1', 'enabled': False}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_circuit_service.archive_wan_circuit',
                    return_value=result,
                ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanLinkViewSet().archive(_request({}), pk='l1')
        self.assertEqual(response.data, result)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.circuit.archive')


class WanTestActionTests(SimpleTestCase):
    def test_test_config_runs_async_bridge(self):
        payload = {'status': 'ok', 'items': []}
        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, '_run_async',
            return_value=payload,
        ) as bridged:
            response = WanLinkViewSet().test_config(
                _request({'device_id': 'd1', 'interface_id': 'i1'}), pk='l1',
            )
        self.assertEqual(response.data, payload)
        self.assertTrue(bridged.called)

    def test_test_collection_missing_link_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, '_run_async',
            return_value=None,
        ):
            with self.assertRaises(NotFound):
                WanLinkViewSet().test_collection(_request({}), pk='missing')

    def test_test_collection_returns_payload(self):
        payload = {'link_id': 'l1', 'status': 'unsupported', 'items': []}
        with mock.patch.object(
            monitoring_views.collection_diagnostics_ops, '_run_async',
            return_value=payload,
        ):
            response = WanLinkViewSet().test_collection(_request({}), pk='l1')
        self.assertEqual(response.data, payload)
