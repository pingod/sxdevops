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
    drift_notifications,
    drift_service,
    push_service,
    runner,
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
            'compliance', 'global-vars',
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

    def test_create_template_passes_variable_schema_to_quality_score(self):
        schema = [{'name': 'vlan_id', 'label': 'VLAN ID'}]
        captured = {}

        class Conn:
            def execute(self, sql, params=()):
                return None

            def commit(self):
                pass

        def score(definition, value):
            captured['schema'] = value
            return {'score': 90}

        center = {
            'normalize_template_definition': lambda content, variable_schema=None, example_values=None: (
                schema, {'vlan_id': 100},
            ),
            'json_value': lambda raw, fallback: fallback,
            'checksum': lambda content: 'hash',
            'template_quality_score': score,
        }
        with mock.patch.object(template_service, '_center', return_value=center), \
                mock.patch.object(
                    template_service, '_validate_definition',
                    return_value=('cisco', 'cisco_ios', {'risk_level': 'low'}),
                ):
            result = template_service.create_template(Conn(), {
                'name': 'vlan',
                'description': 'VLAN 模板',
                'content': 'vlan {{ vlan_id }}',
                'example_values': {'vlan_id': 100},
            }, actor='tester')

        self.assertEqual(result['version'], '1.0')
        self.assertEqual(captured['schema'], schema)


def _template_row(**overrides):
    row = {
        'id': 'template-1',
        'name': 'vlan',
        'type': 'Jinja2',
        'category': 'custom',
        'vendor': 'cisco',
        'content': 'vlan {{ vlan_id }}',
        'rollback': 'no vlan {{ vlan_id }}',
        'last_used': '',
        'description': '',
        'platform_family': 'cisco_ios',
        'software_version': '',
        'official_reference': '',
        'validation_status': 'draft',
        'code': 'custom-1',
        'source_type': 'custom',
        'risk_level': 'low',
        'status': 'draft',
        'current_version': '1.0',
        'is_official': 0,
        'created_by': 'alice',
        'created_at': '2026-11-30T00:00:00+00:00',
        'updated_at': '2026-11-30T00:00:00+00:00',
        'variable_schema_json': '[{"name": "vlan_id"}]',
        'example_values_json': '{"vlan_id": 100}',
        'usage_notes': '',
        'risk_notes': '',
        'tags_json': '[]',
        'favorite_count': 0,
        'use_count': 0,
        'quality_score': 80,
    }
    row.update(overrides)
    return row


def _version_row(**overrides):
    row = {
        'id': 'version-1',
        'template_id': 'template-1',
        'version': '1.0',
        'source': 'create',
        'rollback_source': '',
        'variable_schema_json': '[{"name": "vlan_id"}]',
        'example_values_json': '{"vlan_id": 100}',
        'render_options_json': '{}',
        'change_summary': '',
        'checksum': 'abc',
        'status': 'draft',
        'created_by': 'alice',
        'created_at': '2026-11-30T00:00:00+00:00',
        'published_at': '',
        'name': 'vlan',
        'content': 'vlan {{ vlan_id }}',
        'rollback': 'no vlan {{ vlan_id }}',
        'published_by': '',
    }
    row.update(overrides)
    return row


