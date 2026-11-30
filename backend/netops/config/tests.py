"""Wave 1 配置备份与策略的单元测试（不访问 nexora 数据库）。"""
from datetime import datetime, timezone

from django.test import SimpleTestCase

from netops.config.jobs import is_policy_due
from netops.config.urls import router
from netops.config.views import POLICY_FIELDS, _policy_payload, _safe_filename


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
        self.assertEqual(prefixes, {'snapshots', 'backup-runs', 'backup-policies'})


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