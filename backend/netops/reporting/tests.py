"""Wave 8 运行报表的单元测试（不访问 nexora 数据库）。"""
import json
import os
from datetime import datetime

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.reporting import exports, services, subscriptions
from netops.reporting.urls import router
from netops.reporting.views import ReportSubscriptionViewSet, ReportsViewSet


class ReportingRouteTests(SimpleTestCase):
    def test_wave8_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'reports', 'report-subscriptions'})

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_reporting')
        self.assertEqual(config.name, 'netops.reporting')

    def test_report_routes_are_reversible(self):
        self.assertEqual(reverse('netops-report-list'), '/api/netops/reports/')
        self.assertEqual(
            reverse('netops-report-dashboard'), '/api/netops/reports/dashboard/'
        )
        self.assertEqual(
            reverse('netops-report-export'), '/api/netops/reports/export/'
        )
        self.assertEqual(
            reverse('netops-report-subscription-list'),
            '/api/netops/report-subscriptions/',
        )
        self.assertEqual(
            reverse('netops-report-subscription-runs', kwargs={'pk': 'rsub_1'}),
            '/api/netops/report-subscriptions/rsub_1/runs/',
        )
        self.assertEqual(
            reverse('netops-report-subscription-run', kwargs={'pk': 'rsub_1'}),
            '/api/netops/report-subscriptions/rsub_1/run/',
        )
        self.assertEqual(
            reverse(
                'netops-report-subscription-retry',
                kwargs={'pk': 'rsub_1', 'run_id': 'rrun_1'},
            ),
            '/api/netops/report-subscriptions/rsub_1/runs/rrun_1/retry/',
        )
        self.assertEqual(
            reverse('netops-report-subscription-recipients'),
            '/api/netops/report-subscriptions/recipients/',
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
        self.assertEqual(
            ReportsViewSet.rbac_permissions['export'], 'netops.report.view'
        )
        self.assertEqual(
            ReportSubscriptionViewSet.rbac_permissions['create'],
            'netops.report.manage',
        )
        self.assertEqual(
            ReportSubscriptionViewSet.rbac_permissions['retry'],
            'netops.report.manage',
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


class ReportingExportTests(SimpleTestCase):
    def _dashboard(self):
        return {
            'range': '7d',
            'sla_availability': 99.9,
            'avg_mttr_minutes': 12.3,
            'avg_mtta_minutes': 4.5,
            'incident_trend': [
                {'date': '2026-11-30', 'incidents': 2, 'mttr': 10.0},
            ],
            'top_alerting': [
                {'name': '=EVIL()', 'ip': '192.0.2.1', 'alerts': 3, 'owner': 'ops'},
            ],
            'top_consumers': [
                {'name': 'r1', 'ip': '192.0.2.2', 'metric': 'CPU', 'value': 80.5, 'unit': '%'},
            ],
        }

    def test_csv_has_bom_and_escapes_formula_cells(self):
        content = exports.render_report(self._dashboard(), 'csv')
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        text = content.decode('utf-8-sig')
        self.assertIn('运行报表', text)
        self.assertIn('99.900%', text)
        self.assertIn("'=EVIL()", text)

    def test_html_escapes_cell_content(self):
        content = exports.render_report(self._dashboard(), 'html').decode('utf-8')
        self.assertIn('<meta charset="utf-8">', content)
        self.assertIn('&lt;script&gt;', exports.render_report(
            {**self._dashboard(), 'top_consumers': [
                {'name': '<script>', 'ip': '', 'metric': 'CPU', 'value': 1, 'unit': '%'},
            ]}, 'html',
        ).decode('utf-8'))

    def test_json_is_utf8_and_keeps_structure(self):
        payload = json.loads(exports.render_report(self._dashboard(), 'json'))
        self.assertEqual(payload['range'], '7d')
        self.assertEqual(payload['incident_trend'][0]['incidents'], 2)
        self.assertIn('generated_at', payload)

    def test_format_and_range_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'csv、html 或 json'):
            exports.normalize_format('pdf')
        with self.assertRaisesMessage(ValueError, '7d 或 30d'):
            exports.normalize_range('90d')

    def test_summary_message_contains_metrics_and_object(self):
        text = exports.summary_message(
            self._dashboard(), subscription_name='每周报表', object_key='reports/a.csv',
        )
        self.assertIn('订阅：每周报表', text)
        self.assertIn('SLA 可用率：99.900%', text)
        self.assertIn('报表文件：reports/a.csv', text)


class ReportScheduleTests(SimpleTestCase):
    def _subscription(self, **overrides):
        payload = {
            'enabled': True,
            'cadence': 'daily',
            'schedule_hour': 9,
            'schedule_minute': 0,
            'weekday': 2,
        }
        payload.update(overrides)
        return payload

    def test_daily_subscription_is_due_only_after_scheduled_time(self):
        self.assertIsNone(
            subscriptions.scheduled_for(self._subscription(), datetime(2026, 12, 1, 8, 59))
        )
        moment = subscriptions.scheduled_for(
            self._subscription(), datetime(2026, 12, 1, 10, 30)
        )
        self.assertEqual(moment, datetime(2026, 12, 1, 9, 0))

    def test_weekly_subscription_respects_weekday(self):
        # 2026-12-01 是周二。
        self.assertIsNone(
            subscriptions.scheduled_for(
                self._subscription(cadence='weekly', weekday=1),
                datetime(2026, 12, 1, 10, 0),
            )
        )
        moment = subscriptions.scheduled_for(
            self._subscription(cadence='weekly', weekday=2),
            datetime(2026, 12, 1, 10, 0),
        )
        self.assertEqual(moment, datetime(2026, 12, 1, 9, 0))

    def test_disabled_subscription_never_schedules(self):
        self.assertIsNone(
            subscriptions.scheduled_for(
                self._subscription(enabled=False), datetime(2026, 12, 1, 10, 0),
            )
        )