class TemplateVersionTests(SimpleTestCase):
    def test_create_version_bumps_minor_and_returns_to_draft(self):
        conn = ReportConn(
            _template_row(status='published', current_version='1.0'),
            [{'version': '1.0'}],
            None,
            None,
        )
        result = template_service.create_version(conn, 'template-1', {}, actor='bob')
        self.assertEqual(result['version'], '1.1')
        insert_sql, insert_params = conn.statements[2]
        self.assertIn('config_template_versions', insert_sql)
        self.assertIn('draft', insert_params)
        update_sql, update_params = conn.statements[3]
        self.assertIn("status = 'draft'", update_sql)
        self.assertEqual(update_params[0], '1.1')
        self.assertEqual(update_params[2], 'template-1')
        self.assertEqual(conn.committed, 1)

    def test_create_version_rejects_pending_template(self):
        conn = ReportConn(_template_row(status='pending_review'))
        with self.assertRaisesRegex(ValueError, '草稿或待审批'):
            template_service.create_version(conn, 'template-1', {}, actor='bob')
        self.assertEqual(len(conn.statements), 1)

    def test_editor_update_requires_draft_status(self):
        conn = ReportConn(_template_row(status='published'))
        with self.assertRaisesRegex(PermissionError, '非草稿'):
            template_service.update_template(conn, 'template-1', {'name': 'new'}, actor='bob')
        self.assertEqual(len(conn.statements), 1)

    def test_submit_moves_draft_to_pending_review(self):
        conn = ReportConn(
            _template_row(),
            None,
            None,
            _template_row(status='pending_review'),
        )
        definition = {
            'content': 'vlan {{ vlan_id }}',
            'variable_schema_json': '[]',
            'example_values_json': '{}',
            'tags_json': '[]',
        }
        with mock.patch.object(template_service, '_definition', return_value=definition), \
             mock.patch.object(
                 template_service, '_validate_definition',
                 return_value=('cisco', 'cisco_ios', {'risk_level': 'low'}),
             ):
            result = template_service.submit_template(conn, 'template-1', actor='alice')
        self.assertEqual(result['status'], 'pending_review')
        self.assertEqual(result['version'], '1.0')
        version_sql, version_params = conn.statements[1]
        self.assertIn('config_template_versions', version_sql)
        self.assertIn('pending_review', version_params)
        update_sql, update_params = conn.statements[2]
        self.assertIn("status = 'pending_review'", update_sql)
        self.assertEqual(update_params[0], 'low')

    def test_review_approves_and_records_reviewer(self):
        conn = ReportConn(
            _template_row(status='pending_review'),
            None,
            None,
            None,
        )
        result = template_service.review_template(
            conn, 'template-1', 'approve', note='通过', actor='bob',
        )
        self.assertEqual(result['status'], 'approved')
        self.assertEqual(result['version_status'], 'approved')
        review_sql, review_params = conn.statements[1]
        self.assertIn('config_template_reviews', review_sql)
        self.assertEqual(review_params[3], 'approved')
        self.assertEqual(review_params[5], 'bob')
        self.assertEqual(conn.committed, 1)

    def test_review_blocks_creator_and_requires_reject_reason(self):
        conn = ReportConn(_template_row(status='pending_review'))
        with self.assertRaisesRegex(PermissionError, '不能是模板创建人'):
            template_service.review_template(conn, 'template-1', 'approve', actor='alice')
        self.assertEqual(len(conn.statements), 1)
        reject_conn = ReportConn(_template_row(status='pending_review'))
        with self.assertRaisesRegex(ValueError, '填写原因'):
            template_service.review_template(reject_conn, 'template-1', 'reject', actor='bob')

    def test_reject_returns_template_to_draft(self):
        conn = ReportConn(
            _template_row(status='pending_review'),
            None,
            None,
            None,
        )
        result = template_service.review_template(
            conn, 'template-1', 'reject', note='变量命名不规范', actor='bob',
        )
        self.assertEqual(result['status'], 'draft')
        self.assertEqual(result['version_status'], 'rejected')

    def test_publish_marks_version_and_supersedes_previous(self):
        conn = ReportConn(
            _template_row(status='approved'),
            _version_row(status='approved'),
            None,
            None,
            None,
        )
        result = template_service.publish_template(conn, 'template-1', actor='bob')
        self.assertEqual(result['status'], 'published')
        supersede_sql = conn.statements[2][0]
        self.assertIn("status = 'superseded'", supersede_sql)
        publish_sql, publish_params = conn.statements[3]
        self.assertIn("status = 'published'", publish_sql)
        self.assertEqual(publish_params[1], 'bob')
        self.assertEqual(publish_params[2:], ('template-1', '1.0'))
        self.assertEqual(conn.committed, 1)

    def test_publish_requires_approved_status(self):
        conn = ReportConn(_template_row(status='pending_review'))
        with self.assertRaisesRegex(ValueError, '审批通过'):
            template_service.publish_template(conn, 'template-1', actor='bob')

    def test_list_versions_serializes_schema_and_content(self):
        conn = ReportConn(
            _template_row(),
            [
                _version_row(version='1.1', status='draft'),
                _version_row(version='1.0', status='published'),
            ],
        )
        items = template_service.list_versions(conn, 'template-1')
        self.assertEqual([item['version'] for item in items], ['1.1', '1.0'])
        self.assertEqual(items[0]['variable_schema'][0]['name'], 'vlan_id')
        self.assertIn('vlan', items[0]['content'])
        self.assertNotIn('variable_schema_json', items[0])


