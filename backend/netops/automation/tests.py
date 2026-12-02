"""Wave 5 作业中心与巡检的单元测试（不访问 nexora 数据库）。"""
import json
import os
import tempfile
from datetime import datetime, timezone
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.automation import (
    execution_history,
    inspection_rules,
    inspection_trends,
    job_monitor,
    job_runner,
    playbook_runs,
    playbooks,
    scheduled_jobs,
    script_exec,
    scripts,
    services,
)
from netops.automation.schedules import schedule_is_due
from netops.automation.urls import router
from netops.automation.views import (
    InspectionViewSet,
    JobViewSet,
    PlaybookExecutionViewSet,
    PlaybookVersionViewSet,
    PlaybookViewSet,
    ScheduledJobViewSet,
    ScriptViewSet,
)


class AutomationRouteTests(SimpleTestCase):
    def test_wave5_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'automation/jobs',
                'automation/inspection',
                'automation/scripts',
                'automation/playbooks',
                'automation/playbook-versions',
                'automation/playbook-executions',
                'automation/schedules',
            },
        )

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
        self.assertEqual(
            reverse('netops-job-queue', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/jobs/job-1/queue/',
        )
        self.assertEqual(
            reverse('netops-job-logs', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/jobs/job-1/logs/',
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
        self.assertEqual(
            reverse('netops-inspection-rules'),
            '/api/netops/automation/inspection/rules/',
        )
        self.assertEqual(
            reverse('netops-inspection-rule-detail', kwargs={'rule_id': 'rule-1'}),
            '/api/netops/automation/inspection/rules/rule-1/',
        )
        self.assertEqual(
            reverse('netops-inspection-execution-history'),
            '/api/netops/automation/inspection/execution-history/',
        )
        self.assertEqual(
            reverse('netops-inspection-execution-summary'),
            '/api/netops/automation/inspection/execution-summary/',
        )

    def test_script_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-script-list'), '/api/netops/automation/scripts/'
        )
        self.assertEqual(
            reverse('netops-script-summary'),
            '/api/netops/automation/scripts/summary/',
        )
        self.assertEqual(
            reverse('netops-script-validate'),
            '/api/netops/automation/scripts/validate/',
        )
        self.assertEqual(
            reverse('netops-script-approvers'),
            '/api/netops/automation/scripts/approvers/',
        )
        self.assertEqual(
            reverse('netops-script-review', kwargs={'pk': 'script-1'}),
            '/api/netops/automation/scripts/script-1/review/',
        )

    def test_playbook_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-playbook-list'), '/api/netops/automation/playbooks/'
        )
        self.assertEqual(
            reverse('netops-playbook-platforms'),
            '/api/netops/automation/playbooks/platforms/',
        )
        self.assertEqual(
            reverse('netops-playbook-scenarios'),
            '/api/netops/automation/playbooks/scenarios/',
        )
        self.assertEqual(
            reverse('netops-playbook-versions', kwargs={'pk': 'demo'}),
            '/api/netops/automation/playbooks/demo/versions/',
        )
        self.assertEqual(
            reverse('netops-playbook-rollback', kwargs={'pk': 'demo'}),
            '/api/netops/automation/playbooks/demo/rollback/',
        )
        self.assertEqual(
            reverse('netops-playbook-version-detail', kwargs={'pk': 'v1'}),
            '/api/netops/automation/playbook-versions/v1/',
        )
        self.assertEqual(
            reverse('netops-playbook-version-validate', kwargs={'pk': 'v1'}),
            '/api/netops/automation/playbook-versions/v1/validate/',
        )
        self.assertEqual(
            reverse('netops-playbook-version-publish', kwargs={'pk': 'v1'}),
            '/api/netops/automation/playbook-versions/v1/publish/',
        )

    def test_playbook_execution_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-playbook-execution-list'),
            '/api/netops/automation/playbook-executions/',
        )
        execution_id = '4d8f4d8f-1111-4222-8333-944455556666'
        self.assertEqual(
            reverse(
                'netops-playbook-execution-detail',
                kwargs={'pk': execution_id},
            ),
            f'/api/netops/automation/playbook-executions/{execution_id}/',
        )
        self.assertEqual(
            reverse(
                'netops-playbook-execution-cancel',
                kwargs={'pk': execution_id},
            ),
            f'/api/netops/automation/playbook-executions/{execution_id}/cancel/',
        )
        self.assertEqual(
            reverse(
                'netops-playbook-execution-approvals',
                kwargs={'pk': execution_id},
            ),
            f'/api/netops/automation/playbook-executions/{execution_id}/approvals/',
        )
        approval_id = '9a7b6c5d-1111-4222-8333-944455556666'
        self.assertEqual(
            reverse(
                'netops-playbook-execution-approve',
                kwargs={'pk': execution_id, 'approval_id': approval_id},
            ),
            f'/api/netops/automation/playbook-executions/{execution_id}'
            f'/approvals/{approval_id}/approve/',
        )
        self.assertEqual(
            reverse(
                'netops-playbook-execution-reject',
                kwargs={'pk': execution_id, 'approval_id': approval_id},
            ),
            f'/api/netops/automation/playbook-executions/{execution_id}'
            f'/approvals/{approval_id}/reject/',
        )

    def test_schedule_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-schedule-list'), '/api/netops/automation/schedules/'
        )
        self.assertEqual(
            reverse('netops-schedule-cron-preview'),
            '/api/netops/automation/schedules/cron-preview/',
        )
        self.assertEqual(
            reverse('netops-schedule-future'),
            '/api/netops/automation/schedules/future/',
        )
        self.assertEqual(
            reverse('netops-schedule-approvers'),
            '/api/netops/automation/schedules/approvers/',
        )
        self.assertEqual(
            reverse('netops-schedule-approval-request'),
            '/api/netops/automation/schedules/approval-request/',
        )
        self.assertEqual(
            reverse('netops-schedule-approval-verify'),
            '/api/netops/automation/schedules/approval-verify/',
        )
        self.assertEqual(
            reverse('netops-schedule-runs', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/schedules/job-1/runs/',
        )
        self.assertEqual(
            reverse(
                'netops-schedule-resolve-run',
                kwargs={'pk': 'job-1', 'run_id': 'run-1'},
            ),
            '/api/netops/automation/schedules/job-1/runs/run-1/resolve/',
        )
        self.assertEqual(
            reverse('netops-schedule-toggle', kwargs={'pk': 'job-1'}),
            '/api/netops/automation/schedules/job-1/toggle/',
        )


class AutomationFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'automation'])
    def test_wave5_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.job.view'))
        self.assertTrue(features.permission_enabled('netops.job.manage'))
        self.assertTrue(features.permission_enabled('netops.inspection.view'))
        self.assertTrue(features.permission_enabled('netops.inspection.manage'))
        self.assertTrue(features.permission_enabled('netops.script.view'))
        self.assertTrue(features.permission_enabled('netops.script.manage'))
        self.assertTrue(features.permission_enabled('netops.script.approve'))
        self.assertTrue(features.permission_enabled('netops.playbook.view'))
        self.assertTrue(features.permission_enabled('netops.playbook.manage'))
        self.assertTrue(features.permission_enabled('netops.playbook.approve'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave5_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.job.view'))
        self.assertFalse(features.permission_enabled('netops.inspection.view'))
        self.assertFalse(features.permission_enabled('netops.script.view'))
        self.assertFalse(features.permission_enabled('netops.script.manage'))
        self.assertFalse(features.permission_enabled('netops.playbook.view'))
        self.assertTrue(features.permission_enabled('netops.view'))


class AutomationPermissionTests(SimpleTestCase):
    def test_inspection_rules_read_requires_view(self):
        self.assertEqual(
            self._codes(InspectionViewSet, 'rules', 'GET'),
            ('netops.inspection.view',),
        )
        self.assertEqual(
            self._codes(InspectionViewSet, 'rule_detail', 'GET'),
            ('netops.inspection.view',),
        )

    def test_inspection_rules_write_requires_manage(self):
        self.assertEqual(
            self._codes(InspectionViewSet, 'rules', 'POST'),
            ('netops.inspection.manage',),
        )
        for method in ('PUT', 'PATCH', 'DELETE'):
            self.assertEqual(
                self._codes(InspectionViewSet, 'rule_detail', method),
                ('netops.inspection.manage',),
            )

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

    def test_job_monitor_requires_view(self):
        self.assertEqual(
            self._codes(JobViewSet, 'queue', 'GET'),
            ('netops.job.view',),
        )
        self.assertEqual(
            self._codes(JobViewSet, 'logs', 'GET'),
            ('netops.job.view',),
        )

    def test_execution_history_reads_require_inspection_view(self):
        for action_name in ('execution_history', 'execution_summary'):
            self.assertEqual(
                self._codes(InspectionViewSet, action_name, 'GET'),
                ('netops.inspection.view',),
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

    def test_script_permissions_follow_workflow_roles(self):
        self.assertEqual(
            self._codes(ScriptViewSet, 'list', 'GET'),
            ('netops.script.view',),
        )
        self.assertEqual(
            self._codes(ScriptViewSet, 'validate', 'POST'),
            ('netops.script.manage',),
        )
        self.assertEqual(
            self._codes(ScriptViewSet, 'create', 'POST'),
            ('netops.script.manage',),
        )
        self.assertEqual(
            self._codes(ScriptViewSet, 'destroy', 'DELETE'),
            ('netops.script.manage',),
        )
        self.assertEqual(
            self._codes(ScriptViewSet, 'review', 'POST'),
            ('netops.script.approve',),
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


    def test_playbook_permissions_separate_authoring_and_publishing(self):
        self.assertEqual(
            self._codes(PlaybookViewSet, 'list', 'GET'),
            ('netops.playbook.view',),
        )
        self.assertEqual(
            self._codes(PlaybookViewSet, 'rollback', 'POST'),
            ('netops.playbook.approve',),
        )
        self.assertEqual(
            self._codes(PlaybookVersionViewSet, 'retrieve', 'GET'),
            ('netops.playbook.view',),
        )
        self.assertEqual(
            self._codes(PlaybookVersionViewSet, 'validate', 'POST'),
            ('netops.playbook.manage',),
        )
        self.assertEqual(
            self._codes(PlaybookVersionViewSet, 'submit', 'POST'),
            ('netops.playbook.manage',),
        )
        self.assertEqual(
            self._codes(PlaybookVersionViewSet, 'approve', 'POST'),
            ('netops.playbook.approve',),
        )

    def test_playbook_execution_requires_execute_permission(self):
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'list', 'GET'),
            ('netops.playbook.view',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'retrieve', 'GET'),
            ('netops.playbook.view',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'create', 'POST'),
            ('netops.playbook.execute',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'cancel', 'POST'),
            ('netops.playbook.execute',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'approvals', 'GET'),
            ('netops.playbook.view',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'approve', 'POST'),
            ('netops.playbook.approve',),
        )
        self.assertEqual(
            self._codes(PlaybookExecutionViewSet, 'reject', 'POST'),
            ('netops.playbook.approve',),
        )

    def test_schedule_permissions_separate_read_and_manage(self):
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'list', 'GET'),
            ('netops.job.view',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'runs', 'GET'),
            ('netops.job.view',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'cron_preview', 'GET'),
            ('netops.job.view',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'approval_request', 'POST'),
            ('netops.job.manage',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'create', 'POST'),
            ('netops.job.manage',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'destroy', 'DELETE'),
            ('netops.job.manage',),
        )
        self.assertEqual(
            self._codes(ScheduledJobViewSet, 'resolve_run', 'POST'),
            ('netops.job.manage',),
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

class ScriptValidationTests(SimpleTestCase):
    def test_risk_scan_flags_high_risk_commands(self):
        result = scripts.scan_risks('#!/bin/bash\nrm -rf /tmp/data\n')
        self.assertEqual(result['risk_level'], 'high')
        self.assertIn('强制递归删除文件 (rm -rf)', result['risk_findings'])

    def test_risk_scan_ignores_comment_lines(self):
        result = scripts.scan_risks('#!/bin/bash\n# rm -rf /tmp/data\necho ok\n')
        self.assertEqual(result['risk_level'], 'low')
        self.assertEqual(result['risk_findings'], [])

    def test_risk_scan_flags_medium_risk_service_restart(self):
        result = scripts.scan_risks('systemctl restart nginx\n')
        self.assertEqual(result['risk_level'], 'medium')

    def test_python_syntax_error_is_reported(self):
        errors, _warnings = scripts.validate_syntax('def broken(:\n    pass\n', 'python')
        self.assertTrue(errors)
        self.assertIn('Python 语法错误', errors[0])

    def test_shell_unclosed_if_is_reported(self):
        errors, warnings = scripts.validate_syntax('if [ -f /tmp/x ]; then\n  echo ok\n', 'shell')
        self.assertTrue(any('fi' in error for error in errors))
        self.assertIn('建议在首行添加 Shebang', ' '.join(warnings))

    def test_empty_cli_script_is_rejected(self):
        errors, _warnings = scripts.validate_syntax('# only comment\n', 'cli')
        self.assertEqual(errors, ['CLI 命令集至少需要包含一条可执行命令'])

    def test_output_contract_validates_json_and_keywords(self):
        result = scripts.validate_output(
            '{"status": "ok"}',
            {'format': 'json', 'must_contain': ['status']},
        )
        self.assertTrue(result['passed'])
        failed = scripts.validate_output('not json', {'format': 'json'})
        self.assertFalse(failed['passed'])

    def test_validate_script_combines_syntax_and_risk(self):
        payload = scripts.validate_script({
            'content': '#!/bin/bash\necho ok\n',
            'script_type': 'shell',
        })
        self.assertTrue(payload['valid'])
        self.assertEqual(payload['risk_level'], 'low')
        self.assertIsNone(payload['output_validation'])

    def test_unknown_script_type_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '未知脚本类型'):
            scripts.validate_script({'content': 'echo 1', 'script_type': 'ruby'})

    def test_list_rejects_unknown_status_before_query(self):
        with self.assertRaisesMessage(ValueError, '未知脚本状态'):
            scripts.list_scripts(status='archived')

    def test_create_requires_stable_identity(self):
        with self.assertRaisesMessage(PermissionError, '稳定的用户身份'):
            scripts.create_script({'id': 'demo', 'name': 'demo'}, actor={})

    def test_create_rejects_invalid_identifier(self):
        with self.assertRaisesMessage(ValueError, '仅支持英文、数字、下划线和短横线'):
            scripts.create_script(
                {'id': 'bad id!', 'name': 'demo'},
                actor={'id': 'sx-tester', 'username': 'tester'},
            )

    def test_create_rejects_direct_release(self):
        with self.assertRaisesMessage(ValueError, '必须先保存草稿或提交独立审批'):
            scripts.create_script(
                {'id': 'demo_script', 'name': 'demo', 'status': 'released'},
                actor={'id': 'sx-tester', 'username': 'tester'},
            )


