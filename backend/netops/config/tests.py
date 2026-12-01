"""配置备份、Diff、漂移、模板、搜索与 TextFSM 的单元测试（不访问 nexora 数据库）。"""
import json
import os
from datetime import datetime, timezone
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import PermissionDenied

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import (
    diff_reports,
    diff_service,
    drift_service,
    search_service,
    template_service,
    textfsm_service,
)
from netops.config.jobs import is_policy_due
from netops.config.urls import router
from netops.config.views import POLICY_FIELDS, _policy_payload, _safe_filename
from netops.core.views import NetopsConflict, translate_engine_exception


class FakeCursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class FakeConn:
    def __init__(self, last_started_at=None):
        self.last_started_at = last_started_at

    def execute(self, sql, params=()):
        return FakeCursor({'last': self.last_started_at})


class ReportCursor:
    def __init__(self, rows=None, rowcount=0):
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class ReportConn:
    """按调用顺序返回预设结果，记录 SQL 与提交次数。"""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.statements = []
        self.committed = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        response = self.responses.pop(0) if self.responses else None
        if callable(response):
            return response(sql, params)
        if isinstance(response, ReportCursor):
            return response
        if isinstance(response, dict):
            return ReportCursor([response])
        if isinstance(response, list):
            return ReportCursor(response)
        return ReportCursor([], rowcount=1)

    def commit(self):
        self.committed += 1


class ConfigRoutesTests(SimpleTestCase):
    def test_config_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {
            'snapshots', 'backup-runs', 'backup-policies',
            'config-diff', 'config-baselines', 'config-drift',
            'config-templates', 'config-search', 'textfsm-templates',
        })


class PolicyPayloadTests(SimpleTestCase):
    def test_policy_payload_drops_unknown_fields(self):
        payload = _policy_payload({
            'name': 'core', 'cron_expr': '0 2 * * *',
            'tftp_password': 'secret', 'id': 'forged',
        })
        self.assertEqual(payload, {'name': 'core', 'cron_expr': '0 2 * * *'})
        self.assertNotIn('tftp_password', POLICY_FIELDS)

    def test_snapshot_filename_is_sanitized(self):
        name = _safe_filename('sw 01/核心', '2026-11-30T02:00:00+08:00', 'running')
        self.assertNotIn('/', name)
        self.assertNotIn(' ', name)
        self.assertTrue(name.endswith('_running.cfg'))