class DriftNotificationTests(SimpleTestCase):
    def test_policy_defaults_to_disabled(self):
        policy = drift_notifications.get_policy(ReportConn())
        self.assertFalse(policy['enabled'])
        self.assertEqual(policy['cooldown_minutes'], 360)

    def test_policy_rejects_out_of_range_cooldown(self):
        with self.assertRaisesRegex(ValueError, 'cooldown_minutes'):
            drift_notifications.update_policy(ReportConn(), {'cooldown_minutes': 1}, actor='bob')

    def test_update_policy_persists_flags(self):
        conn = ReportConn(
            None,
            {
                'enabled': 1, 'cooldown_minutes': 120, 'notify_on_recovery': 1,
                'updated_by': 'bob', 'updated_at': '2026-11-30T04:00:00+00:00',
            },
        )
        policy = drift_notifications.update_policy(
            conn, {'enabled': True, 'cooldown_minutes': 120, 'notify_on_recovery': True},
            actor='bob',
        )
        self.assertTrue(policy['enabled'])
        self.assertTrue(policy['notify_on_recovery'])
        insert_sql, insert_params = conn.statements[0]
        self.assertIn('config_drift_notification_policy', insert_sql)
        self.assertEqual(insert_params[:3], (1, 120, 1))
        self.assertEqual(conn.committed, 1)

    def test_notify_event_skips_when_disabled(self):
        result = drift_notifications.notify_event(ReportConn({'enabled': 0}), {
            'event_type': 'drifted', 'device_id': 'device-1',
        })
        self.assertEqual(result['reason'], 'disabled')

    def test_notify_event_skips_recovery_when_disabled(self):
        conn = ReportConn({
            'enabled': 1, 'cooldown_minutes': 60, 'notify_on_recovery': 0,
        })
        result = drift_notifications.notify_event(conn, {
            'event_type': 'recovered', 'device_id': 'device-1',
        })
        self.assertEqual(result['reason'], 'recovery_disabled')

    def test_notify_event_respects_cooldown(self):
        recent = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        conn = ReportConn(
            {'enabled': 1, 'cooldown_minutes': 60, 'notify_on_recovery': 0},
            {'notified_at': recent},
        )
        result = drift_notifications.notify_event(conn, {
            'event_type': 'drifted', 'device_id': 'device-1',
        })
        self.assertEqual(result['reason'], 'cooldown')
        self.assertEqual(len(conn.statements), 2)

    def test_notify_event_sends_and_logs(self):
        conn = ReportConn(
            {'enabled': 1, 'cooldown_minutes': 60, 'notify_on_recovery': 0},
            None,
            None,
        )
        with mock.patch(
            'netops.engine.services.notification_service.automatic_notifications_enabled',
            return_value=True,
        ), mock.patch(
            'netops.engine.services.notification_service.dispatch_to_all_users',
            return_value=[{'platform': 'feishu', 'success': True}],
        ):
            result = drift_notifications.notify_event(conn, {
                'event_type': 'drifted', 'device_id': 'device-1',
                'hostname': 'sw01', 'added_lines': 1, 'removed_lines': 2,
                'changed_lines': 3, 'baseline_source': 'previous',
            })
        self.assertTrue(result['sent'])
        log_sql, log_params = conn.statements[-1]
        self.assertIn('config_drift_notification_log', log_sql)
        self.assertEqual(log_params[1:4], ('device-1', 'sw01', 'drifted'))
        self.assertEqual(conn.committed, 1)

    def test_build_alert_marks_recovery(self):
        alert = drift_notifications.build_alert({
            'event_type': 'recovered', 'device_id': 'device-1', 'hostname': 'sw01',
        })
        self.assertIn('已恢复', alert['title'])
        self.assertEqual(alert['severity'], 'info')
        self.assertEqual(alert['link'], '/netops/config/drift')

    def test_list_log_parses_results(self):
        conn = ReportConn([{
            'id': 'log-1', 'device_id': 'device-1', 'hostname': 'sw01',
            'event_type': 'drifted', 'notified_at': '2026-11-30T04:00:00+00:00',
            'results_json': '[{"platform": "feishu", "success": true}]',
        }])
        items = drift_notifications.list_log(conn)
        self.assertEqual(items[0]['results'][0]['platform'], 'feishu')
        self.assertNotIn('results_json', items[0])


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


