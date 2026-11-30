"""Wave 8 运行报表的单元测试（不访问 nexora 数据库）。"""
import os

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.reporting import services
from netops.reporting.urls import router
from netops.reporting.views import ReportsViewSet


class ReportingRouteTests(SimpleTestCase):
    def test_wave8_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'reports'})

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_reporting')
        self.assertEqual(config.name, 'netops.reporting')

    def test_report_routes_are_reversible(self):
        self.assertEqual(reverse('netops-report-list'), '/api/netops/reports/')
        self.assertEqual(
            reverse('netops-report-dashboard'), '/api/netops/reports/dashboard/'
        )


class ReportingFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'reporting'])
    def test_wave8_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.report.view'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave8_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.report.view'))
        self.assertTrue(features.permission_enabled('netops.view'))

    def test_view_is_gated_by_reporting_module(self):
        self.assertEqual(ReportsViewSet.netops_module, 'reporting')
        self.assertEqual(
            ReportsViewSet.rbac_permissions['dashboard'], 'netops.report.view'
        )


class ReportingPayloadTests(SimpleTestCase):
    def test_range_is_validated_before_query(self):
        with self.assertRaisesMessage(ValueError, '时间范围仅支持 7d 或 30d'):
            services.get_reports_dashboard('90d')

    def test_default_range_is_7d(self):
        self.assertEqual(services.RANGE_DAYS, {'7d': 7, '30d': 30})

    def test_avg_minutes_skips_unparsable_rows(self):
        rows = [
            {'created_at': '2026-11-30T00:00:00+00:00', 'resolved_at': '2026-11-30T00:10:00+00:00'},
            {'created_at': 'bad', 'resolved_at': '2026-11-30T00:20:00+00:00'},
        ]
        self.assertEqual(services._avg_minutes(rows, 'created_at', 'resolved_at'), 10.0)
        self.assertEqual(services._avg_minutes([], 'created_at', 'resolved_at'), 0.0)