class PlaybookDefinitionTests(SimpleTestCase):
    def test_platform_catalog_is_exposed(self):
        payload = playbooks.list_platforms()
        ids = {item['id'] for item in payload['items']}
        self.assertIn('cisco_ios', ids)
        self.assertIn('huawei_vrp', ids)

    def test_create_version_requires_definition(self):
        with self.assertRaisesMessage(ValueError, '请提供 Playbook 定义'):
            playbooks.create_version('demo', {'name': 'v1'}, user={'role': 'Administrator'})

    def test_create_version_rejects_invalid_json_definition(self):
        with self.assertRaisesMessage(ValueError, '不是合法 JSON'):
            playbooks.create_version(
                'demo',
                {'name': 'v1', 'definition': '{not json'},
                user={'role': 'Administrator'},
            )

    def test_custom_scenario_requires_name(self):
        with self.assertRaisesMessage(ValueError, '场景名称不能为空'):
            playbooks.create_custom_scenario({}, user={'role': 'Administrator'})

    def test_custom_scenario_requires_platforms(self):
        with self.assertRaisesMessage(ValueError, '至少需要选择一个支持的平台'):
            playbooks.create_custom_scenario(
                {'name': 'demo'}, user={'role': 'Administrator'}
            )

    def test_custom_scenario_cannot_shadow_builtin_template(self):
        with self.assertRaisesMessage(FileExistsError, '内置模板冲突'):
            playbooks.create_custom_scenario(
                {
                    'id': 'domestic-readonly-inspection',
                    'name': 'demo',
                    'supported_platforms': ['huawei_vrp'],
                    'platform_phases': {'huawei_vrp': {}},
                },
                user={'role': 'Administrator'},
            )


