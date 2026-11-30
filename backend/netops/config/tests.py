"""配置备份、Diff、漂移、模板、搜索与 TextFSM 的单元测试（不访问 nexora 数据库）。"""
import os
from datetime import datetime, timezone

from django.test import SimpleTestCase
from rest_framework.exceptions import PermissionDenied

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import diff_service, drift_service, search_service, template_service, textfsm_service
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