class _ConnCtx:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc_info):
        return False


class _QueueCursor:
    def __init__(self, result=None):
        self._result = result

    def fetchone(self):
        if isinstance(self._result, list):
            return self._result[0] if self._result else None
        return self._result

    def fetchall(self):
        if isinstance(self._result, list):
            return list(self._result)
        return []


class _QueueConn:
    """按调用顺序返回预置结果，记录 SQL 与提交次数。"""

    def __init__(self, *results):
        self._results = list(results)
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((' '.join(str(sql).split()), params))
        result = self._results.pop(0) if self._results else None
        return _QueueCursor(result)

    def commit(self):
        self.commits += 1


class BackupQueueTests(SimpleTestCase):
    def _patch_conn(self, conn):
        return mock.patch.object(runner, 'engine_connection', lambda: _ConnCtx(conn))

    def test_enqueue_writes_queued_run(self):
        conn = _QueueConn()
        with self._patch_conn(conn):
            result = runner.enqueue_backup_run('run-1', policy_id='policy-1', author='alice')

        self.assertEqual(result['status'], 'queued')
        sql, params = conn.statements[0]
        self.assertIn("'queued'", sql)
        self.assertIn('queued_at', sql)
        self.assertEqual(params[:4], ('run-1', 'manual', 'alice', 'policy-1'))
        self.assertTrue(params[4])
        self.assertEqual(conn.commits, 1)

    def test_cancel_queued_run_marks_cancelled(self):
        conn = _QueueConn({'status': 'queued'})
        result = runner.cancel_backup_run(conn, 'run-1', actor='alice')

        self.assertEqual(result['status'], 'cancelled')
        sql, params = conn.statements[1]
        self.assertIn("status = 'cancelled'", sql)
        self.assertEqual(params[1], 'alice')
        self.assertEqual(conn.commits, 1)

    def test_cancel_running_run_registers_request(self):
        conn = _QueueConn({'status': 'running'})
        result = runner.cancel_backup_run(conn, 'run-1', actor='bob')

        self.assertEqual(result['status'], 'cancelling')
        sql, _params = conn.statements[1]
        self.assertIn('cancel_requested = 1', sql)

    def test_cancel_finished_run_rejected(self):
        conn = _QueueConn({'status': 'completed'})
        with self.assertRaisesRegex(ValueError, '无法取消'):
            runner.cancel_backup_run(conn, 'run-1', actor='alice')

    def test_claim_run_uses_skip_locked_and_commits(self):
        conn = _QueueConn({
            'id': 'run-1', 'policy_id': 'policy-1',
            'author': 'alice', 'trigger': 'manual',
        })
        row = runner.claim_next_run(conn, current_worker='worker-a')

        self.assertEqual(row['id'], 'run-1')
        sql, params = conn.statements[0]
        self.assertIn('FOR UPDATE SKIP LOCKED', sql)
        self.assertEqual(params[2], 'worker-a')
        self.assertEqual(conn.commits, 1)

    def test_recover_stale_runs_marks_queue_and_run_timeouts(self):
        now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
        conn = _QueueConn([
            {
                'id': 'queued-old', 'status': 'queued',
                'queued_at': '2026-12-01T10:00:00+00:00',
                'started_at': '', 'heartbeat_at': '', 'worker_id': '',
            },
            {
                'id': 'running-old', 'status': 'running',
                'queued_at': '2026-12-01T03:00:00+00:00',
                'started_at': '2026-12-01T03:00:00+00:00',
                'heartbeat_at': '2026-12-01T04:00:00+00:00', 'worker_id': 'worker-a',
            },
            {
                'id': 'running-fresh', 'status': 'running',
                'queued_at': '2026-12-01T11:50:00+00:00',
                'started_at': '2026-12-01T11:50:00+00:00',
                'heartbeat_at': '2026-12-01T11:55:00+00:00', 'worker_id': 'worker-a',
            },
            {
                'id': 'own-running', 'status': 'running',
                'queued_at': '2026-12-01T01:00:00+00:00',
                'started_at': '2026-12-01T01:00:00+00:00',
                'heartbeat_at': '2026-12-01T01:00:00+00:00', 'worker_id': 'worker-current',
            },
        ])
        recovered = runner.recover_stale_runs(
            conn, now=now, current_worker='worker-current',
        )

        self.assertEqual(recovered, 2)
        updates = [params for sql, params in conn.statements if 'SET status' in sql]
        self.assertEqual(len(updates), 2)
        self.assertIn('排队超时', updates[0][1])
        self.assertIn('执行超时', updates[1][1])

    def test_recover_orphaned_runs_marks_other_workers_failed(self):
        conn = _QueueConn([{'id': 'run-old'}])
        recovered = runner.recover_orphaned_runs(conn, current_worker='worker-new')

        self.assertEqual(recovered, 1)
        sql, params = conn.statements[1]
        self.assertIn('SET status', sql)
        self.assertIn('worker 重启', params[1])

    def test_finalize_turns_completed_cancelled_request_into_cancelled(self):
        conn = _QueueConn({'status': 'completed', 'cancel_requested': 1})
        runner.finalize_run(conn, 'run-1')

        sql, params = conn.statements[1]
        self.assertIn("status = 'cancelled'", sql)
        self.assertEqual(params[0], 'run-1')

    def test_finalize_marks_unfinished_run_failed(self):
        conn = _QueueConn({'status': 'running', 'cancel_requested': 0})
        runner.finalize_run(conn, 'run-1')

        sql, params = conn.statements[1]
        self.assertIn("status = 'failed'", sql)
        self.assertIn('引擎未写入最终状态', params[1])