class PlaybookExecutionValidationTests(SimpleTestCase):
    def test_device_targets_are_deduped_and_limited(self):
        self.assertEqual(
            playbook_runs.normalize_device_ids(['d1', 'd2']),
            ['d1', 'd2'],
        )
        with self.assertRaisesMessage(ValueError, '不能重复'):
            playbook_runs.normalize_device_ids(['d1', 'd1'])
        with self.assertRaises(ValueError):
            playbook_runs.normalize_device_ids([])
        with self.assertRaises(ValueError):
            playbook_runs.normalize_device_ids([''] + [f'd{i}' for i in range(3)])

    def test_variables_accept_json_object_only(self):
        self.assertEqual(
            playbook_runs.normalize_variables('{"vlan": 100}'),
            {'vlan': '100'},
        )
        self.assertEqual(playbook_runs.normalize_variables(None), {})
        with self.assertRaises(ValueError):
            playbook_runs.normalize_variables('[1, 2]')
        with self.assertRaises(ValueError):
            playbook_runs.normalize_variables('{bad json}')

    def test_concurrency_and_dry_run_bounds(self):
        self.assertEqual(playbook_runs.normalize_concurrency(None), 1)
        self.assertEqual(playbook_runs.normalize_concurrency('5'), 5)
        with self.assertRaises(ValueError):
            playbook_runs.normalize_concurrency(0)
        with self.assertRaises(ValueError):
            playbook_runs.normalize_concurrency(
                playbook_runs.MAX_EXECUTION_CONCURRENCY + 1
            )
        self.assertTrue(playbook_runs.normalize_dry_run('true'))
        self.assertFalse(playbook_runs.normalize_dry_run(None))
        with self.assertRaises(ValueError):
            playbook_runs.normalize_dry_run('maybe')

    def test_phases_are_extracted_from_version_definition(self):
        phases = playbook_runs.extract_phases({
            'name': 'demo',
            'phases': {'pre_check': ['show clock'], 'execute': []},
        })
        self.assertEqual(phases['pre_check'], ['show clock'])

    def test_phases_reject_missing_or_unsupported_definitions(self):
        with self.assertRaises(ValueError):
            playbook_runs.extract_phases({'name': 'empty'})

    def test_phases_accept_approval_steps(self):
        from netops.engine.playbook_scenarios import extract_approval_steps

        phases = playbook_runs.validate_phases({
            'execute': [
                {
                    'type': 'approval',
                    'title': '变更窗口确认',
                    'message': '确认业务方已收到变更通知',
                },
                {'action_code': 'show_version'},
            ],
        })
        steps = extract_approval_steps(phases)
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]['step_path'], 'phases.execute[0]')
        self.assertEqual(steps[0]['title'], '变更窗口确认')
        self.assertEqual(steps[0]['required_role'], 'Administrator')

    def test_phases_reject_unknown_approval_role(self):
        with self.assertRaises(ValueError):
            playbook_runs.validate_phases({
                'execute': [{
                    'type': 'approval',
                    'title': '窗口确认',
                    'message': '确认',
                    'required_role': 'Operator',
                }],
            })

    def test_awaiting_approval_is_cancellable_and_labelled(self):
        self.assertIn('awaiting_approval', playbook_runs.CANCELLABLE_STATUSES)
        self.assertIn('awaiting_approval', playbook_runs.EXECUTION_STATUSES)
        self.assertIn('approval_rejected', playbook_runs.EXECUTION_STATUSES)
        self.assertEqual(
            playbook_runs.STATUS_LABELS['awaiting_approval'], '等待审批'
        )
        self.assertEqual(
            playbook_runs.STATUS_LABELS['approval_rejected'], '审批驳回'
        )

    def test_split_phase_steps_separates_commands_actions_notifications(self):
        commands, actions, notifications = playbook_runs.split_phase_steps(
            [
                'show clock',
                {'action_code': 'get_transceivers'},
                {'type': 'notification', 'title': '开始', 'severity': 'info'},
                {'type': 'branch', 'condition': {}, 'then': [], 'else': []},
            ],
            variables={},
            device={'hostname': 'sw1'},
        )
        self.assertEqual(commands, ['show clock'])
        self.assertEqual([item['action_code'] for item in actions], ['get_transceivers'])
        self.assertEqual([item['title'] for item in notifications], ['开始'])

    def test_config_mode_detection(self):
        self.assertFalse(playbook_runs._needs_config_mode(['show version', 'display clock']))
        self.assertTrue(playbook_runs._needs_config_mode(['interface Vlan100']))
        self.assertFalse(playbook_runs._needs_config_mode([]))

    def test_change_order_target_devices_accept_legacy_shapes(self):
        self.assertEqual(
            playbook_runs._change_order_device_ids('["d1", "d2"]'),
            ['d1', 'd2'],
        )
        self.assertEqual(
            playbook_runs._change_order_device_ids([
                {'id': 'd1'}, {'device_id': 'd2'}, {'hostname': 'ignored'},
            ]),
            ['d1', 'd2'],
        )
        self.assertEqual(playbook_runs._change_order_device_ids('{bad json}'), [])
        self.assertEqual(playbook_runs._change_order_device_ids(None), [])


class ScheduledJobPayloadTests(SimpleTestCase):
    """定时作业入参校验：纯函数，不访问 nexora 数据库。"""

    def test_cron_preview_returns_next_occurrences(self):
        payload = scheduled_jobs.cron_preview('0 2 * * *', 3)
        self.assertEqual(len(payload['occurrences']), 3)
        self.assertEqual(payload['timezone'], 'Asia/Shanghai')

    def test_cron_preview_rejects_invalid_expression(self):
        with self.assertRaisesMessage(ValueError, '5 个字段'):
            scheduled_jobs.cron_preview('0 2 * *')
        with self.assertRaisesMessage(ValueError, 'Cron 表达式无效'):
            scheduled_jobs.cron_preview('abc def ghi jkl mno')

    def test_source_from_payload_normalizes_scope(self):
        source = scheduled_jobs._source_from_payload(
            {'name': 'daily', 'action_type': 'backup', 'device_scope': 'site', 'device_filter': 'BJ'},
            'CREATE',
        )
        self.assertEqual(source['scope'], {'type': 'site', 'filter': 'BJ'})
        self.assertEqual(source['action'], 'backup')
        self.assertTrue(source['enabled'])

    def test_command_job_requires_command_or_script(self):
        manifest = {
            'job_type': 'cron',
            'action': 'command',
            'commands': '',
            'script_id': '',
            'is_config': 0,
            'use_admin_creds': 0,
            'cron_expr': '0 2 * * *',
        }
        with self.assertRaisesMessage(ValueError, '需要命令或脚本'):
            scheduled_jobs._validate_job_fields(manifest, {'id': 'u1', 'role': 'Administrator'})

    def test_config_change_requires_reason(self):
        manifest = {
            'job_type': 'cron',
            'action': 'command',
            'commands': 'interface Gi0/1',
            'script_id': '',
            'is_config': 1,
            'config_reason': '',
            'use_admin_creds': 0,
            'cron_expr': '0 2 * * *',
        }
        with self.assertRaisesMessage(ValueError, '必须填写变更原因'):
            scheduled_jobs._validate_job_fields(manifest, {'id': 'u1', 'role': 'Administrator'})

    def test_management_credentials_require_engine_grant(self):
        manifest = {
            'job_type': 'cron',
            'action': 'backup',
            'commands': '',
            'script_id': '',
            'is_config': 0,
            'use_admin_creds': 1,
            'tenant_id': 'tenant-default',
            'cron_expr': '0 2 * * *',
        }
        with self.assertRaisesMessage(PermissionError, '管理凭据'):
            scheduled_jobs._validate_job_fields(manifest, {'id': 'u1', 'role': 'Viewer'})

    def test_system_owned_actions_are_rejected(self):
        for action in ('nsot', 'arp_sweep'):
            with self.subTest(action=action):
                manifest = {
                    'job_type': 'cron',
                    'action': action,
                    'commands': '',
                    'script_id': '',
                    'is_config': 0,
                    'use_admin_creds': 0,
                    'cron_expr': '0 2 * * *',
                }
                with self.assertRaisesMessage(ValueError, '系统内置采集'):
                    scheduled_jobs._validate_job_fields(
                        manifest, {'id': 'u1', 'role': 'Administrator'}
                    )

    def test_change_order_link_is_checked_against_tenant(self):
        grant = {
            'ticket_source_type': 'incident',
            'ticket_id': 'INC-1',
            'change_order_id': 'CO-1',
        }
        user = {'id': 'u1', 'role': 'Operator', 'tenant_id': 'tenant-a'}
        with mock.patch(
            'netops.engine.services.incident_ticket_service.get_ticket_detail'
        ) as ticket_detail, mock.patch(
            'netops.engine.services.change_order_service.get_change_order',
            return_value={'id': 'CO-1', 'tenant_id': 'tenant-a'},
        ), mock.patch.object(scheduled_jobs, '_tenant', return_value='tenant-a'):
            scheduled_jobs._assert_ticket_access(object(), grant, user)
        ticket_detail.assert_called_once()

    def test_change_order_link_rejects_foreign_tenant(self):
        grant = {
            'ticket_source_type': 'incident',
            'ticket_id': 'INC-1',
            'change_order_id': 'CO-1',
        }
        user = {'id': 'u1', 'role': 'Operator', 'tenant_id': 'tenant-a'}
        with mock.patch(
            'netops.engine.services.incident_ticket_service.get_ticket_detail'
        ), mock.patch(
            'netops.engine.services.change_order_service.get_change_order',
            return_value={'id': 'CO-1', 'tenant_id': 'tenant-b'},
        ), mock.patch.object(scheduled_jobs, '_tenant', return_value='tenant-a'):
            with self.assertRaisesMessage(PermissionError, '租户'):
                scheduled_jobs._assert_ticket_access(object(), grant, user)

    def test_parse_moment_accepts_utc_and_naive(self):
        aware = scheduled_jobs._parse_moment('2026-01-01T00:00:00Z')
        self.assertEqual(aware.tzinfo, timezone.utc)
        naive = scheduled_jobs._parse_moment('2026-01-01T08:00:00')
        self.assertEqual(str(naive.tzinfo), 'Asia/Shanghai')
        self.assertIsNone(scheduled_jobs._parse_moment('not-a-time'))