class PolicyDueTests(SimpleTestCase):
    def _policy(self, **overrides):
        policy = {
            'id': 'policy-1',
            'cron_expr': '0 2 * * *',
            'timezone': 'Asia/Shanghai',
            'created_at': '2026-11-01T00:00:00+00:00',
        }
        policy.update(overrides)
        return policy

    def test_policy_is_due_after_previous_cron_without_runs(self):
        # 2026-11-30 03:00 UTC = 11:00 Asia/Shanghai，上一个触发点是 11-30 02:00。
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        self.assertTrue(is_policy_due(FakeConn(), self._policy(), now=now))

    def test_policy_not_due_when_last_run_covers_previous_cron(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        conn = FakeConn(last_started_at='2026-11-29T18:05:00+00:00')
        self.assertFalse(is_policy_due(conn, self._policy(), now=now))

    def test_policy_not_due_before_creation(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        policy = self._policy(created_at='2026-11-30T02:00:00+00:00')
        self.assertFalse(is_policy_due(FakeConn(), policy, now=now))

    def test_invalid_cron_is_ignored(self):
        now = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        self.assertFalse(is_policy_due(FakeConn(), self._policy(cron_expr='bad'), now=now))


class DiffServiceTests(SimpleTestCase):
    def test_compute_diff_reports_added_and_removed_lines(self):
        result = diff_service.compute_diff(
            'hostname sw01\nvlan 10\n', 'hostname sw01\nvlan 20\n', normalize=False,
        )
        self.assertTrue(result['has_drift'])
        self.assertEqual(result['added'], 1)
        self.assertEqual(result['removed'], 1)
        self.assertTrue(result['blocks'])

    def test_normalized_diff_ignores_volatile_header_lines(self):
        before = 'Current configuration : 1200 bytes\nhostname sw01\nvlan 10\n'
        after = 'Current configuration : 1300 bytes\nhostname sw01\nvlan 10\n'
        result = diff_service.compute_diff(before, after, normalize=True)
        self.assertFalse(result['has_drift'])

    def test_baseline_requires_name_and_source(self):
        with self.assertRaisesRegex(ValueError, '基线名称'):
            diff_service.create_baseline(None, {})
        with self.assertRaisesRegex(ValueError, 'source_type'):
            diff_service.create_baseline(None, {'name': 'golden', 'source_type': 'ftp'})
        with self.assertRaisesRegex(ValueError, 'snapshot_id'):
            diff_service.create_baseline(None, {'name': 'golden', 'source_type': 'snapshot'})
        with self.assertRaisesRegex(ValueError, '不能为空'):
            diff_service.create_baseline(None, {'name': 'golden', 'source_type': 'inline'})


def _analysis_result():
    return {
        'device': {'id': 'device-1', 'hostname': 'sw01', 'ip_address': '192.0.2.10'},
        'snapshot_a': {'id': 'snap-a', 'timestamp': '2026-11-29T02:00:00+00:00'},
        'snapshot_b': {'id': 'snap-b', 'timestamp': '2026-11-30T02:00:00+00:00'},
        'summary': {
            'added_lines': 3,
            'removed_lines': 1,
            'changed_objects': 2,
            'high_risk_changes': 1,
            'risk_counts': {'high': 1},
        },
        'compliance': {'compliance_rate': 95, 'findings': []},
        'source_correlation': {'message': '已找到可能的变更来源。', 'correlations': []},
        'has_changes': True,
        'objects': [{
            'object_type': 'interface',
            'object_name': 'GigabitEthernet0/1',
            'change_type': 'modified',
            'risk_level': 'high',
            'risk_reason': '关闭了上行接口',
            'potential_impact': '业务中断',
            'before_lines': ['shutdown'],
            'after_lines': ['no shutdown'],
        }],
        'unified_diff': ['@@ -1 +1 @@', '-shutdown', '+no shutdown'],
    }


def _report_row(**overrides):
    analysis = _analysis_result()
    row = {
        'id': 'diff-report-1',
        'device_id': 'device-1',
        'snapshot_a_id': 'snap-a',
        'snapshot_b_id': 'snap-b',
        'report_type': 'risk',
        'summary_json': json.dumps({
            'mode': 'normalized',
            'device': analysis['device'],
            'snapshot_a': analysis['snapshot_a'],
            'snapshot_b': analysis['snapshot_b'],
            'summary': analysis['summary'],
            'compliance': analysis['compliance'],
            'has_changes': True,
            'analysis': analysis,
        }, ensure_ascii=False),
        'status': 'ready',
        'generated_by': 'alice',
        'generated_at': '2026-11-30T03:00:00+00:00',
        'expires_at': '2999-01-01T00:00:00+00:00',
        'approval_status': 'pending',
        'approval_note': '',
        'approved_by': '',
        'approved_at': '',
        'rejected_by': '',
        'rejected_at': '',
        'rejected_reason': '',
    }
    row.update(overrides)
    return row


class DiffReportServiceTests(SimpleTestCase):
    def test_generate_report_validates_input(self):
        with self.assertRaisesRegex(ValueError, 'device_id'):
            diff_reports.generate_report(None, {})
        with self.assertRaisesRegex(ValueError, 'A/B 快照'):
            diff_reports.generate_report(None, {'device_id': 'device-1', 'snapshot_a_id': 'a'})
        with self.assertRaisesRegex(ValueError, '同一份快照'):
            diff_reports.generate_report(None, {
                'device_id': 'device-1', 'snapshot_a_id': 'a', 'snapshot_b_id': 'a',
            })
        with self.assertRaisesRegex(ValueError, 'mode'):
            diff_reports.generate_report(None, {
                'device_id': 'device-1', 'snapshot_a_id': 'a',
                'snapshot_b_id': 'b', 'mode': 'semantic',
            })

    def test_generate_report_stores_pending_snapshot(self):
        conn = ReportConn(
            None,
            lambda sql, params: ReportCursor([_report_row(id=params[0])]),
        )
        with mock.patch.object(
            diff_reports.diff_service, 'analyze', return_value=_analysis_result(),
        ):
            result = diff_reports.generate_report(
                conn,
                {
                    'device_id': 'device-1',
                    'snapshot_a_id': 'snap-a',
                    'snapshot_b_id': 'snap-b',
                },
                actor='alice',
            )
        self.assertEqual(result['approval_status'], 'pending')
        self.assertFalse(result['change_basis_eligible'])
        self.assertEqual(result['high_risk_changes'], 1)
        insert_sql, insert_params = conn.statements[0]
        self.assertIn("'pending'", insert_sql)
        self.assertTrue(str(insert_params[0]).startswith('diff-report-'))
        payload = json.loads(insert_params[5])
        self.assertEqual(payload['analysis']['summary']['added_lines'], 3)
        self.assertEqual(conn.committed, 1)

    def test_approve_pending_report_transitions_to_approved(self):
        conn = ReportConn(_report_row())
        result = diff_reports.approve_report(
            conn, 'diff-report-1', actor='bob', note='已核对变更范围',
        )
        self.assertEqual(result['approval_status'], 'approved')
        self.assertEqual(result['approved_by'], 'bob')
        self.assertTrue(result['approval_note'])
        self.assertTrue(result['change_basis_eligible'])
        update_sql, update_params = conn.statements[1]
        self.assertIn('UPDATE config_diff_reports', update_sql)
        self.assertEqual(update_params[:2], ('已核对变更范围', 'bob'))
        self.assertEqual(conn.committed, 1)

    def test_generator_cannot_approve_own_report(self):
        conn = ReportConn(_report_row())
        with self.assertRaisesRegex(ValueError, '不能是报告生成人'):
            diff_reports.approve_report(conn, 'diff-report-1', actor='alice')
        self.assertEqual(len(conn.statements), 1)

    def test_approved_report_cannot_be_approved_again(self):
        conn = ReportConn(_report_row(
            approval_status='approved', approved_by='bob', approved_at='2026-11-30T04:00:00+00:00',
        ))
        with self.assertRaisesRegex(ValueError, '不能重复审批'):
            diff_reports.approve_report(conn, 'diff-report-1', actor='carol')

    def test_reject_requires_reason_and_blocks_follow_up_approval(self):
        conn = ReportConn(_report_row())
        with self.assertRaisesRegex(ValueError, '必须填写原因'):
            diff_reports.reject_report(conn, 'diff-report-1', actor='bob', reason='  ')
        self.assertEqual(conn.statements, [])

        result = diff_reports.reject_report(
            conn, 'diff-report-1', actor='bob', reason='风险说明不充分',
        )
        self.assertEqual(result['approval_status'], 'rejected')
        self.assertEqual(result['rejected_by'], 'bob')
        self.assertFalse(result['change_basis_eligible'])
        rejected_conn = ReportConn(_report_row(
            approval_status='rejected', rejected_by='bob', rejected_reason='风险说明不充分',
        ))
        with self.assertRaisesRegex(ValueError, '已驳回'):
            diff_reports.approve_report(rejected_conn, 'diff-report-1', actor='carol')

    def test_export_requires_approved_report(self):
        conn = ReportConn(_report_row())
        with self.assertRaisesRegex(ValueError, '尚未审批通过'):
            diff_reports.export_report(conn, 'diff-report-1')

    def test_export_rejects_unknown_format(self):
        conn = ReportConn(_report_row(
            approval_status='approved', approved_by='bob', approved_at='2026-11-30T04:00:00+00:00',
        ))
        with self.assertRaisesRegex(ValueError, 'fmt'):
            diff_reports.export_report(conn, 'diff-report-1', fmt='pdf')

    def test_export_approved_report_uses_stored_analysis(self):
        conn = ReportConn(_report_row(
            approval_status='approved', approved_by='bob', approved_at='2026-11-30T04:00:00+00:00',
        ))
        content, content_type, filename = diff_reports.export_report(
            conn, 'diff-report-1', fmt='markdown',
        )
        self.assertIn('配置差异分析报告', content)
        self.assertIn('shutdown', content)
        self.assertIn('text/markdown', content_type)
        self.assertTrue(filename.endswith('.md'))
        self.assertIn('20261130_030000', filename)

    def test_expired_report_cannot_be_approved_or_exported(self):
        expired = {'expires_at': '2000-01-01T00:00:00+00:00'}
        conn = ReportConn(_report_row(**expired))
        with self.assertRaisesRegex(ValueError, '已过期'):
            diff_reports.approve_report(conn, 'diff-report-1', actor='bob')
        conn = ReportConn(_report_row(**expired, approval_status='approved'))
        with self.assertRaisesRegex(ValueError, '已过期'):
            diff_reports.export_report(conn, 'diff-report-1')

    def test_list_reports_filters_and_counts(self):
        conn = ReportConn(
            [
                {'approval_status': 'pending', 'total': 1},
                {'approval_status': 'approved', 'total': 1},
            ],
            {'total': 2},
            [
                _report_row(id='diff-report-1'),
                _report_row(id='diff-report-2', approval_status='approved'),
            ],
        )
        data = diff_reports.list_reports(
            conn, {'approval_status': 'pending'}, page=2, page_size=10,
        )
        self.assertEqual(data['total'], 2)
        self.assertEqual(data['stats'], {'pending': 1, 'approved': 1, 'rejected': 0})
        self.assertEqual([item['id'] for item in data['items']], ['diff-report-1', 'diff-report-2'])
        stats_sql = conn.statements[0][0]
        self.assertNotIn('approval_status = ?', stats_sql)
        rows_sql, rows_params = conn.statements[-1]
        self.assertIn('approval_status = ?', rows_sql)
        self.assertEqual(rows_params[-2:], (10, 10))

    def test_list_reports_rejects_unknown_approval_status(self):
        with self.assertRaisesRegex(ValueError, 'approval_status'):
            diff_reports.list_reports(ReportConn(), {'approval_status': 'draft'})

    def test_detail_raises_for_missing_report(self):
        with self.assertRaisesRegex(LookupError, '不存在'):
            diff_reports.get_report(ReportConn(), 'missing')


class DriftServiceTests(SimpleTestCase):
    def test_unknown_compare_mode_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'mode'):
            drift_service.device_diff(None, 'device-1', mode='semantic')

    def test_scan_state_starts_idle(self):
        state = drift_service.scan_state()
        self.assertIn('running', state)
        self.assertIn('error', state)


class TemplateServiceTests(SimpleTestCase):
    def test_serialize_parses_json_columns(self):
        item = template_service._serialize({
            'name': 'vlan',
            'variable_schema_json': '[{"name": "vlan_id"}]',
            'example_values_json': '{"vlan_id": 100}',
            'tags_json': '["l2"]',
            'is_official': 0,
        })
        self.assertEqual(item['variable_schema'][0]['name'], 'vlan_id')
        self.assertEqual(item['example_values']['vlan_id'], 100)
        self.assertEqual(item['tags'], ['l2'])
        self.assertEqual(item['variable_count'], 1)

    def test_validate_parameters_rejects_missing_template(self):
        class EmptyCursor:
            def fetchone(self):
                return None

        class EmptyConn:
            def execute(self, sql, params=()):
                return EmptyCursor()

        with self.assertRaisesRegex(LookupError, '模板不存在'):
            template_service.validate_parameters_service(EmptyConn(), 'missing', {})

    def test_inline_validation_requires_content(self):
        with self.assertRaisesRegex(ValueError, '不能为空'):
            template_service.validate_inline({})


class SearchServiceTests(SimpleTestCase):
    def test_unsupported_search_type_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '搜索类型'):
            search_service.validate_options('FTS5', 'LATEST_VALID_RUNNING')

    def test_unsupported_scope_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '搜索作用域'):
            search_service.validate_options('AUTO', 'EVERYTHING')

    def test_saved_search_requires_name_and_query(self):
        with self.assertRaisesRegex(ValueError, '不能为空'):
            search_service.create_saved(
                None,
                {'search_type': 'AUTO', 'scope': 'LATEST_VALID_RUNNING', 'name': ''},
                'tester',
            )

    def test_updating_missing_saved_search_raises_lookup_error(self):
        class EmptyCursor:
            rowcount = 0

        class EmptyConn:
            def execute(self, sql, params=()):
                return EmptyCursor()

        with self.assertRaisesRegex(LookupError, '不存在'):
            search_service.update_saved(
                EmptyConn(), 'missing',
                {'name': 'x', 'query': 'vlan', 'search_type': 'AUTO', 'scope': 'LATEST_VALID_RUNNING'},
                'tester',
            )