class EngineExceptionMappingTests(SimpleTestCase):
    def test_file_exists_maps_to_conflict(self):
        mapped = translate_engine_exception(FileExistsError('同名模板已存在'))
        self.assertIsInstance(mapped, NetopsConflict)
        self.assertEqual(mapped.status_code, 409)

    def test_permission_error_maps_to_denied(self):
        self.assertIsInstance(
            translate_engine_exception(PermissionError('只读模板')), PermissionDenied,
        )

class _PushCursor:
    def __init__(self, rows=None, rowcount=1):
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _PushConn:
    """设备查询返回固定行，其余语句按成功写入处理。"""

    def __init__(self, device=None, rows=None):
        self.device = device
        self.rows = rows or []
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((' '.join(sql.split()), params))
        if 'FROM devices' in sql:
            return _PushCursor([self.device] if self.device else [])
        if 'FROM netops_config_template_push_runs' in sql:
            return _PushCursor(self.rows)
        return _PushCursor([], rowcount=1)

    def commit(self):
        self.commits += 1


class ConfigTemplatePushTests(SimpleTestCase):
    def _template(self, **overrides):
        data = {
            'id': 'tpl-1',
            'name': 'VLAN 模板',
            'status': 'published',
            'current_version': '1.2',
            'variable_schema': [],
        }
        data.update(overrides)
        return data

    def test_push_requires_confirmation(self):
        with self.assertRaisesMessage(ValueError, 'confirm'):
            push_service.push_template(_PushConn(), 'tpl-1', {'device_ids': ['d1']})

    def test_push_rejects_unpublished_template(self):
        conn = _PushConn()
        with mock.patch.object(
            template_service, 'get_template',
            return_value=self._template(status='approved'),
        ):
            with self.assertRaisesMessage(push_service.PushUnsupported, '已发布'):
                push_service.push_template(
                    conn, 'tpl-1', {'device_ids': ['d1'], 'confirm': True},
                )

    def test_push_limits_device_count(self):
        with self.assertRaisesMessage(ValueError, '20'):
            push_service.push_template(
                _PushConn(), 'tpl-1',
                {'device_ids': [f'd{i}' for i in range(21)], 'confirm': True},
            )

    def test_push_rejects_secret_parameters(self):
        template = self._template(variable_schema=[
            {'name': 'password', 'type': 'password', 'is_secret': True},
        ])
        with mock.patch.object(template_service, 'get_template', return_value=template):
            with self.assertRaisesMessage(push_service.PushUnsupported, '敏感参数'):
                push_service.push_template(
                    _PushConn(), 'tpl-1', {'device_ids': ['d1'], 'confirm': True},
                )

    def test_push_rejects_failed_render(self):
        template = self._template()
        with mock.patch.object(template_service, 'get_template', return_value=template), \
                mock.patch.object(
                    template_service, 'render',
                    return_value={'success': False, 'errors': [{'message': 'x'}]},
                ):
            with self.assertRaisesMessage(push_service.PushUnsupported, '渲染'):
                push_service.push_template(
                    _PushConn(), 'tpl-1', {'device_ids': ['d1'], 'confirm': True},
                )

    def test_push_runs_each_device_and_records_history(self):
        conn = _PushConn(device={
            'id': 'd1', 'hostname': 'sw-1', 'vendor': 'cisco', 'platform': 'cisco_ios',
        })
        rendered = {
            'success': True,
            'errors': [],
            'rendered_output': 'vlan 100\n name test',
            'risk_level': 'low',
        }
        with mock.patch.object(
            template_service, 'get_template', return_value=self._template(),
        ), mock.patch.object(template_service, 'render', return_value=rendered), \
                mock.patch.object(
                    push_service, '_push_one',
                    return_value={'platform': 'cisco_ios', 'saved': True},
                ) as push_one:
            result = push_service.push_template(
                conn, 'tpl-1',
                {'device_ids': ['d1', 'd2'], 'confirm': True, 'save': True},
                actor='tester',
            )

        self.assertEqual(push_one.call_count, 2)
        self.assertEqual(result['succeeded'], 2)
        self.assertEqual(result['failed'], 0)
        self.assertEqual(result['save'], True)
        self.assertEqual(len(result['rendered_hash']), 64)
        inserts = [item for item in conn.statements if 'INSERT INTO netops_config_template_push_runs' in item[0]]
        updates = [item for item in conn.statements if item[0].startswith('UPDATE netops_config_template_push_runs')]
        self.assertEqual(len(inserts), 2)
        self.assertEqual(len(updates), 2)
        self.assertIn('tpl-1', inserts[0][1])
        self.assertTrue(any('success' in item[1] for item in updates))

    def test_push_failure_is_isolated_per_device(self):
        conn = _PushConn(device={'id': 'd1', 'hostname': 'sw-1'})
        rendered = {'success': True, 'errors': [], 'rendered_output': 'vlan 100'}
        with mock.patch.object(
            template_service, 'get_template', return_value=self._template(),
        ), mock.patch.object(template_service, 'render', return_value=rendered), \
                mock.patch.object(
                    push_service, '_push_one',
                    side_effect=[RuntimeError('ssh 超时'), {'saved': False}],
                ):
            result = push_service.push_template(
                conn, 'tpl-1', {'device_ids': ['d1', 'd2'], 'confirm': True},
            )

        self.assertEqual(result['succeeded'], 1)
        self.assertEqual(result['failed'], 1)
        self.assertEqual(result['items'][0]['error'], 'ssh 超时')
        failed_updates = [
            item for item in conn.statements
            if item[0].startswith('UPDATE netops_config_template_push_runs') and 'failed' in item[1]
        ]
        self.assertEqual(len(failed_updates), 1)

    def test_push_marks_missing_device_failed(self):
        conn = _PushConn(device=None)
        rendered = {'success': True, 'errors': [], 'rendered_output': 'vlan 100'}
        with mock.patch.object(
            template_service, 'get_template', return_value=self._template(),
        ), mock.patch.object(template_service, 'render', return_value=rendered):
            result = push_service.push_template(
                conn, 'tpl-1', {'device_ids': ['missing'], 'confirm': True},
            )

        self.assertEqual(result['failed'], 1)
        self.assertIn('设备不存在', result['items'][0]['error'])
        self.assertFalse(any('INSERT INTO netops_config_template_push_runs' in item[0] for item in conn.statements))

    def test_push_one_saves_configuration(self):
        class FakeDriver:
            def __init__(self):
                self.configs = []
                self.commands = []

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def send_config(self, lines):
                self.configs = lines
                return mock.Mock(success=True, error='')

            def send_command(self, command):
                self.commands.append(command)
                return mock.Mock(success=True, error='')

        driver = FakeDriver()
        with mock.patch.object(
            push_service, '_connection_info',
            return_value={'ip_address': '10.0.0.1', 'platform': 'cisco_ios'},
        ), mock.patch(
            'netops.engine.drivers.factory.DriverFactory.get_driver',
            return_value=driver,
        ):
            outcome = push_service._push_one(
                {'id': 'd1'}, ['vlan 100'], save=True,
            )

        self.assertEqual(driver.configs, ['vlan 100'])
        self.assertEqual(driver.commands, ['write memory'])
        self.assertEqual(outcome['platform'], 'cisco_ios')
        self.assertTrue(outcome['saved'])

    def test_push_one_rejects_unsupported_save_platform(self):
        with mock.patch.object(
            push_service, '_connection_info',
            return_value={'ip_address': '10.0.0.1', 'platform': 'unknown_os'},
        ):
            with self.assertRaisesMessage(push_service.PushUnsupported, '保存启动配置'):
                push_service._push_one({'id': 'd1'}, ['x'], save=True)

    def test_list_push_runs_returns_rows_and_validates_limit(self):
        conn = _PushConn(rows=[{'id': 'r1', 'status': 'success'}])
        result = push_service.list_push_runs(conn, 'tpl-1', limit='10')
        self.assertEqual(result['items'][0]['id'], 'r1')
        with self.assertRaisesMessage(ValueError, 'limit'):
            push_service.list_push_runs(conn, 'tpl-1', limit='abc')

    def test_push_one_backs_up_and_rolls_back_on_failure(self):
        class FakeDriver:
            def __init__(self):
                self.configs = []
                self.commands = []

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def send_config(self, lines):
                self.configs.append(lines)
                if len(self.configs) == 1:
                    return mock.Mock(success=False, error='命令被拒绝')
                return mock.Mock(success=True, error='')

            def send_command(self, command):
                self.commands.append(command)
                if command == 'show running-config':
                    return mock.Mock(
                        success=True, error='',
                        output='interface Gi0/1\n description old\n',
                    )
                return mock.Mock(success=True, error='')

        driver = FakeDriver()
        saved = []
        with mock.patch.object(
            push_service, '_connection_info',
            return_value={'ip_address': '10.0.0.1', 'platform': 'cisco_ios'},
        ), mock.patch(
            'netops.engine.drivers.factory.DriverFactory.get_driver',
            return_value=driver,
        ):
            with self.assertRaises(push_service.PushFailed) as caught:
                push_service._push_one(
                    {'id': 'd1'}, ['vlan 100'], save=True,
                    backup=True, rollback=True,
                    snapshot_callback=lambda content: saved.append(content) or 'snap-1',
                )
        outcome = caught.exception.outcome
        self.assertEqual(outcome['rollback_status'], 'success')
        self.assertEqual(outcome['backup_snapshot_id'], 'snap-1')
        self.assertEqual(len(outcome['backup_hash']), 64)
        self.assertGreaterEqual(outcome['diff_added'], 1)
        self.assertEqual(len(saved), 1)
        self.assertIn('description old', saved[0])
        self.assertEqual(driver.configs[0], ['vlan 100'])
        self.assertIn('description old', driver.configs[1][1])

    def test_push_template_passes_backup_flags(self):
        conn = _PushConn(device={
            'id': 'd1', 'hostname': 'sw-1', 'vendor': 'cisco', 'platform': 'cisco_ios',
        })
        rendered = {'success': True, 'errors': [], 'rendered_output': 'vlan 100'}
        with mock.patch.object(
            template_service, 'get_template', return_value=self._template(),
        ), mock.patch.object(template_service, 'render', return_value=rendered), \
                mock.patch.object(
                    push_service, '_push_one', return_value={'saved': False},
                ) as push_one:
            result = push_service.push_template(
                conn, 'tpl-1',
                {'device_ids': ['d1'], 'confirm': True, 'backup': False, 'rollback': False},
            )
        self.assertTrue(push_one.call_args.kwargs['backup'] is False)
        self.assertTrue(push_one.call_args.kwargs['rollback'] is False)
        self.assertFalse(result['backup'])
        self.assertFalse(result['rollback'])

    def test_push_backup_snapshot_insert_matches_columns(self):
        conn = _PushConn()
        metadata = {
            'integrity_status': 'verified', 'truncation_reason': '',
            'raw_hash': 'raw', 'normalized_hash': 'norm', 'line_count': 3,
            'section_count': 1, 'lifecycle_status': 'current',
            'normalizer_version': 'v1',
        }
        storage = ('s3', 'cfg-1', 'bucket', 'key', '', 10, 'sha', 'text/plain',
                   'READY', '', 'now')
        with mock.patch(
            'netops.engine.config_backup_runner._config_snapshot_metadata',
            return_value=metadata,
        ), mock.patch(
            'netops.engine.config_backup_runner._storage_columns',
            return_value=storage,
        ), mock.patch(
            'netops.engine.services.config_snapshot_storage.put_snapshot_content',
            return_value=object(),
        ), mock.patch(
            'netops.engine.services.storage_service.build_storage_service',
            return_value=object(),
        ):
            snapshot_id = push_service._save_push_backup(
                conn, {'id': 'd1', 'hostname': 'sw-1', 'vendor': 'cisco'},
                'vlan 100\n', 'tester',
            )
        self.assertTrue(snapshot_id.startswith('snap-'))
        insert = [item for item in conn.statements if 'INSERT INTO config_snapshots' in item[0]][0]
        self.assertEqual(insert[1][0], snapshot_id)
        self.assertEqual(len(insert[1]), 31)
        self.assertEqual(conn.commits, 1)

    def test_push_permissions(self):
        from netops.config.wave2_views import ConfigTemplateViewSet

        self.assertEqual(ConfigTemplateViewSet.rbac_permissions['push'], 'netops.config.manage')
        self.assertEqual(ConfigTemplateViewSet.rbac_permissions['push_runs'], 'netops.config.view')