class JobMonitorPayloadTests(SimpleTestCase):
    def _job(self):
        return {
            'id': 'job-1',
            'status': 'running',
            'progress': 25,
            'concurrency_limit': 2,
            'retry_limit': 0,
            'total_targets': 4,
            'scope_json': '{"site_concurrency": 1, "vendor_concurrency": 2}',
            'target_status_counts': {'running': 1, 'queued': 3},
            'targets': [
                {
                    'id': 't1', 'target_id': 'dev1', 'status': 'running',
                    'attempt_count': 1, 'started_at': '2026-01-01T00:00:00Z',
                    'site_id': 'site-a', 'vendor': 'cisco',
                    'target_hostname': 'sw1', 'target_ip': '10.0.0.1',
                },
                {'id': 't2', 'target_id': 'dev2', 'status': 'queued',
                 'site_id': 'site-a', 'vendor': 'cisco'},
                {'id': 't3', 'target_id': 'dev3', 'status': 'queued',
                 'site_id': 'site-b', 'vendor': 'huawei'},
                {'id': 't4', 'target_id': 'dev4', 'status': 'queued',
                 'site_id': 'site-b', 'vendor': 'huawei'},
            ],
        }

    def test_queue_snapshot_reports_capacity_and_block_reasons(self):
        snapshot = job_monitor.build_queue_snapshot(
            self._job(),
            site_running={'site-a': 1, 'site-b': 0},
            vendor_running={'cisco': 1, 'huawei': 0},
            device_conflicts={'dev4'},
        )
        self.assertEqual(snapshot['slots'], {'job': 2, 'running': 1, 'available': 1})
        self.assertEqual(snapshot['limits'], {'site': 1, 'vendor': 2})
        self.assertEqual(len(snapshot['running']), 1)
        self.assertEqual(snapshot['running'][0]['target_hostname'], 'sw1')
        self.assertEqual(snapshot['queued']['total'], 3)
        self.assertEqual(snapshot['queued']['blocked_device'], 1)
        self.assertEqual(snapshot['queued']['blocked_site'], 1)
        self.assertEqual(snapshot['queued']['blocked_vendor'], 0)
        self.assertEqual(snapshot['queued']['eligible'], 1)
        self.assertEqual(snapshot['queued']['dispatchable'], 1)
        sites = {item['site_id']: item for item in snapshot['sites']}
        self.assertTrue(sites['site-a']['blocked'])
        self.assertFalse(sites['site-b']['blocked'])

    def test_queue_snapshot_derives_counts_without_status_map(self):
        job = self._job()
        job.pop('target_status_counts')
        snapshot = job_monitor.build_queue_snapshot(job)
        self.assertEqual(snapshot['counts'], {'running': 1, 'queued': 3})
        self.assertEqual(snapshot['total'], 4)

    def test_log_entries_drop_empty_and_fall_back_level(self):
        entries = job_monitor.build_log_entries('job-1', [
            {'target_row_id': 't1', 'target_id': 'dev1', 'message': ' 开始 ',
             'level': 'BOGUS', 'stream': 'weird'},
            {'target_id': 'dev1', 'message': '   '},
            {'message': 'x' * 5000},
            'not-a-dict',
        ], now='2026-01-01T00:00:00+00:00')
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]['level'], 'info')
        self.assertEqual(entries[0]['stream'], 'stdout')
        self.assertEqual(entries[0]['message'], '开始')
        self.assertEqual(entries[0]['created_at'], '2026-01-01T00:00:00+00:00')
        self.assertEqual(len(entries[1]['message']), 4000)
        self.assertNotEqual(entries[0]['id'], entries[1]['id'])
        self.assertTrue(entries[0]['id'].startswith('job-log-'))

    def test_log_entries_require_job_id(self):
        with self.assertRaises(ValueError):
            job_monitor.build_log_entries('', [{'message': 'x'}])


class JobRunnerLoggingTests(SimpleTestCase):
    def test_result_digest_summarizes_dict(self):
        digest = job_runner._result_digest(
            {'message': 'ok', 'interfaces': [1, 2, 3], 'device': 'sw1'}
        )
        self.assertIn('ok', digest)
        self.assertIn('interfaces=3', digest)
        self.assertIn('device=sw1', digest)

    def test_result_digest_truncates_long_values(self):
        digest = job_runner._result_digest('x' * 1000)
        self.assertLessEqual(len(digest), 400)

    def test_terminal_statuses_match_engine(self):
        self.assertEqual(
            job_runner.TERMINAL_STATUSES,
            {'succeeded', 'partially_failed', 'failed', 'cancelled', 'timeout'},
        )


