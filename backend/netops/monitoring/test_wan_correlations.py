"""WAN 关联分析接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import views as monitoring_views
from netops.monitoring.views import WanCorrelationViewSet, WanLinkViewSet


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class WanCorrelationRouteTests(SimpleTestCase):
    def test_list_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-wan-correlation-list'),
            '/api/netops/wan-correlations/',
        )

    def test_recompute_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-wan-correlation-recompute'),
            '/api/netops/wan-correlations/recompute/',
        )

    def test_route_resolves_to_view(self):
        match = resolve('/api/netops/wan-correlations/')
        self.assertIs(match.func.cls, WanCorrelationViewSet)

    def test_wan_link_options_and_cockpit_routes(self):
        self.assertEqual(
            reverse('netops-wan-link-options'),
            '/api/netops/wan-links/options/',
        )
        self.assertEqual(
            reverse('netops-wan-link-cockpit'),
            '/api/netops/wan-links/cockpit/',
        )


class WanCorrelationPermissionTests(SimpleTestCase):
    def test_viewset_registers_view_permission_for_reads(self):
        for action in ('list', 'retrieve'):
            self.assertEqual(
                WanCorrelationViewSet.rbac_permissions[action],
                'netops.wan.view',
            )

    def test_recompute_requires_manage_in_view(self):
        with mock.patch.object(monitoring_views, '_require_permission') as required, \
                mock.patch(
                    'netops.engine.services.wan_p2_service.recompute_wan_correlations',
                    return_value={'links': 2, 'evaluated': 1},
                ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanCorrelationViewSet().recompute(
                _request(method='POST'),
            )
        required.assert_called_once()
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')
        self.assertEqual(response.data, {'links': 2, 'evaluated': 1})
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.wan.correlation.recompute',
        )


class WanCorrelationListTests(SimpleTestCase):
    def test_list_passes_filters_and_pagination(self):
        payload = {'items': [{'id': 'e1'}], 'total': 1, 'page': 2, 'page_size': 10}
        with mock.patch(
            'netops.engine.services.wan_p2_service.list_wan_correlation_events',
            return_value=payload,
        ) as listed:
            response = WanCorrelationViewSet().list(_request({
                'page': '2',
                'page_size': '10',
                'status': 'open',
                'severity': 'major',
                'keyword': 'isp',
                'site_id': 's1',
                'provider': 'telecom',
            }))
        self.assertEqual(response.data, payload)
        kwargs = listed.call_args.kwargs
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 10)
        self.assertEqual(kwargs['status'], 'open')
        self.assertEqual(kwargs['severity'], 'major')
        self.assertEqual(kwargs['keyword'], 'isp')
        self.assertEqual(kwargs['site_id'], 's1')
        self.assertEqual(kwargs['provider'], 'telecom')
        self.assertEqual(kwargs['tenant_id'], '')

    def test_page_size_is_capped(self):
        with mock.patch(
            'netops.engine.services.wan_p2_service.list_wan_correlation_events',
            return_value={'items': [], 'total': 0},
        ) as listed:
            WanCorrelationViewSet().list(_request({'page_size': '9999'}))
        self.assertEqual(listed.call_args.kwargs['page_size'], 200)

    def test_retrieve_missing_event_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.wan_p2_service.get_wan_correlation_event',
            return_value=None,
        ):
            with self.assertRaises(NotFound):
                WanCorrelationViewSet().retrieve(_request(), pk='missing')

    def test_retrieve_returns_event(self):
        payload = {'id': 'e1', 'title': '链路中断', 'evidence': []}
        with mock.patch(
            'netops.engine.services.wan_p2_service.get_wan_correlation_event',
            return_value=payload,
        ) as fetched:
            response = WanCorrelationViewSet().retrieve(_request(), pk='e1')
        self.assertEqual(response.data, payload)
        self.assertEqual(fetched.call_args.args[0], 'e1')


class WanOptionsAndCockpitTests(SimpleTestCase):
    def test_options_passes_filters(self):
        payload = {'devices': [], 'interfaces': [], 'sites': []}
        with mock.patch(
            'netops.engine.services.wan_link_service.list_wan_link_options',
            return_value=payload,
        ) as options:
            response = WanLinkViewSet().options(
                _request({'site_id': 's1', 'device_id': 'd1'}),
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(options.call_args.kwargs['site_id'], 's1')
        self.assertEqual(options.call_args.kwargs['device_id'], 'd1')

    def test_cockpit_returns_summary(self):
        payload = {
            'summary': {'total': 1, 'healthy': 1, 'risky': 0, 'active_alerts': 0},
            'correlations': [],
            'recommendations': [],
            'active_events': [],
            'latest_capacity': [],
        }
        with mock.patch(
            'netops.engine.services.wan_p2_service.get_wan_cockpit',
            return_value=payload,
        ):
            response = WanLinkViewSet().cockpit(_request())
        self.assertEqual(response.data, payload)

    def test_viewset_registers_options_and_cockpit_permissions(self):
        for action in ('options', 'cockpit'):
            self.assertEqual(
                WanLinkViewSet.rbac_permissions[action], 'netops.wan.view',
            )