class TextfsmServiceTests(SimpleTestCase):
    def test_filename_is_generated_from_platform_and_command(self):
        filename = textfsm_service._filename_from_payload({
            'platform': 'cisco_ios', 'command': 'show vlan brief',
        })
        self.assertEqual(filename, 'cisco_ios_show_vlan_brief.textfsm')

    def test_filename_requires_platform_and_command(self):
        with self.assertRaisesRegex(ValueError, 'filename'):
            textfsm_service._filename_from_payload({})

    def test_template_test_requires_content_and_sample(self):
        with self.assertRaisesRegex(ValueError, '模板内容'):
            textfsm_service.test_template('', 'sample')
        with self.assertRaisesRegex(ValueError, '样本输出'):
            textfsm_service.test_template('Value VLAN_ID (\\d+)', '')

    def test_auto_generate_requires_sample(self):
        with self.assertRaisesRegex(ValueError, '样本输出'):
            textfsm_service.auto_generate(' ')


class EngineExceptionMappingTests(SimpleTestCase):
    def test_file_exists_maps_to_conflict(self):
        mapped = translate_engine_exception(FileExistsError('同名模板已存在'))
        self.assertIsInstance(mapped, NetopsConflict)
        self.assertEqual(mapped.status_code, 409)

    def test_permission_error_maps_to_denied(self):
        self.assertIsInstance(
            translate_engine_exception(PermissionError('只读模板')), PermissionDenied,
        )