class InspectionTrendTests(SimpleTestCase):
    """巡检趋势按天取最后一次批次，并过滤窗口外记录。"""

    def _runs(self):
        return [
            {'id': 'run-old', 'started_at': '2026-11-20T08:00:00', 'status': 'completed',
             'total_devices': 9, 'healthy_count': 9, 'avg_health_score': 99},
            {'id': 'run-morning', 'started_at': '2026-11-30T08:00:00', 'status': 'completed',
             'total_devices': 3, 'healthy_count': 3, 'warning_count': 0,
             'critical_count': 0, 'unreachable_count': 0, 'avg_health_score': 90},
            {'id': 'run-evening', 'started_at': '2026-11-30T18:00:00', 'status': 'completed',
             'total_devices': 4, 'healthy_count': 2, 'warning_count': 1,
             'critical_count': 1, 'unreachable_count': 0, 'avg_health_score': 70},
            {'id': 'run-today', 'started_at': '2026-12-01T09:00:00', 'status': 'completed',
             'total_devices': 5, 'healthy_count': 5, 'warning_count': 0,
             'critical_count': 0, 'unreachable_count': 0, 'avg_health_score': 95},
        ]

    def test_build_trend_keeps_latest_run_per_day(self):
        payload = inspection_trends.build_trend(
            self._runs(), days=7,
            now=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual([item['date'] for item in payload['items']], ['2026-11-30', '2026-12-01'])
        self.assertEqual(payload['items'][0]['run_id'], 'run-evening')
        self.assertEqual(payload['items'][0]['warning_count'], 1)
        self.assertEqual(payload['totals']['runs'], 2)
        self.assertEqual(payload['totals']['devices'], 5)
        self.assertEqual(payload['totals']['avg_health_score'], 82.5)
        self.assertEqual(payload['latest']['run_id'], 'run-today')

    def test_build_trend_filters_window(self):
        payload = inspection_trends.build_trend(
            self._runs(), days=1,
            now=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual([item['run_id'] for item in payload['items']], ['run-today'])

    def test_build_trend_handles_empty_and_bad_values(self):
        payload = inspection_trends.build_trend([], days=30)
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['totals'], {'runs': 0, 'devices': 0, 'avg_health_score': 0.0})
        self.assertIsNone(payload['latest'])
        self.assertEqual(inspection_trends.normalize_days('abc'), 30)
        self.assertEqual(inspection_trends.normalize_days(0), 1)
        self.assertEqual(inspection_trends.normalize_days(999), 365)


class InspectionReportTests(SimpleTestCase):
    """巡检报告导出：格式校验与 Excel/HTML/JSON/PDF 生成。"""

    def _detail(self):
        return {
            'id': 'run-demo',
            'name': '例行网络巡检',
            'started_at': '2026-12-01T10:00:00',
            'completed_at': '2026-12-01T10:05:00',
            'report_type': 'inspection',
        }

    def _results(self):
        return [
            {
                'hostname': 'sw1', 'ip_address': '10.0.0.1', 'platform': 'cisco_ios',
                'status': 'completed', 'health_status': 'healthy',
                'findings_json': '[]',
            },
            {
                'hostname': 'sw2', 'ip_address': '10.0.0.2', 'platform': 'cisco_ios',
                'status': 'completed', 'health_status': 'warning',
                'findings_json': json.dumps([
                    {'severity': 'warning', 'item': 'CPU', 'message': 'CPU 偏高'},
                ], ensure_ascii=False),
            },
        ]

    def _render(self, fmt):
        from netops.automation import inspection_report
        from netops.engine.core import report_generator

        path = tempfile.mktemp(suffix=f'.{fmt}')
        try:
            with mock.patch.object(
                report_generator, '_get_system_name', return_value='SxDevOps'
            ):
                inspection_report.render_report(
                    dict(self._detail()),
                    [dict(item) for item in self._results()],
                    fmt,
                    path,
                )
            with open(path, 'rb') as handle:
                return handle.read()
        finally:
            if os.path.exists(path):
                os.remove(path)

    def test_render_report_rejects_unknown_format(self):
        from netops.automation import inspection_report

        with self.assertRaisesMessage(ValueError, '不支持的导出格式'):
            inspection_report.render_report({}, [], 'docx', tempfile.mktemp())

    def test_render_report_builds_xlsx_html_json(self):
        xlsx = self._render('xlsx')
        self.assertTrue(xlsx.startswith(b'PK'))
        html = self._render('html').decode('utf-8')
        self.assertIn('巡检摘要', html)
        self.assertIn('sw2', html)
        payload = json.loads(self._render('json').decode('utf-8'))
        self.assertTrue(payload)

    def test_render_report_builds_pdf_when_cjk_font_available(self):
        from netops.automation import inspection_report

        if not inspection_report.resolve_cjk_font():
            self.skipTest('未安装中文字体')
        self.assertTrue(self._render('pdf').startswith(b'%PDF'))

    def test_export_uses_service_detail_and_returns_filename(self):
        from netops.automation import inspection_report
        from netops.engine.core import report_generator

        detail = dict(self._detail(), results=self._results())
        with mock.patch.object(
            services, 'get_inspection_run', return_value=detail
        ), mock.patch.object(
            report_generator, '_get_system_name', return_value='SxDevOps'
        ):
            payload = inspection_report.export_inspection_report('run-1', 'json')
        self.assertIn('run-1', payload['filename'])
        self.assertTrue(payload['filename'].endswith('.json'))
        self.assertEqual(payload['content_type'], 'application/json; charset=utf-8')
        self.assertTrue(json.loads(payload['content'].decode('utf-8')))

    def test_export_raises_for_missing_run(self):
        from netops.automation import inspection_report

        with mock.patch.object(services, 'get_inspection_run', return_value=None):
            with self.assertRaisesMessage(LookupError, '巡检记录不存在'):
                inspection_report.export_inspection_report('missing', 'xlsx')


class ScriptBindingTests(SimpleTestCase):
    """脚本绑定作业与巡检：平台匹配、发布状态与执行快照。"""

    def test_platform_matches_supports_universal_group_and_prefix(self):
        self.assertTrue(scripts.platform_matches('', 'cisco_ios'))
        self.assertTrue(scripts.platform_matches('all', 'linux'))
        self.assertTrue(scripts.platform_matches('linux', 'ubuntu'))
        self.assertTrue(scripts.platform_matches('cisco', 'cisco_ios'))
        self.assertTrue(scripts.platform_matches('huawei', 'huawei_vrpv8'))
        self.assertTrue(scripts.platform_matches('arista_eos', 'arista_eos'))
        self.assertFalse(scripts.platform_matches('linux', 'cisco_ios'))
        self.assertFalse(scripts.platform_matches('cisco', ''))

    def test_validate_script_binding_records_release_snapshot(self):
        content = '#!/bin/bash\necho ok\n'
        binding = services.validate_script_binding(
            {
                'id': 'check_cpu', 'name': 'CPU 检查', 'status': 'released',
                'script_type': 'shell', 'platform': 'linux', 'content': content,
            },
            {'dev1': 'ubuntu'},
        )
        self.assertEqual(binding['script_id'], 'check_cpu')
        self.assertEqual(binding['script_name'], 'CPU 检查')
        self.assertEqual(binding['script_type'], 'shell')
        self.assertEqual(binding['script_sha256'], scripts.content_hash(content))
        self.assertFalse(binding['is_config'])

    def test_validate_script_binding_rejects_unreleased_script(self):
        with self.assertRaisesMessage(ValueError, '只能执行已发布脚本'):
            services.validate_script_binding(
                {'id': 'draft', 'status': 'draft', 'content': 'echo 1'},
                {'dev1': 'linux'},
            )

    def test_validate_script_binding_rejects_platform_mismatch(self):
        with self.assertRaisesMessage(ValueError, '不匹配'):
            services.validate_script_binding(
                {
                    'id': 'net', 'status': 'released', 'content': 'show version',
                    'script_type': 'cli', 'platform': 'cisco',
                },
                {'dev1': 'huawei'},
            )

    def test_validate_script_binding_rejects_config_mode_for_shell(self):
        with self.assertRaisesMessage(ValueError, '仅适用于 CLI'):
            services.validate_script_binding(
                {'id': 'sh', 'status': 'released', 'content': 'echo 1', 'script_type': 'shell'},
                {'dev1': 'linux'},
                is_config=True,
            )

    def test_create_job_rejects_script_for_non_script_job_type(self):
        with self.assertRaisesMessage(ValueError, '只有脚本执行作业可以绑定脚本'):
            services.create_job(
                job_type='discovery', task_name='发现', targets=['dev1'],
                created_by='tester', script_id='check_cpu',
            )

    def test_inspection_script_must_be_released_shell(self):
        with mock.patch.object(scripts, 'get_script', return_value={
            'id': 'check_cpu', 'status': 'released', 'script_type': 'shell',
        }):
            self.assertEqual(services.validate_inspection_script('check_cpu'), 'check_cpu')
        self.assertEqual(services.validate_inspection_script(''), '')
        with mock.patch.object(scripts, 'get_script', return_value={
            'id': 'draft', 'status': 'draft', 'script_type': 'shell',
        }), self.assertRaisesMessage(ValueError, '只能绑定已发布脚本'):
            services.validate_inspection_script('draft')
        with mock.patch.object(scripts, 'get_script', return_value={
            'id': 'py', 'status': 'released', 'script_type': 'python',
        }), self.assertRaisesMessage(ValueError, '仅支持 Shell'):
            services.validate_inspection_script('py')

    def test_script_exec_helpers(self):
        self.assertTrue(script_exec.is_server_platform('linux'))
        self.assertTrue(script_exec.is_server_platform('custom', 'server'))
        self.assertFalse(script_exec.is_server_platform('cisco_ios'))
        self.assertEqual(
            script_exec.script_commands('show version\n\n# comment\n display clock \n'),
            ['show version', 'display clock'],
        )
        output, closed = script_exec.parse_wrapped_output(
            'login banner\n---NETOPS_BEGIN---\nCPU 10%\n---NETOPS_END---\nbye'
        )
        self.assertEqual(output, 'CPU 10%')
        self.assertTrue(closed)
        truncated, closed = script_exec.parse_wrapped_output(
            '---NETOPS_BEGIN---\npartial output'
        )
        self.assertIn('不完整', truncated)
        self.assertFalse(closed)
        self.assertEqual(script_exec.parse_wrapped_output('plain'), ('plain', False))

    def test_script_job_uses_django_executor(self):
        executor = job_runner._target_executor({'job_type': 'script_run'})
        self.assertIs(executor, script_exec.execute_script_target)
        other = job_runner._target_executor({'job_type': 'discovery'})
        self.assertNotEqual(getattr(other, '__name__', ''), 'execute_script_target')


class AutomationWebSocketRoutingTests(SimpleTestCase):
    @override_settings(NETOPS_ENABLED=True, NETOPS_MODULES=['core', 'automation'])
    def test_automation_websocket_patterns(self):
        from netops.automation import routing

        patterns = [item.pattern.regex.pattern for item in routing._build()]
        self.assertEqual(len(patterns), 2)
        self.assertTrue(any(pattern.startswith('ws/netops/jobs/') for pattern in patterns))
        self.assertTrue(
            any('playbook-executions' in pattern for pattern in patterns)
        )

    @override_settings(NETOPS_ENABLED=True, NETOPS_MODULES=['core'])
    def test_automation_websocket_requires_module(self):
        from netops.automation import routing

        self.assertEqual(routing._build(), [])

    @override_settings(NETOPS_ENABLED=False)
    def test_automation_websocket_requires_netops(self):
        from netops.automation import routing

        self.assertEqual(routing._build(), [])


class _RuleCursor:
    def __init__(self, row=None, rows=None, rowcount=0):
        self._row = row
        self._rows = rows or []
        self.rowcount = rowcount

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _RuleConnection:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))
        return self._responses.pop(0)

    def commit(self):
        self.commits += 1

    def close(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class InspectionRuleTests(SimpleTestCase):
    """关联规则的校验、列表过滤与写入口径（不连接真实数据库）。"""

    def test_validate_rule_fills_defaults_and_parses_json(self):
        rule = inspection_rules.validate_rule(
            {
                'id': 'rule_custom',
                'name_zh': '自定义规则',
                'conditions': '[{"metric": "cpu_util", "op": ">", "value": 80}]',
                'enabled': 'false',
                'priority': 9999,
            }
        )
        self.assertEqual(rule['name'], 'rule_custom')
        self.assertEqual(rule['severity'], 'warning')
        self.assertEqual(rule['enabled'], 0)
        self.assertEqual(rule['priority'], 1000)
        self.assertEqual(
            rule['conditions'], [{'metric': 'cpu_util', 'op': '>', 'value': 80}]
        )

    def test_validate_rule_rejects_invalid_payloads(self):
        base = {
            'id': 'rule_x',
            'name_zh': '测试规则',
            'conditions': [{'metric': 'cpu_util', 'op': '>', 'value': 80}],
        }
        cases = [
            ({**base, 'id': 'bad id'}, '规则标识'),
            ({**base, 'name_zh': ' '}, '中文名称'),
            ({**base, 'severity': 'fatal'}, '风险等级'),
            ({**base, 'conditions': []}, '至少需要一条'),
            ({**base, 'conditions': {'metric': 'cpu'}}, '至少需要一条'),
            (
                {**base, 'conditions': [{'metric': '', 'op': '>', 'value': 1}]},
                '缺少指标',
            ),
            (
                {**base, 'conditions': [{'metric': 'cpu', 'op': '~', 'value': 1}]},
                '运算符',
            ),
            (
                {**base, 'conditions': [{'metric': 'cpu', 'op': '>', 'value': None}]},
                '缺少阈值',
            ),
            (
                {**base, 'conditions': [{'metric': 'cpu', 'op': '>', 'value': 1}] * 21},
                '不能超过',
            ),
        ]
        for payload, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesMessage(ValueError, message):
                    inspection_rules.validate_rule(payload)

    def test_rule_row_parses_conditions_and_legacy_priority(self):
        row = inspection_rules._row(
            {
                'id': 'rule_x',
                'conditions_json': '[{"metric": "mem_util", "op": ">", "value": 85}]',
                'enabled': 0,
                'priority': None,
            }
        )
        self.assertEqual(
            row['conditions'], [{'metric': 'mem_util', 'op': '>', 'value': 85}]
        )
        self.assertFalse(row['enabled'])
        self.assertEqual(row['priority'], 100)
        broken = inspection_rules._row(
            {'id': 'rule_y', 'conditions_json': 'not-json', 'enabled': 1}
        )
        self.assertEqual(broken['conditions'], [])

    def test_list_rules_applies_filters_and_paging(self):
        connection = _RuleConnection(
            [
                _RuleCursor(row={'total': 2}),
                _RuleCursor(
                    rows=[
                        {
                            'id': 'rule_x',
                            'name_zh': '测试规则',
                            'conditions_json': '[]',
                            'enabled': 1,
                        }
                    ]
                ),
            ]
        )
        with mock.patch.object(
            inspection_rules, 'engine_connection', return_value=connection
        ):
            payload = inspection_rules.list_rules(
                q='Loop', severity='critical', enabled='false', page=2, page_size=5
            )
        count_sql, count_params = connection.calls[0]
        list_sql, list_params = connection.calls[1]
        self.assertIn('LOWER(name_zh) LIKE ?', count_sql)
        self.assertEqual(count_params[:5], ('%loop%',) * 4 + ('critical',))
        self.assertIn('enabled = ?', list_sql)
        self.assertIn('ORDER BY priority ASC', list_sql)
        self.assertEqual(list_params[-2:], (5, 5))
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['total_pages'], 1)
        self.assertEqual(payload['items'][0]['id'], 'rule_x')

    def test_create_rule_rejects_duplicate_id(self):
        connection = _RuleConnection([_RuleCursor(row={'?': 1})])
        with mock.patch.object(
            inspection_rules, 'engine_connection', return_value=connection
        ):
            with self.assertRaisesMessage(ValueError, '规则标识已存在'):
                inspection_rules.create_rule(
                    {
                        'id': 'rule_x',
                        'name_zh': '测试规则',
                        'conditions': [{'metric': 'cpu_util', 'op': '>', 'value': 80}],
                    }
                )

    def test_delete_missing_rule_raises_lookup_error(self):
        connection = _RuleConnection([_RuleCursor(rowcount=0)])
        with mock.patch.object(
            inspection_rules, 'engine_connection', return_value=connection
        ):
            with self.assertRaisesMessage(LookupError, '关联规则不存在'):
                inspection_rules.delete_rule('missing')


