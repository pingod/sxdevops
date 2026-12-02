"""WAN 分组与报表接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import views as monitoring_views
from netops.monitoring.views import WanLinkGroupViewSet, WanReportViewSet


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class WanGroupReportRouteTests(SimpleTestCase):
    def test_group_routes_are_reversible(self):
        self.assertEqual(reverse('netops-wan-link-group-list'), '/api/netops/wan-link-groups/')
        self.assertEqual(
            reverse('netops-wan-link-group-detail', kwargs={'pk': 'g1'}),
            '/api/netops/wan-link-groups/g1/',
        )

    def test_report_routes_are_reversible(self):
        self.assertEqual(reverse('netops-wan-report-list'), '/api/netops/wan-reports/')
        self.assertEqual(
            reverse('netops-wan-report-detail', kwargs={'pk': 'r1'}),
            '/api/netops/wan-reports/r1/',
        )
        self.assertEqual(
            reverse('netops-wan-report-exported', kwargs={'pk': 'r1'}),
            '/api/netops/wan-reports/r1/exported/',
        )

    def test_actions_are_registered_for_rbac_surface(self):
        for action in ('list', 'retrieve', 'create', 'update', 'partial_update'):
            self.assertIn(action, WanLinkGroupViewSet.rbac_permissions)
        for action in ('list', 'retrieve', 'create', 'exported'):
            self.assertIn(action, WanReportViewSet.rbac_permissions)


class WanGroupTests(SimpleTestCase):
    def test_list_wraps_items(self):
        groups = [{'id': 'g1', 'group_name': '主备'}]
        with mock.patch(
            'netops.engine.services.wan_p1_service.list_wan_link_groups',
            return_value=groups,
        ):
            response = WanLinkGroupViewSet().list(_request(method='GET'))
        self.assertEqual(response.data, {'items': groups, 'total': 1})

    def test_retrieve_missing_group_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.wan_p1_service.list_wan_link_groups',
            return_value=[],
        ):
            with self.assertRaises(NotFound):
                WanLinkGroupViewSet().retrieve(_request(method='GET'), pk='missing')

    def test_create_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanLinkGroupViewSet().create(_request({'group_name': 'x'}))
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')

    def test_create_returns_201_and_mirrors_event(self):
        payload = {'id': 'g1', 'group_name': '主备', 'mode': 'primary_backup'}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.upsert_wan_link_group',
                    return_value=payload,
                ) as saved, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanLinkGroupViewSet().create(_request({
                'group_name': '主备',
                'mode': 'primary_backup',
                'members': [{'link_id': 'l1', 'role': 'primary'}],
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(saved.call_args.args[0]['group_name'], '主备')
        self.assertIsNone(saved.call_args.args[2])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.group.save')

    def test_partial_update_merges_current_members(self):
        current = {
            'id': 'g1', 'group_name': '主备', 'mode': 'primary_backup',
            'site_id': 's1', 'provider': 'ISP-A', 'enabled': True,
            'members': [
                {'link_id': 'l1', 'role': 'primary', 'priority': 10, 'weight': 1},
                {'link_id': 'l2', 'role': 'backup', 'priority': 20, 'weight': 1},
            ],
        }
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.list_wan_link_groups',
                    return_value=[current],
                ), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.upsert_wan_link_group',
                    return_value=current,
                ) as saved, \
                mock.patch.object(monitoring_views, 'mirror_event'):
            WanLinkGroupViewSet().partial_update(_request({'group_name': '主备-新'}), pk='g1')
        merged = saved.call_args.args[0]
        self.assertEqual(merged['group_name'], '主备-新')
        self.assertEqual(len(merged['members']), 2)
        self.assertEqual(merged['members'][1]['link_id'], 'l2')
        self.assertEqual(saved.call_args.args[2], 'g1')

    def test_partial_update_missing_group_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.list_wan_link_groups',
                    return_value=[],
                ):
            with self.assertRaises(NotFound):
                WanLinkGroupViewSet().partial_update(_request({'group_name': 'x'}), pk='missing')

    def test_invalid_mode_surfaces_as_400(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.upsert_wan_link_group',
                    side_effect=ValueError('mode must be primary_backup or load_balanced'),
                ):
            with self.assertRaises(ValidationError) as ctx:
                WanLinkGroupViewSet().create(_request({'group_name': 'x', 'mode': 'bogus'}))
        self.assertIn('primary_backup', str(ctx.exception.detail))


class WanReportTests(SimpleTestCase):
    def test_list_passes_type_and_limit(self):
        items = [{'id': 'r1', 'report_type': 'daily'}]
        with mock.patch(
            'netops.engine.services.wan_p1_service.list_wan_reports',
            return_value=items,
        ) as listed:
            response = WanReportViewSet().list(
                _request(method='GET', params={'report_type': 'daily', 'limit': '5'}),
            )
        self.assertEqual(response.data, {'items': items, 'total': 1})
        self.assertEqual(listed.call_args.kwargs['report_type'], 'daily')
        self.assertEqual(listed.call_args.kwargs['limit'], 5)

    def test_list_rejects_non_integer_limit(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            WanReportViewSet().list(_request(method='GET', params={'limit': 'abc'}))

    def test_retrieve_missing_report_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch(
            'netops.engine.services.wan_p1_service.get_wan_report',
            return_value=None,
        ):
            with self.assertRaises(NotFound):
                WanReportViewSet().retrieve(_request(method='GET'), pk='missing')

    def test_create_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(monitoring_views, '_require_permission') as required:
            required.side_effect = PermissionDenied('denied')
            with self.assertRaises(PermissionDenied):
                WanReportViewSet().create(_request({}))
        self.assertEqual(required.call_args.args[1], 'netops.wan.manage')

    def test_create_returns_201_and_mirrors_event(self):
        result = {
            'report_id': 'r1', 'report_type': 'weekly',
            'period_start': '2026-11-01T00:00:00', 'period_end': '2026-11-08T00:00:00',
        }
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.generate_wan_report',
                    return_value=result,
                ) as generated, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanReportViewSet().create(_request({
                'report_type': 'weekly',
                'period_start': '2026-11-01T00:00:00',
                'period_end': '2026-11-08T00:00:00',
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, result)
        self.assertEqual(generated.call_args.args[0], 'weekly')
        self.assertEqual(generated.call_args.args[3]['id'], 'tester')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.report.generate')

    def test_invalid_report_type_surfaces_as_400(self):
        from rest_framework.exceptions import ValidationError

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.generate_wan_report',
                    side_effect=ValueError('report_type must be daily, weekly or monthly'),
                ):
            with self.assertRaises(ValidationError) as ctx:
                WanReportViewSet().create(_request({'report_type': 'yearly'}))
        self.assertIn('daily', str(ctx.exception.detail))

    def test_exported_marks_report(self):
        result = {'id': 'r1', 'exported_by': 'tester'}
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.mark_wan_report_exported',
                    return_value=result,
                ) as marked, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = WanReportViewSet().exported(_request({}), pk='r1')
        self.assertEqual(response.data, result)
        self.assertEqual(marked.call_args.args[0], 'r1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.wan.report.export')

    def test_exported_missing_report_returns_404(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch(
                    'netops.engine.services.wan_p1_service.mark_wan_report_exported',
                    return_value=None,
                ):
            with self.assertRaises(NotFound):
                WanReportViewSet().exported(_request({}), pk='missing')
