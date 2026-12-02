"""库存总量概览接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import inventory_summary
from netops.inventory.asset_views import InventorySummaryView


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
    """按 SQL 特征返回预设结果，并记录语句与参数。"""

    def __init__(self, rules):
        self.rules = list(rules)
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        for fragment, result in self.rules:
            if fragment in sql:
                return result
        raise AssertionError(f'unexpected SQL: {sql}')


def _rule(fragment, result):
    return (fragment, result)


def _summary_conn(devices=12, interfaces=30, up=18, crc=7):
    return _FakeConn([
        _rule('FROM devices', _Result(row={'cnt': devices})),
        _rule("oper_status, ''))) = 'up'", _Result(row={'cnt': up})),
        _rule('FROM interfaces', _Result(row={'cnt': interfaces})),
        _rule('FROM interface_telemetry_1m', _Result(row={'cnt': crc})),
    ])


class InventorySummaryServiceTests(SimpleTestCase):
    def _now(self):
        return datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)

    def test_build_summary_counts(self):
        payload = inventory_summary.build_summary(_summary_conn(), now=self._now())
        self.assertEqual(payload['devices_count'], 12)
        self.assertEqual(payload['interfaces_count'], 30)
        self.assertEqual(payload['interfaces_up_count'], 18)
        self.assertEqual(payload['interfaces_down_count'], 12)
        self.assertEqual(payload['total_crc_errors'], 7)
        self.assertEqual(payload['generated_at'], '2026-12-02T10:00:00+00:00')

    def test_down_count_never_negative(self):
        payload = inventory_summary.build_summary(
            _summary_conn(interfaces=5, up=9),
        )
        self.assertEqual(payload['interfaces_up_count'], 5)
        self.assertEqual(payload['interfaces_down_count'], 0)

    def test_crc_errors_null_becomes_zero(self):
        payload = inventory_summary.build_summary(
            _summary_conn(crc=None),
        )
        self.assertEqual(payload['total_crc_errors'], 0)

    def test_empty_inventory_returns_zeroes(self):
        payload = inventory_summary.build_summary(
            _summary_conn(devices=0, interfaces=0, up=0, crc=0),
        )
        self.assertEqual(
            {
                'devices': payload['devices_count'],
                'interfaces': payload['interfaces_count'],
                'up': payload['interfaces_up_count'],
                'down': payload['interfaces_down_count'],
                'crc': payload['total_crc_errors'],
            },
            {'devices': 0, 'interfaces': 0, 'up': 0, 'down': 0, 'crc': 0},
        )

    def test_up_status_predicate_normalizes_case_and_space(self):
        conn = _summary_conn()
        inventory_summary.build_summary(conn)
        up_sql = next(sql for sql, _ in conn.statements if 'AS cnt FROM interfaces WHERE' in sql)
        self.assertIn("LOWER(TRIM(COALESCE(oper_status, ''))) = 'up'", up_sql)

    def test_build_summary_never_selects_sensitive_columns(self):
        conn = _summary_conn()
        inventory_summary.build_summary(conn)
        joined = ' '.join(sql for sql, _ in conn.statements).lower()
        for column in ('password', 'snmp_community', 'vault_path', 'fingerprint',
                       'mac_address', 'ip_address', 'credential'):
            self.assertNotIn(column, joined)


class InventorySummaryViewTests(SimpleTestCase):
    def _view(self, params=None):
        view = InventorySummaryView()
        view.request = SimpleNamespace(query_params=params or {})
        return view

    def test_view_requires_device_view_permission(self):
        self.assertEqual(
            InventorySummaryView.required_permissions, ('netops.device.view',),
        )
        self.assertEqual(InventorySummaryView.netops_module, 'inventory')

    def test_view_returns_payload(self):
        payload = {'devices_count': 1}
        view = self._view()
        with mock.patch.object(
            inventory_summary, 'build_summary', return_value=payload,
        ), mock.patch('netops.inventory.asset_views.engine_connection',
                      lambda: _connection(None)):
            response = view.get(view.request)
        self.assertEqual(response.data, payload)

    def test_view_translates_engine_exception(self):
        view = self._view()
        with mock.patch.object(
            inventory_summary, 'build_summary', side_effect=ValueError('bad summary'),
        ), mock.patch('netops.inventory.asset_views.engine_connection',
                      lambda: _connection(None)):
            with self.assertRaises(ValidationError) as ctx:
                view.get(view.request)
        self.assertIn('bad summary', str(ctx.exception.detail))

    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-inventory-summary'), '/api/netops/inventory/summary/',
        )