class PlaybookChangeOrderGuardTests(SimpleTestCase):
    """关联变更工单的 MFA 门禁与命令级比对。"""

    def test_change_order_commands_parses_legacy_shapes(self):
        self.assertEqual(
            playbook_runs._change_order_commands(
                '["interface Gi0/1", {"command": "description uplink"}, '
                '{"commands": ["shutdown"]}]'
            ),
            ['interface Gi0/1', 'description uplink', 'shutdown'],
        )
        self.assertEqual(
            playbook_runs._change_order_commands(
                [{'cmd': '#!/bin/bash\necho ok'}]
            ),
            ['#!/bin/bash\necho ok'],
        )
        self.assertEqual(playbook_runs._change_order_commands('not-json'), [])

    def _check(self, execute_steps, order_commands):
        phases = {'execute': execute_steps}
        device = {
            'id': 'dev-1', 'hostname': 'sw1', 'platform': 'cisco_ios',
            'vendor': 'cisco', 'ip_address': '192.0.2.10',
        }
        with mock.patch.object(
            playbook_runs, '_load_devices', return_value={'dev-1': device}
        ):
            return playbook_runs.evaluate_change_order_commands(
                phases, {}, ['dev-1'], order_commands,
            )

    def test_matching_execute_commands_pass(self):
        check = self._check(
            ['interface Gi0/1', 'description uplink'],
            ['interface Gi0/1', 'description uplink'],
        )
        self.assertTrue(check['checked'])
        self.assertTrue(check['matched'])
        self.assertEqual(check['devices'][0]['hostname'], 'sw1')
        self.assertEqual(
            check['playbook_commands'], ['interface Gi0/1', 'description uplink']
        )
        indented = self._check([' name TEST'], ['name TEST'])
        self.assertTrue(indented['matched'])

    def test_extra_or_missing_commands_are_reported(self):
        check = self._check(
            ['interface Gi0/1', 'shutdown'],
            ['interface Gi0/1', 'description uplink'],
        )
        self.assertTrue(check['checked'])
        self.assertFalse(check['matched'])
        device = check['devices'][0]
        self.assertEqual(device['unexpected_commands'], ['shutdown'])
        self.assertEqual(device['missing_commands'], ['description uplink'])
        message = playbook_runs.command_check_error(check)
        self.assertIn('命令与变更工单冻结命令不一致', message)
        self.assertIn('sw1', message)
        self.assertIn('多出 shutdown', message)
        self.assertIn('缺少 description uplink', message)

    def test_empty_order_commands_skip_comparison(self):
        check = self._check(['interface Gi0/1'], [])
        self.assertFalse(check['checked'])
        self.assertIsNone(check['matched'])
        self.assertIn('未登记冻结命令', check['reason'])

    def test_mfa_reuses_recent_verification_window(self):
        from netops.core import mfa

        expires = datetime.now(timezone.utc).replace(microsecond=0)
        with mock.patch.object(
            mfa, 'recent_verification', return_value=expires
        ), mock.patch.object(mfa, 'verify') as verify:
            value = playbook_runs.require_change_order_mfa(object(), '')
        self.assertEqual(value, expires.isoformat())
        verify.assert_not_called()

    def test_mfa_requires_code_without_recent_window(self):
        from netops.core import mfa

        with mock.patch.object(mfa, 'recent_verification', return_value=None):
            with self.assertRaisesMessage(PermissionError, 'MFA 动态码'):
                playbook_runs.require_change_order_mfa(object(), '')
            with self.assertRaisesMessage(PermissionError, 'MFA 动态码校验'):
                playbook_runs.require_change_order_mfa(None, '123456')

    def test_mfa_verifies_code_and_propagates_replay(self):
        from netops.core import mfa

        with mock.patch.object(
            mfa, 'recent_verification', return_value=None
        ), mock.patch.object(
            mfa, 'verify', return_value={'verified_until': '2026-12-01T12:00:00+00:00'}
        ) as verify:
            value = playbook_runs.require_change_order_mfa(object(), '123456')
        self.assertEqual(value, '2026-12-01T12:00:00+00:00')
        verify.assert_called_once()

        with mock.patch.object(
            mfa, 'recent_verification', return_value=None
        ), mock.patch.object(
            mfa, 'verify', side_effect=ValueError('该验证码已使用，请等待下一个验证码')
        ):
            with self.assertRaisesMessage(ValueError, '验证码已使用'):
                playbook_runs.require_change_order_mfa(object(), '123456')

    def test_decorate_exposes_guard_fields(self):
        payload = playbook_runs._decorate({
            'id': 'exec-1',
            'mfa_verified_at': '2026-12-01T12:00:00+00:00',
            'command_check_json': '{"checked": true, "matched": true}',
            'approval_snapshot_hash': 'a' * 64,
        })
        self.assertEqual(payload['mfa_verified_at'], '2026-12-01T12:00:00+00:00')
        self.assertEqual(payload['command_check'], {'checked': True, 'matched': True})
        self.assertEqual(payload['approval_snapshot_hash'], 'a' * 64)

    def _snapshot_row(self, **overrides):
        row = {
            'id': 'exec-1',
            'scenario_id': 'pb-1',
            'platform': 'cisco_ios',
            'device_ids': json.dumps(['dev-1']),
            'variables': json.dumps({'vlan': 10}),
            'concurrency': 1,
            'dry_run': 0,
            'phases_json': json.dumps({'execute': ['interface Gi0/1']}),
            'change_order_id': '',
            'change_order_number': '',
            'command_check_json': '{}',
        }
        row['approval_snapshot_hash'] = playbook_runs.execution_approval_snapshot(row)
        row.update(overrides)
        return row

    def test_approval_snapshot_is_stable_and_sensitive(self):
        row = self._snapshot_row()
        digest = row['approval_snapshot_hash']
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(
            playbook_runs.execution_approval_snapshot(row), digest
        )
        self.assertEqual(playbook_runs._approval_snapshot_error(row), '')
        for override in (
            {'phases_json': json.dumps({'execute': ['shutdown']})},
            {'device_ids': json.dumps(['dev-2'])},
            {'variables': json.dumps({'vlan': 20})},
            {'concurrency': 2},
        ):
            with self.subTest(override=override):
                tampered = dict(row, **override)
                self.assertIn(
                    '审批快照校验失败',
                    playbook_runs._approval_snapshot_error(tampered),
                )

    def test_approval_snapshot_matches_current_order_commands(self):
        row = self._snapshot_row(
            change_order_id='CO-1',
            command_check_json=json.dumps({'order_commands': ['interface Gi0/1']}),
        )
        row['approval_snapshot_hash'] = playbook_runs.execution_approval_snapshot(row)

        class _Connection:
            def __init__(self, order):
                self.order = order

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, *args, **kwargs):
                return self

            def fetchone(self):
                return self.order

        with mock.patch.object(
            playbook_runs, 'engine_connection',
            return_value=_Connection({'commands_json': '["interface Gi0/1"]'}),
        ):
            self.assertEqual(playbook_runs._approval_snapshot_error(row), '')
        with mock.patch.object(
            playbook_runs, 'engine_connection',
            return_value=_Connection({'commands_json': '["shutdown"]'}),
        ):
            self.assertIn(
                '审批快照校验失败',
                playbook_runs._approval_snapshot_error(row),
            )

    def test_approval_snapshot_skips_legacy_rows(self):
        self.assertEqual(
            playbook_runs._approval_snapshot_error({'id': 'old-exec'}), ''
        )

    def test_builtin_scenarios_allow_legacy_raw_commands(self):
        phases = playbook_runs.validate_phases(
            {'execute': ['show clock']}, allow_raw_commands=True,
        )
        self.assertEqual(phases['execute'], ['show clock'])
        with self.assertRaisesMessage(ValueError, 'RAW_COMMAND_DISABLED'):
            playbook_runs.validate_phases({'execute': ['show clock']})

    def test_action_only_playbook_skips_command_comparison(self):
        check = self._check(
            [{'action_code': 'show_version'}], ['show version'],
        )
        self.assertFalse(check['checked'])
        self.assertIsNone(check['matched'])
        self.assertIn('仅包含平台动作', check['devices'][0]['reason'])
        self.assertEqual(check['devices'][0]['actions'], ['show_version'])


