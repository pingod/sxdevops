"""配置备份统计的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import backup_stats
from netops.config.views import ConfigBackupStatsView, _bounded_query_int


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class StatsConn:
    """按 SQL 特征返回预设行，记录执行的语句。"""

    def __init__(self, rules):
        self.rules = list(rules)
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        for predicate, rows in self.rules:
            if predicate(sql):
                return FakeCursor(rows(sql) if callable(rows) else rows)
        raise AssertionError(f'未匹配到 SQL: {sql[:120]}')


def _ledger_rule(total, success, failed, skipped, scheduled, manual):
    def predicate(sql):
        return 'config_backup_run_devices' in sql and 'COUNT(*) AS total' in sql

    return predicate, [{
        'total': total, 'success_count': success, 'failed_count': failed,
        'skipped_count': skipped, 'scheduled_count': scheduled,
        'manual_count': manual,
    }]


def _snapshot_count_rule(scheduled, manual, total):
    """按出现顺序返回三个快照计数查询。"""
    state = {'calls': 0}

    def predicate(sql):
        if 'FROM config_snapshots cs' not in sql or 'COUNT(*) AS c' not in sql:
            return False
        if 'COUNT(DISTINCT' in sql:
            return False
        state['calls'] += 1
        return True

    rows_by_call = [
        [{'c': total}],
        [{'c': scheduled}],
        [{'c': manual}],
    ]

    def resolve(sql):
        return rows_by_call[min(state['calls'] - 1, 2)]

    return predicate, resolve


class BackupStatsServiceTests(SimpleTestCase):
    def _now(self):
        return datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)

    def test_ledger_takes_precedence_for_today(self):
        conn = StatsConn([
            _ledger_rule(12, 9, 2, 1, 8, 4),
            (lambda sql: 'COUNT(DISTINCT cs.device_id)' in sql, [{'c': 3}]),
            (lambda sql: 'COALESCE(SUM(cs.size)' in sql, [{'s': 2048}]),
            (
                lambda sql: (
                    'FROM config_snapshots cs' in sql
                    and 'COUNT(*) AS c' in sql
                    and 'COUNT(*) AS cnt' not in sql
                ),
                [{'c': 30}],
            ),
            (lambda sql: 'GROUP BY SUBSTR' in sql, [
                {'day': '2026-12-01', 'trigger_kind': 'scheduled', 'cnt': 5},
                {'day': '2026-12-01', 'trigger_kind': 'manual', 'cnt': 1},
                {'day': '2026-12-02', 'trigger_kind': 'scheduled', 'cnt': 3},
            ]),
            (lambda sql: 'ORDER BY d.hostname' in sql, [{
                'id': 'device-1', 'hostname': 'sw-1', 'ip_address': '192.0.2.10',
                'platform': 'ios', 'status': 'online',
            }]),
            (
                lambda sql: (
                    'FROM devices d' in sql
                    and 'COUNT(*) AS c' in sql
                    and 'config_backup_run_devices' not in sql
                    and 'ORDER BY d.hostname' not in sql
                ),
                [{'c': 1}],
            ),
            (lambda sql: 'GROUP BY cs.device_id' in sql, [
                {'device_id': 'device-1', 'cnt': 4, 'latest': '2026-12-02T08:00:00+00:00'},
            ]),
            (lambda sql: 'cs2.timestamp' in sql, [
                {'device_id': 'device-1', 'trigger_kind': 'scheduled'},
            ]),
            (lambda sql: 'ORDER BY cs.timestamp DESC' in sql, [{
                'id': 'snap-1', 'device_id': 'device-1', 'hostname': 'sw-1',
                'vendor': 'VendorA', 'timestamp': '2026-12-02T08:00:00+00:00',
                'trigger_kind': 'scheduled', 'author': 'system', 'tag': '', 'size': 512,
            }]),
        ])

        payload = backup_stats.build_backup_stats(conn, now=self._now())

        self.assertEqual(payload['today_source'], 'ledger')
        self.assertEqual(payload['today'], {
            'total': 12, 'scheduled': 8, 'manual': 4,
            'success': 9, 'failed': 2, 'skipped': 1, 'unobserved': 0,
        })
        self.assertEqual(payload['total_snapshots'], 30)
        self.assertEqual(payload['total_devices_backed'], 3)
        self.assertEqual(payload['storage_bytes'], 2048)
        self.assertEqual(payload['device_stats_total'], 1)
        self.assertEqual(payload['device_stats'][0]['backup_count'], 4)
        self.assertEqual(payload['device_stats'][0]['last_trigger'], 'scheduled')
        self.assertEqual(payload['recent_backups'][0]['trigger'], 'scheduled')
        self.assertEqual(payload['recent_backups'][0]['size'], 512)
        self.assertEqual(payload['history_days'], 7)
        self.assertEqual(payload['generated_at'], '2026-12-02T09:30:00+00:00')

    def test_daily_history_buckets_unknown_triggers_as_other(self):
        conn = StatsConn([
            (lambda sql: 'GROUP BY SUBSTR' in sql, [
                {'day': '2026-12-01', 'trigger_kind': 'scheduled', 'cnt': 2},
                {'day': '2026-12-01', 'trigger_kind': 'template_push', 'cnt': 1},
                {'day': '', 'trigger_kind': 'manual', 'cnt': 9},
            ]),
        ])
        rows = backup_stats._daily_history(conn, '2026-11-25T00:00:00+00:00')
        self.assertEqual(rows, [{
            'date': '2026-12-01', 'scheduled': 2, 'manual': 0, 'other': 1, 'total': 3,
        }])

    def test_fallback_to_snapshots_when_ledger_empty(self):
        state = {'snapshot_calls': 0}

        def snapshot_count(sql):
            if 'FROM config_snapshots cs' not in sql or 'COUNT(*) AS c' not in sql:
                return False
            if 'COUNT(DISTINCT' in sql:
                return False
            state['snapshot_calls'] += 1
            return True

        def snapshot_rows(sql):
            # 顺序：总数、scheduled、manual
            return [
                [{'c': 6}], [{'c': 4}], [{'c': 2}],
            ][min(state['snapshot_calls'] - 1, 2)]

        conn = StatsConn([
            _ledger_rule(0, 0, 0, 0, 0, 0),
            (snapshot_count, snapshot_rows),
            (lambda sql: 'COUNT(DISTINCT cs.device_id)' in sql, [{'c': 2}]),
            (lambda sql: 'COALESCE(SUM(cs.size)' in sql, [{'s': 0}]),
            (lambda sql: "d.status = 'online'" in sql, [
                {'id': 'device-1'}, {'id': 'device-2'}, {'id': 'device-3'},
            ]),
            (lambda sql: 'SELECT DISTINCT cs.device_id AS device_id' in sql, [
                {'device_id': 'device-1'}, {'device_id': 'device-2'},
            ]),
            (lambda sql: 'ORDER BY d.hostname' in sql, []),
            (lambda sql: 'FROM devices d' in sql and 'COUNT(*) AS c' in sql, [{'c': 0}]),
            (lambda sql: 'GROUP BY cs.device_id' in sql, []),
            (lambda sql: 'cs2.timestamp' in sql, []),
            (lambda sql: 'ORDER BY cs.timestamp DESC' in sql, []),
            (lambda sql: 'GROUP BY SUBSTR' in sql, []),
        ])

        payload = backup_stats.build_backup_stats(conn, now=self._now())

        self.assertEqual(payload['today_source'], 'snapshot')
        self.assertEqual(payload['today'], {
            'total': 6, 'scheduled': 4, 'manual': 2,
            'success': 6, 'failed': 0, 'skipped': 0, 'unobserved': 1,
        })
        self.assertEqual(payload['device_stats'], [])
        self.assertEqual(payload['recent_backups'], [])
        self.assertEqual(payload['daily_history'], [])

    def test_server_assets_are_excluded_from_every_query(self):
        conn = StatsConn([
            (lambda sql: True, []),
        ])
        try:
            backup_stats.build_backup_stats(conn, now=self._now())
        except (AssertionError, KeyError, TypeError):
            pass
        joined = ' '.join(sql for sql, _params in conn.statements)
        self.assertIn('physical_assets', joined)
        self.assertIn("'server', 'host', 'physical_server'", joined)
        self.assertNotIn('credential', joined.lower())
        self.assertNotIn('password', joined.lower())

    def test_bounded_query_int_rejects_non_integer_and_out_of_range(self):
        params = {'history_days': 'abc'}
        with self.assertRaises(ValidationError):
            _bounded_query_int(params, 'history_days', 7, 1, 30, 'history_days')
        with self.assertRaises(ValidationError):
            _bounded_query_int({'history_days': '31'}, 'history_days', 7, 1, 30, 'history_days')
        with self.assertRaises(ValidationError):
            _bounded_query_int({'history_days': '0'}, 'history_days', 7, 1, 30, 'history_days')
        self.assertEqual(
            _bounded_query_int({}, 'history_days', 7, 1, 30, 'history_days'), 7,
        )
        self.assertEqual(
            _bounded_query_int({'history_days': '14'}, 'history_days', 7, 1, 30, 'history_days'),
            14,
        )

    def test_backup_stats_route_is_registered(self):
        self.assertEqual(
            reverse('netops-config-backup-stats'), '/api/netops/backup-stats/',
        )

    def test_device_offset_is_bounded_to_zero(self):
        with self.assertRaises(ValidationError):
            _bounded_query_int(
                {'device_offset': '-1'}, 'device_offset', 0, 0, 1_000_000, 'device_offset',
            )


class BackupStatsViewTests(SimpleTestCase):
    def _view(self, params):
        request = SimpleNamespace(query_params=params)
        view = ConfigBackupStatsView()
        view.request = request
        return view

    def test_view_requires_config_view_permission(self):
        self.assertEqual(
            ConfigBackupStatsView.required_permissions, ('netops.config.view',),
        )
        self.assertEqual(ConfigBackupStatsView.netops_module, 'config')

    def test_view_passes_bounded_params_and_returns_payload(self):
        payload = {'today': {'total': 0}, 'daily_history': []}
        view = self._view({
            'history_days': '14', 'recent_limit': '5',
            'device_limit': '50', 'device_offset': '100',
        })
        with mock.patch.object(backup_stats, 'build_backup_stats', return_value=payload) as call, \
                mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
            response = view.get(view.request)

        self.assertEqual(response.data, payload)
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['history_days'], 14)
        self.assertEqual(kwargs['recent_limit'], 5)
        self.assertEqual(kwargs['device_limit'], 50)
        self.assertEqual(kwargs['device_offset'], 100)

    def test_view_rejects_out_of_range_param_before_querying(self):
        view = self._view({'recent_limit': '51'})
        with mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
            with self.assertRaises(ValidationError):
                view.get(view.request)

    def test_view_translates_engine_exception(self):
        view = self._view({})
        with mock.patch.object(
            backup_stats, 'build_backup_stats', side_effect=ValueError('bad stats'),
        ), mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
            with self.assertRaises(ValidationError) as ctx:
                view.get(view.request)
        self.assertIn('bad stats', str(ctx.exception.detail))
