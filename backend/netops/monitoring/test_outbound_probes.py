"""出向探测接口的单元测试（不访问 nexora 数据库、不发起真实探测）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import outbound_views
from netops.monitoring.outbound_views import OutboundProbeViewSet


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class OutboundRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        cases = {
            'netops-outbound-probe-list': ('/api/netops/outbound-probes/', {}),
            'netops-outbound-probe-targets': ('/api/netops/outbound-probes/targets/', {}),
            'netops-outbound-probe-target': (
                '/api/netops/outbound-probes/targets/t1/', {'target_id': 't1'},
            ),
            'netops-outbound-probe-target-history': (
                '/api/netops/outbound-probes/targets/t1/history/', {'target_id': 't1'},
            ),
            'netops-outbound-probe-egress': ('/api/netops/outbound-probes/egress/', {}),
            'netops-outbound-probe-run': ('/api/netops/outbound-probes/run/', {}),
        }
        for name, (expected, kwargs) in cases.items():
            self.assertEqual(reverse(name, kwargs=kwargs), expected)

    def test_actions_are_registered_for_rbac_surface(self):
        for action in ('list', 'targets', 'target', 'target_history', 'egress', 'run'):
            self.assertIn(action, OutboundProbeViewSet.rbac_permissions)


class OutboundStatusTests(SimpleTestCase):
    def test_status_passes_history_hours(self):
        payload = {'current': None, 'history': [], 'targets': []}
        with mock.patch(
            'netops.engine.services.outbound_probe_service.get_outbound_status',
            return_value=payload,
        ) as fetched:
            response = OutboundProbeViewSet().list(
                _request(method='GET', params={'history_hours': '6'}),
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.kwargs['history_hours'], 6)

    def test_status_clamps_history_hours(self):
        with mock.patch(
            'netops.engine.services.outbound_probe_service.get_outbound_status',
            return_value={},
        ) as fetched:
            OutboundProbeViewSet().list(_request(method='GET', params={'history_hours': '9999'}))
        self.assertEqual(fetched.call_args.kwargs['history_hours'], 168)

    def test_status_rejects_non_integer_hours(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            OutboundProbeViewSet().list(
                _request(method='GET', params={'history_hours': 'abc'}),
            )

    def test_missing_node_maps_to_503(self):
        with mock.patch(
            'netops.engine.services.outbound_probe_service.get_outbound_status',
            side_effect=RuntimeError('No enabled outbound probe node is configured'),
        ):
            with self.assertRaises(outbound_views.OutboundUnavailable) as ctx:
                OutboundProbeViewSet().list(_request(method='GET'))
        self.assertEqual(ctx.exception.status_code, 503)


class OutboundTargetTests(SimpleTestCase):
    def test_targets_list_wraps_items(self):
        items = [{'id': 't1', 'target_name': '示例'}]
        with mock.patch(
            'netops.engine.services.outbound_probe_service.list_outbound_targets',
            return_value=items,
        ):
            response = OutboundProbeViewSet().targets(_request(method='GET'))
        self.assertEqual(response.data, {'items': items, 'total': 1})

    def test_create_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(outbound_views, '_require_manage') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                OutboundProbeViewSet().targets(_request({'target_name': 'x'}))
        self.assertTrue(required.called)

    def test_create_returns_201_and_mirrors_event(self):
        payload = {'id': 't1', 'target_name': '示例'}
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.upsert_outbound_target',
                    return_value=payload,
                ) as saved, \
                mock.patch.object(outbound_views, 'mirror_event') as mirror:
            response = OutboundProbeViewSet().targets(
                _request({'target_name': '示例', 'host': 'example.invalid'}),
            )
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(saved.call_args.kwargs['target_id'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.monitoring.outbound_target.save')

    def test_invalid_target_surfaces_as_400(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.upsert_outbound_target',
                    side_effect=ValueError('Unsupported probe type: BOGUS'),
                ):
            with self.assertRaises(ValidationError) as ctx:
                OutboundProbeViewSet().targets(_request({'probe_type': 'BOGUS'}))
        self.assertIn('Unsupported probe type', str(ctx.exception.detail))

    def test_target_get_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.outbound_probe_service.list_outbound_targets',
            return_value=[],
        ):
            with self.assertRaises(NotFound):
                OutboundProbeViewSet().target(_request(method='GET'), target_id='missing')

    def test_patch_merges_current_values(self):
        current = {
            'id': 't1', 'target_name': '旧名称', 'host': 'example.invalid', 'port': 443,
            'probe_type': 'TCP_CONNECT', 'group_name': 'business', 'url': '',
            'expected_status_code': 200, 'expected_keyword': '', 'timeout_ms': 2000,
            'enabled': True,
        }
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.list_outbound_targets',
                    return_value=[current],
                ), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.upsert_outbound_target',
                    return_value=current,
                ) as saved, \
                mock.patch.object(outbound_views, 'mirror_event'):
            OutboundProbeViewSet().target(
                _request({'target_name': '新名称'}, method='PATCH'), target_id='t1',
            )
        merged = saved.call_args.args[0]
        self.assertEqual(merged['target_name'], '新名称')
        self.assertEqual(merged['host'], 'example.invalid')
        self.assertEqual(saved.call_args.kwargs['target_id'], 't1')

    def test_delete_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.delete_outbound_target',
                    return_value=False,
                ):
            with self.assertRaises(NotFound):
                OutboundProbeViewSet().target(_request(method='DELETE'), target_id='missing')

    def test_delete_returns_204(self):
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.delete_outbound_target',
                    return_value=True,
                ), mock.patch.object(outbound_views, 'mirror_event') as mirror:
            response = OutboundProbeViewSet().target(_request(method='DELETE'), target_id='t1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.monitoring.outbound_target.delete')


class OutboundHistoryTests(SimpleTestCase):
    def test_history_returns_payload(self):
        payload = {'target': {'id': 't1'}, 'samples': []}
        with mock.patch(
            'netops.engine.services.outbound_probe_service.get_outbound_target_history',
            return_value=payload,
        ):
            response = OutboundProbeViewSet().target_history(
                _request(method='GET', params={'history_hours': '12'}), target_id='t1',
            )
        self.assertEqual(response.data, payload)

    def test_history_missing_target_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.outbound_probe_service.get_outbound_target_history',
            return_value=None,
        ):
            with self.assertRaises(NotFound):
                OutboundProbeViewSet().target_history(_request(method='GET'), target_id='missing')

    def test_history_rejects_reversed_range(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            OutboundProbeViewSet().target_history(
                _request(method='GET', params={
                    'start_time': '2026-12-02T10:00:00Z',
                    'end_time': '2026-12-02T09:00:00Z',
                }),
                target_id='t1',
            )

    def test_history_rejects_span_over_seven_days(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            OutboundProbeViewSet().target_history(
                _request(method='GET', params={
                    'start_time': '2026-11-01T00:00:00Z',
                    'end_time': '2026-12-02T00:00:00Z',
                }),
                target_id='t1',
            )


class OutboundRunTests(SimpleTestCase):
    def test_run_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(outbound_views, '_require_manage') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                OutboundProbeViewSet().run(_request({}))
        self.assertTrue(required.called)

    def test_run_passes_egress_flag_and_mirrors(self):
        result = {'run_id': 'run-1', 'status': 'healthy'}
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.run_outbound_probe_once',
                    return_value=result,
                ) as ran, \
                mock.patch.object(outbound_views, 'mirror_event') as mirror:
            response = OutboundProbeViewSet().run(_request({'include_egress_ip': True}))
        self.assertEqual(response.data, result)
        self.assertTrue(ran.call_args.kwargs['include_egress_ip'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.monitoring.outbound_probe.run')

    def test_run_without_node_maps_to_503(self):
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.run_outbound_probe_once',
                    side_effect=RuntimeError('No enabled outbound probe node is configured'),
                ):
            with self.assertRaises(outbound_views.OutboundUnavailable):
                OutboundProbeViewSet().run(_request({}))

    def test_egress_records_and_returns_detection(self):
        detected = {'confirmed_ip': '', 'public_ip_source': 'unknown'}
        with mock.patch.object(outbound_views, '_require_manage'), \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.record_outbound_egress_snapshot',
                ) as recorded, \
                mock.patch(
                    'netops.engine.services.outbound_probe_service.detect_egress_ip',
                    return_value=detected,
                ), \
                mock.patch.object(outbound_views, 'mirror_event'):
            response = OutboundProbeViewSet().egress(_request({}))
        self.assertTrue(recorded.called)
        self.assertEqual(response.data, detected)
