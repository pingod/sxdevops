"""Wave 5 作业中心与巡检的单元测试（不访问 nexora 数据库）。"""
import os
from datetime import datetime, timezone

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIRequestFactory

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.automation import services
from netops.automation.schedules import schedule_is_due
from netops.automation.urls import router
from netops.automation.views import InspectionViewSet, JobViewSet


class AutomationRouteTests(SimpleTestCase):
    def test_wave5_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'automation/jobs', 'automation/inspection'})

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_automation')
        self.assertEqual(config.name, 'netops.automation')

    def test_job_routes_are_reversible(self):
        self.assertEqual(reverse('netops-job-list'), '/api/netops/automation/jobs/')
        self.assertEqual(
            reverse('netops-job-cancel', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/jobs/job-1/cancel/',
        )
        self.assertEqual(
            reverse('netops-job-retry', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/jobs/job-1/retry/',
        )

    def test_inspection_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-inspection-run'), '/api/netops/automation/inspection/run/'
        )
        self.assertEqual(
            reverse('netops-inspection-schedules'),
            '/api/netops/automation/inspection/schedules/',
        )
        self.assertEqual(
            reverse(
                'netops-inspection-schedule-detail',
                kwargs={'schedule_id': 'schedule-1'},
            ),
            '/api/netops/automation/inspection/schedules/schedule-1/',
        )
        self.assertEqual(
            reverse(
                'netops-inspection-device-history',
                kwargs={'device_id': 'device-1'},
            ),
            '/api/netops/automation/inspection/devices/device-1/history/',
        )


class AutomationFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'automation'])
    def test_wave5_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.job.view'))
        self.assertTrue(features.permission_enabled('netops.job.manage'))
        self.assertTrue(features.permission_enabled('netops.inspection.view'))
        self.assertTrue(features.permission_enabled('netops.inspection.manage'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave5_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.job.view'))
        self.assertFalse(features.permission_enabled('netops.inspection.view'))
        self.assertTrue(features.permission_enabled('netops.view'))


class AutomationPermissionTests(SimpleTestCase):
    def _codes(self, view_class, action, method, path='/'):
        view = view_class()
        view.action = action
        view.request = APIRequestFactory().generic(method, path)
        permissions = view.get_permissions()
        return permissions[-1].required_permissions

    def test_job_read_requires_view(self):
        self.assertEqual(
            self._codes(JobViewSet, 'list', 'GET'),
            ('netops.job.view',),
        )

    def test_job_create_requires_manage(self):
        self.assertEqual(
            self._codes(JobViewSet, 'create', 'POST'),
            ('netops.job.manage',),
        )

    def test_inspection_run_requires_manage(self):
        self.assertEqual(
            self._codes(InspectionViewSet, 'run', 'POST'),
            ('netops.inspection.manage',),
        )

    def test_schedule_read_requires_view_but_write_requires_manage(self):
        self.assertEqual(
            self._codes(InspectionViewSet, 'schedules', 'GET'),
            ('netops.inspection.view',),
        )
        self.assertEqual(
            self._codes(InspectionViewSet, 'schedules', 'POST'),
            ('netops.inspection.manage',),
        )
        self.assertEqual(
            self._codes(InspectionViewSet, 'schedule_detail', 'DELETE'),
            ('netops.inspection.manage',),
        )

    def test_inspection_item_write_requires_manage(self):
        self.assertEqual(
            self._codes(InspectionViewSet, 'items', 'GET'),
            ('netops.inspection.view',),
        )
        self.assertEqual(
            self._codes(InspectionViewSet, 'items', 'POST'),
            ('netops.inspection.manage',),
        )
        self.assertEqual(
            self._codes(InspectionViewSet, 'item_detail', 'PATCH'),
            ('netops.inspection.manage',),
        )


class JobPayloadTests(SimpleTestCase):
    def test_normalize_targets_dedupes_and_accepts_dicts(self):
        targets = services.normalize_targets(
            ['d1', {'target_id': 'd2'}, {'device_id': 'd1'}, '', None]
        )
        self.assertEqual(targets, ['d1', 'd2'])

    def test_normalize_targets_requires_a_device(self):
        with self.assertRaisesMessage(ValueError, '请至少选择一台设备'):
            services.normalize_targets([])

    def test_build_scope_keeps_known_fields_only(self):
        scope = services.build_scope(
            {
                'site_concurrency': 0,
                'vendor_concurrency': 999,
                'cmdb_cli_only': True,
                'unknown': 1,
            },
            job_type='interface_collection',
        )
        self.assertEqual(
            scope, {'site_concurrency': 1, 'vendor_concurrency': 200, 'cmdb_cli_only': True}
        )
        self.assertNotIn('cmdb_cli_only', services.build_scope(
            {'cmdb_cli_only': True}, job_type='discovery'
        ))

    def test_unsupported_job_type_cannot_be_created_manually(self):
        with self.assertRaisesMessage(ValueError, '该作业类型不能手工创建'):
            services.create_job(
                job_type='credential_password_sync',
                task_name='x',
                targets=['d1'],
                created_by='tester',
            )

    def test_unknown_job_status_is_rejected_before_query(self):
        with self.assertRaisesMessage(ValueError, '未知作业状态'):
            services.list_jobs(status='paused')

    def test_check_items_accept_list_csv_and_json(self):
        self.assertEqual(
            services._normalize_check_items(['cpu', ' memory ', '']),
            ['cpu', 'memory'],
        )
        self.assertEqual(
            services._normalize_check_items('cpu,memory'),
            ['cpu', 'memory'],
        )
        self.assertEqual(
            services._normalize_check_items('["cpu"]'),
            ['cpu'],
        )


class ScheduleDueTests(SimpleTestCase):
    def test_cron_schedule_is_due_after_previous_window(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)  # 北京 11:00
        schedule = {
            'id': 's1',
            'cron_expr': '0 10 * * *',
            'last_run_at': '2026-11-30T09:00:00+08:00',  # 北京 09:00
        }
        self.assertTrue(schedule_is_due(schedule, now))

    def test_cron_schedule_is_not_due_after_recent_run(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        schedule = {
            'id': 's1',
            'cron_expr': '0 10 * * *',
            'last_run_at': '2026-11-30T10:30:00+08:00',
        }
        self.assertFalse(schedule_is_due(schedule, now))

    def test_invalid_cron_is_not_due(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        self.assertFalse(schedule_is_due(
            {'id': 's1', 'cron_expr': 'not a cron'}, now
        ))

    def test_once_schedule_runs_after_scheduled_at(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        schedule = {
            'id': 's2',
            'scheduled_at': '2026-11-30T10:30:00',  # 无时区按北京时间
        }
        self.assertTrue(schedule_is_due(schedule, now))
        schedule['last_run_at'] = '2026-11-30T10:31:00+08:00'
        self.assertFalse(schedule_is_due(schedule, now))