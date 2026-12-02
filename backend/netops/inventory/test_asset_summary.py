"""物理资产概览接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import asset_summary
from netops.inventory.asset_views import AssetSummaryView


@contextmanager
def _connection(conn):
    yield conn


class _Result:
    def __init__(self, rows=None, row=None):
        self._rows = list(rows or [])
        self._row = row

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._row


class _FakeConn:
    """按 SQL 特征返回预设结果，并记录语句。"""

    def __init__(self, rules):
        self.rules = list(rules)
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        for predicate, result in self.rules:
            if predicate(sql):
                return result(sql) if callable(result) else result
        raise AssertionError(f'未匹配到 SQL: {sql[:120]}')


def _rule(fragment):
    return lambda sql: fragment in sql


def _summary_conn(**overrides):
    total = overrides.get('total', 12)

    def is_total(sql):
        return 'SELECT COUNT(*) AS cnt FROM physical_assets pa' in sql and 'GROUP BY' not in sql

    def is_warranty(sql):
        return (
            "WHERE COALESCE(pa.warranty_expiry, '') <> ''" in sql
            and 'GROUP BY' not in sql
        )

    rules = [
        (is_warranty, _Result(row={'cnt': overrides.get('warranty', 3)})),
        (is_total, _Result(row={'cnt': total})),
        (_rule("pa.asset_type, ''), 'other') AS key"),
         _Result(rows=[
             {'key': 'server', 'cnt': 5},
             {'key': 'network_device', 'cnt': 7},
         ])),
        (_rule('SELECT pa.status AS key'),
         _Result(rows=[{'key': 'active', 'cnt': 10}, {'key': '', 'cnt': 2}])),
        (_rule('COUNT(DISTINCT pa.id) AS cnt'),
         _Result(rows=[
             {'online_status': 'online', 'platform': 'cisco_ios', 'severity': 'healthy', 'cnt': 6},
             {'online_status': 'offline', 'platform': 'cisco_ios', 'severity': 'critical', 'cnt': 1},
             {'online_status': 'pending', 'platform': 'unknown', 'severity': 'warning', 'cnt': 1},
             {'online_status': 'online', 'platform': 'unknown', 'severity': 'unexpected', 'cnt': 1},
         ])),
        (_rule('SELECT pa.vendor AS key'),
         _Result(rows=[{'key': 'VendorA', 'cnt': 4}, {'key': '', 'cnt': 1}])),
        (_rule("'unassigned') AS key"),
         _Result(rows=[{'key': 'Site A', 'cnt': 8}, {'key': 'unassigned', 'cnt': 2}])),
        (_rule('SELECT pa.department AS key'),
         _Result(rows=[{'key': 'Ops', 'cnt': 5}])),
    ]
    return _FakeConn(rules)


class AssetSummaryServiceTests(SimpleTestCase):
    def _now(self):
        return datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)

    def test_normalize_soon_days_defaults_and_bounds(self):
        self.assertEqual(asset_summary.normalize_soon_days(None), 90)
        self.assertEqual(asset_summary.normalize_soon_days('30'), 30)
        with self.assertRaises(ValueError):
            asset_summary.normalize_soon_days('abc')
        for bad in ('0', '366', '-5'):
            with self.assertRaises(ValueError):
                asset_summary.normalize_soon_days(bad)

    def test_build_summary_counts_and_groups(self):
        conn = _summary_conn()
        payload = asset_summary.build_summary(conn, soon_days=90, now=self._now())

        self.assertEqual(payload['total'], 12)
        self.assertEqual(payload['by_type'], {'server': 5, 'network_device': 7})
        self.assertEqual(payload['by_status'], {'active': 10})
        self.assertEqual(payload['warranty_expiring_soon'], 3)
        self.assertEqual(payload['warranty_soon_days'], 90)
        self.assertEqual(payload['by_online_status'], {'online': 7, 'offline': 1, 'pending': 1})
        self.assertEqual(payload['by_platform'], {'cisco_ios': 7, 'unknown': 2})
        self.assertEqual(
            payload['by_severity'],
            {'critical': 1, 'major': 0, 'warning': 1, 'healthy': 6},
        )
        self.assertEqual(payload['by_vendor'], [{'value': 'VendorA', 'count': 4}])
        self.assertEqual(payload['by_site'][0], {'value': 'Site A', 'count': 8})
        self.assertEqual(payload['by_department'], [{'value': 'Ops', 'count': 5}])
        self.assertEqual(payload['generated_at'], '2026-12-02T09:30:00+00:00')

    def test_build_summary_passes_date_window(self):
        conn = _summary_conn()
        asset_summary.build_summary(conn, soon_days=7, now=self._now())
        window_sql = next(sql for sql, _ in conn.statements if 'pa.warranty_expiry <= ?' in sql)
        self.assertIn('pa.warranty_expiry <= ?', window_sql)
        severity_sql, severity_params = next(
            (sql, params) for sql, params in conn.statements
            if 'COUNT(DISTINCT pa.id) AS cnt' in sql
        )
        self.assertEqual(severity_params, ('2026-12-09', '2026-12-02'))
        self.assertIn('LEFT JOIN devices d ON d.asset_id = pa.id', severity_sql)

    def test_build_summary_never_selects_secret_columns(self):
        conn = _summary_conn()
        asset_summary.build_summary(conn)
        joined = ' '.join(sql for sql, _ in conn.statements).lower()
        for column in ('password', 'snmp_community', 'vault_path', 'fingerprint'):
            self.assertNotIn(column, joined)


class AssetSummaryViewTests(SimpleTestCase):
    def _view(self, params):
        view = AssetSummaryView()
        view.request = SimpleNamespace(query_params=params)
        return view

    def test_view_requires_device_view_permission(self):
        self.assertEqual(
            AssetSummaryView.required_permissions, ('netops.device.view',),
        )
        self.assertEqual(AssetSummaryView.netops_module, 'inventory')

    def test_view_passes_soon_days_and_returns_payload(self):
        payload = {'total': 0}
        view = self._view({'soon_days': '30'})
        with mock.patch.object(asset_summary, 'build_summary', return_value=payload) as call, \
                mock.patch('netops.inventory.asset_views.engine_connection',
                           lambda: _connection(None)):
            response = view.get(view.request)

        self.assertEqual(response.data, payload)
        self.assertEqual(call.call_args.args[1], 30)

    def test_view_rejects_invalid_soon_days_before_querying(self):
        for params in ({'soon_days': 'abc'}, {'soon_days': '0'}, {'soon_days': '400'}):
            view = self._view(params)
            with mock.patch('netops.inventory.asset_views.engine_connection',
                            lambda: _connection(None)):
                with self.assertRaises(ValidationError):
                    view.get(view.request)

    def test_view_translates_engine_exception(self):
        view = self._view({})
        with mock.patch.object(
            asset_summary, 'build_summary', side_effect=ValueError('bad summary'),
        ), mock.patch('netops.inventory.asset_views.engine_connection',
                      lambda: _connection(None)):
            with self.assertRaises(ValidationError) as ctx:
                view.get(view.request)
        self.assertIn('bad summary', str(ctx.exception.detail))

    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-asset-summary'), '/api/netops/assets/summary/',
        )