class PlaybookChangeOrderAuthorizationTests(SimpleTestCase):
    """关联变更工单的单次执行授权复核与事实写回。"""

    def _order(self, **overrides):
        from netops.changeorders import snapshot

        order = {
            'id': 'CO-1',
            'order_number': 'BG202612020001',
            'order_type': 'config_change',
            'status': 'implementing',
            'tenant_id': 't-1',
            'target_devices': ['dev-1'],
            'commands': ['interface Gi0/1'],
            'scheduled_start': '2026-12-01T00:00:00Z',
            'scheduled_end': '2026-12-31T00:00:00Z',
            'control_sheet': {'implementer': {'id': 'u-2', 'username': 'bob'}},
            'final_approver_id': 'u-9',
            'result_detail': {},
        }
        order.update(overrides)
        detail = dict(order.get('result_detail') or {})
        detail.setdefault('approval_snapshot_hash', snapshot.approval_snapshot_hash(order))
        detail.setdefault('approval_snapshot_version', snapshot.APPROVAL_SNAPSHOT_VERSION)
        detail.setdefault('executing_snapshot_hash', detail['approval_snapshot_hash'])
        detail.setdefault('mfa_verified_at', snapshot.utc_now_iso())
        detail.setdefault('mfa_verified_by_id', 'u-2')
        detail.setdefault('mfa_verified_by', 'bob')
        order['result_detail'] = detail
        return order

    def _row(self, **overrides):
        row = {
            'id': 'exec-1',
            'author': 'bob',
            'tenant_id': 't-1',
            'device_ids': json.dumps(['dev-1']),
            'command_check_json': json.dumps({'order_commands': ['interface Gi0/1']}),
        }
        row.update(overrides)
        return row

    def _check(self, order, row=None, actor=None, now=None):
        connection = _RuleConnection([_RuleCursor(row={
            'id': 'u-2', 'username': 'bob', 'role': 'Operator',
            'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1',
        })])
        actor = actor or {'id': 'u-2', 'username': 'bob', 'role': 'Operator'}
        with mock.patch.object(
            playbook_runs, '_execution_actor', return_value=actor,
        ):
            return playbook_runs.change_order_authorization_error(
                connection, row or self._row(), order, now=now,
            )

    def test_missing_order_is_rejected(self):
        self.assertIn(
            '不存在',
            playbook_runs.change_order_authorization_error(
                object(), self._row(), None,
            ),
        )

    def test_order_type_and_status_are_enforced(self):
        self.assertIn('不是配置变更工单', self._check(self._order(order_type='emergency')))
        self.assertIn('已不在实施中状态', self._check(self._order(status='approved')))

    def test_snapshot_mismatch_blocks_execution(self):
        order = self._order()
        order['result_detail']['approval_snapshot_hash'] = 'a' * 64
        order['result_detail']['executing_snapshot_hash'] = 'a' * 64
        self.assertIn('快照已变化', self._check(order))

    def test_missing_execution_snapshot_blocks_execution(self):
        order = self._order()
        order['result_detail'].pop('executing_snapshot_hash')
        self.assertIn('缺少执行快照', self._check(order))

    def test_consumed_authorization_blocks_execution(self):
        order = self._order()
        order['result_detail']['execution_started_at'] = '2026-12-02T01:00:00Z'
        self.assertIn('单次执行授权已被消费', self._check(order))

    def test_closed_window_blocks_execution(self):
        from datetime import datetime, timezone

        order = self._order()
        error = self._check(
            order, now=datetime(2027, 1, 1, tzinfo=timezone.utc),
        )
        self.assertIn('变更窗口已结束', error)

    def test_implementer_must_match_actor(self):
        error = self._check(
            self._order(),
            actor={'id': 'u-3', 'username': 'cara', 'role': 'Operator'},
        )
        self.assertIn('只有工单指定的实施人', error)

    def test_approver_must_be_independent(self):
        error = self._check(
            self._order(final_approver_id='u-2'),
            actor={'id': 'u-2', 'username': 'bob', 'role': 'Operator'},
        )
        self.assertIn('终审人必须独立', error)

    def test_stale_mfa_blocks_execution(self):
        from datetime import datetime, timezone

        order = self._order()
        order['result_detail']['mfa_verified_at'] = '2026-12-01T00:00:00Z'
        error = self._check(
            order, now=datetime(2026, 12, 2, tzinfo=timezone.utc),
        )
        self.assertIn('MFA 已过期', error)

    def test_missing_implementer_blocks_execution(self):
        order = self._order(control_sheet={})
        self.assertIn('未指定实施人', self._check(order))

    def test_device_scope_must_match(self):
        row = self._row(device_ids=json.dumps(['dev-2']))
        self.assertIn('目标设备与工单审批范围不一致', self._check(self._order(), row))

    def test_frozen_commands_must_match(self):
        row = self._row(command_check_json=json.dumps({'order_commands': ['shutdown']}))
        self.assertIn('冻结命令已变更', self._check(self._order(), row))

    def test_valid_order_passes(self):
        self.assertEqual(self._check(self._order()), '')

    def test_append_fact_writes_to_result_detail(self):
        order = {'id': 'CO-1', 'result_detail': {'verification_records': []}}
        connection = _RuleConnection([_RuleCursor(rowcount=1)])
        with mock.patch.object(
            playbook_runs, 'engine_connection', return_value=connection,
        ), mock.patch.object(
            playbook_runs, '_load_change_order', return_value=order,
        ):
            written = playbook_runs._append_change_order_execution_fact(
                'CO-1', {'kind': 'execution', 'execution_id': 'exec-1', 'status': 'succeeded'},
            )
        self.assertTrue(written)
        sql, params = connection.calls[0]
        self.assertIn('UPDATE change_orders SET result_detail_json', sql)
        detail = json.loads(params[0])
        self.assertEqual(detail['playbook_execution_events'][-1]['status'], 'succeeded')
        self.assertIn('created_at', detail['playbook_execution_events'][-1])
        self.assertEqual(connection.commits, 1)

    def test_rollback_fact_uses_rollback_key(self):
        order = {'id': 'CO-1', 'result_detail': {}}
        connection = _RuleConnection([_RuleCursor(rowcount=1)])
        with mock.patch.object(
            playbook_runs, 'engine_connection', return_value=connection,
        ), mock.patch.object(
            playbook_runs, '_load_change_order', return_value=order,
        ):
            playbook_runs._append_change_order_execution_fact(
                'CO-1', {'kind': 'rollback', 'execution_id': 'exec-1'},
            )
        detail = json.loads(connection.calls[0][1][0])
        self.assertIn('rollback_events', detail)
        self.assertNotIn('playbook_execution_events', detail)

    def test_append_fact_is_skipped_without_order(self):
        self.assertFalse(playbook_runs._append_change_order_execution_fact('', {}))
        connection = _RuleConnection([])
        with mock.patch.object(
            playbook_runs, 'engine_connection', return_value=connection,
        ), mock.patch.object(
            playbook_runs, '_load_change_order', return_value=None,
        ):
            self.assertFalse(
                playbook_runs._append_change_order_execution_fact('CO-1', {'kind': 'execution'})
            )
        self.assertEqual(connection.calls, [])

    def test_consume_skips_unbound_and_dry_run_rows(self):
        self.assertEqual(playbook_runs._consume_change_order_authorization({}), '')
        self.assertEqual(
            playbook_runs._consume_change_order_authorization(
                {'change_order_id': 'CO-1', 'dry_run': 1},
            ),
            '',
        )

    def test_consume_records_started_authorization(self):
        order = self._order()
        connection = _RuleConnection([
            _RuleCursor(row={
                'id': 'u-2', 'username': 'bob', 'role': 'Operator',
                'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1',
            }),
            _RuleCursor(rowcount=1),
        ])
        with mock.patch.object(
            playbook_runs, 'engine_connection', return_value=connection,
        ), mock.patch.object(
            playbook_runs, '_load_change_order', return_value=order,
        ), mock.patch.object(
            playbook_runs, '_execution_actor',
            return_value={'id': 'u-2', 'username': 'bob'},
        ):
            error = playbook_runs._consume_change_order_authorization(
                self._row(change_order_id='CO-1', approval_snapshot_hash='b' * 64),
            )
        self.assertEqual(error, '')
        sql, params = connection.calls[-1]
        self.assertIn("status = 'implementing'", sql)
        detail = json.loads(params[0])
        self.assertEqual(detail['playbook_execution_events'][-1]['status'], 'started')
        self.assertEqual(detail['execution_started_by'], 'u-2')
        self.assertEqual(detail['execution_request_hash'], 'b' * 64)
        self.assertEqual(connection.commits, 1)


class ExecutionHistoryPayloadTests(SimpleTestCase):
    """统一执行历史：参数收敛、权限范围透传与分页计算。"""

    class _Service:
        def __init__(self, items=None, total=0):
            self.items = items or []
            self.total = total
            self.calls = []

        def get_execution_history(self, **kwargs):
            self.calls.append(('history', kwargs))
            return {
                'items': list(self.items),
                'total': self.total,
                'page': kwargs['page'],
                'page_size': kwargs['page_size'],
            }

        def get_recent_execution_status_summary(self, **kwargs):
            self.calls.append(('summary', kwargs))
            return {
                'pending': 1, 'running': 2, 'success': 3, 'abnormal': 4,
                'total': 10, 'window_hours': kwargs['window_hours'],
            }

    def _run(self, service, **kwargs):
        with mock.patch.object(
            execution_history, '_history_service', return_value=service
        ):
            return execution_history.list_execution_history(**kwargs)

    def test_defaults_and_scope_are_forwarded(self):
        service = self._Service(items=[{'id': 'r-1', 'source': 'inspection'}], total=11)
        payload = self._run(
            service, user={'id': 'u-1', 'role': 'Viewer'},
            include_playbooks=False, include_backup_runs=False,
        )
        _kind, kwargs = service.calls[-1]
        self.assertEqual(kwargs['page'], 1)
        self.assertEqual(kwargs['page_size'], execution_history.DEFAULT_PAGE_SIZE)
        self.assertEqual(kwargs['trigger_type'], 'all')
        self.assertEqual(kwargs['query'], '')
        self.assertEqual(kwargs['user'], {'id': 'u-1', 'role': 'Viewer'})
        self.assertFalse(kwargs['include_playbooks'])
        self.assertFalse(kwargs['include_backup_runs'])
        self.assertEqual(payload['total'], 11)
        self.assertEqual(payload['total_pages'], 2)
        self.assertEqual(payload['items'][0]['source'], 'inspection')

    def test_page_size_and_page_are_clamped(self):
        service = self._Service()
        self._run(service, page=0, page_size=9999, user={})
        _kind, kwargs = service.calls[-1]
        self.assertEqual(kwargs['page'], 1)
        self.assertEqual(kwargs['page_size'], execution_history.MAX_PAGE_SIZE)
        self._run(service, page='abc', page_size='xyz', user={})
        _kind, kwargs = service.calls[-1]
        self.assertEqual(kwargs['page'], 1)
        self.assertEqual(kwargs['page_size'], execution_history.DEFAULT_PAGE_SIZE)

    def test_unknown_trigger_type_and_long_query_are_rejected(self):
        service = self._Service()
        with self.assertRaises(ValueError):
            self._run(service, trigger_type='cron', user={})
        with self.assertRaises(ValueError):
            self._run(
                service, query='x' * (execution_history.MAX_QUERY_LENGTH + 1), user={}
            )
        self.assertEqual(service.calls, [])

    def test_known_trigger_types_are_accepted(self):
        service = self._Service()
        for trigger in ('all', 'manual', 'plan', 'job'):
            self._run(service, trigger_type=trigger, user={})
            self.assertEqual(service.calls[-1][1]['trigger_type'], trigger)

    def test_summary_forwards_window_and_scope(self):
        service = self._Service()
        with mock.patch.object(
            execution_history, '_history_service', return_value=service
        ):
            payload = execution_history.execution_summary(
                user={'id': 'u-1'}, include_playbooks=True,
                include_backup_runs=False, window_hours=9999,
            )
        _kind, kwargs = service.calls[-1]
        self.assertEqual(kwargs['window_hours'], execution_history.MAX_SUMMARY_HOURS)
        self.assertTrue(kwargs['include_playbooks'])
        self.assertFalse(kwargs['include_backup_runs'])
        self.assertEqual(payload['total'], 10)
        self.assertTrue(payload['include_playbooks'])

    def test_empty_history_reports_one_page(self):
        service = self._Service(items=[], total=0)
        payload = self._run(service, user={})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total_pages'], 1)


class InspectionExecutionHistoryViewTests(SimpleTestCase):
    """执行历史视图：权限范围翻译与查询参数映射。"""

    def _call(self, path, *, action='execution_history', playbook=True, admin=False):
        view = InspectionViewSet()
        view.action = action
        request = Request(APIRequestFactory().get(path))
        with mock.patch.object(
            InspectionViewSet, 'netops_user',
            return_value={'id': 'u-1', 'role': 'Administrator' if admin else 'Viewer'},
        ), mock.patch(
            'netops.automation.views._has_action_permission', return_value=playbook,
        ), mock.patch(
            'netops.automation.views._is_netops_admin', return_value=admin,
        ):
            method = getattr(view, action)
            response = method(request)
        return response.data

    def test_admin_sees_all_sources(self):
        with mock.patch.object(
            execution_history, 'list_execution_history',
            return_value={'items': [], 'total': 0},
        ) as history_mock:
            self._call(
                '/api/netops/automation/inspection/execution-history/?page=2&page_size=5'
                '&trigger_type=plan&query=core',
                playbook=True, admin=True,
            )
        kwargs = history_mock.call_args.kwargs
        self.assertEqual(kwargs['page'], '2')
        self.assertEqual(kwargs['page_size'], '5')
        self.assertEqual(kwargs['trigger_type'], 'plan')
        self.assertEqual(kwargs['query'], 'core')
        self.assertTrue(kwargs['include_playbooks'])
        self.assertTrue(kwargs['include_backup_runs'])
        self.assertEqual(kwargs['user']['id'], 'u-1')

    def test_viewer_without_playbook_permission_sees_inspection_only(self):
        with mock.patch.object(
            execution_history, 'list_execution_history',
            return_value={'items': [], 'total': 0},
        ) as history_mock:
            self._call(
                '/api/netops/automation/inspection/execution-history/',
                playbook=False, admin=False,
            )
        kwargs = history_mock.call_args.kwargs
        self.assertFalse(kwargs['include_playbooks'])
        self.assertFalse(kwargs['include_backup_runs'])
        self.assertEqual(kwargs['trigger_type'], 'all')

    def test_playbook_viewer_cannot_see_backup_runs(self):
        with mock.patch.object(
            execution_history, 'list_execution_history',
            return_value={'items': [], 'total': 0},
        ) as history_mock:
            self._call(
                '/api/netops/automation/inspection/execution-history/',
                playbook=True, admin=False,
            )
        kwargs = history_mock.call_args.kwargs
        self.assertTrue(kwargs['include_playbooks'])
        self.assertFalse(kwargs['include_backup_runs'])

    def test_summary_maps_window_hours(self):
        with mock.patch.object(
            execution_history, 'execution_summary',
            return_value={'total': 0},
        ) as summary_mock:
            self._call(
                '/api/netops/automation/inspection/execution-summary/?window_hours=48',
                action='execution_summary', playbook=True, admin=True,
            )
        kwargs = summary_mock.call_args.kwargs
        self.assertEqual(kwargs['window_hours'], '48')
        self.assertTrue(kwargs['include_backup_runs'])
