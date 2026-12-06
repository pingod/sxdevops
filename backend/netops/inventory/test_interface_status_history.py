"""接口状态时间线：只读查询、白名单字段与参数校验。"""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

from netops.inventory import interface_history


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    def __init__(self, exists=True, rows=None):
        self.exists = exists
        self.rows = rows or []
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'FROM interfaces WHERE id' in sql:
            return FakeCursor([{'1': 1}] if self.exists else [])
        return FakeCursor(self.rows)


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-interface-status-history', kwargs={'interface_id': 'intf-1'}),
            '/api/netops/interfaces/intf-1/status-history/',
        )

    def test_route_resolves_to_view(self):
        match = resolve('/api/netops/interfaces/intf-1/status-history/')
        self.assertEqual(match.func.view_class.__name__, 'InterfaceStatusHistoryView')


class ListStatusHistoryTests(SimpleTestCase):
    def test_projects_whitelist_fields(self):
        conn = FakeConn(rows=[{
            'ts': '2026-12-06T00:00:00+00:00',
            'old_status': 'up',
            'new_status': 'down',
            'reason': 'SNMP status refresh',
            'tenant_id': 'hidden',
        }])
        payload = interface_history.list_status_history(conn, 'intf-1', 50)
        self.assertEqual(payload['interface_id'], 'intf-1')
        self.assertEqual(payload['items'], [{
            'time': '2026-12-06T00:00:00+00:00',
            'old_status': 'up',
            'new_status': 'down',
            'reason': 'SNMP status refresh',
        }])

    def test_missing_interface_raises_lookup(self):
        with self.assertRaises(LookupError):
            interface_history.list_status_history(FakeConn(exists=False), 'missing', 50)

    def test_limit_is_passed_to_query(self):
        conn = FakeConn()
        interface_history.list_status_history(conn, 'intf-1', 7)
        self.assertEqual(conn.calls[-1][1], ('intf-1', 7))


class ViewValidationTests(SimpleTestCase):
    def _view(self):
        return interface_history.InterfaceStatusHistoryView()

    def test_requires_device_view(self):
        self.assertEqual(
            interface_history.InterfaceStatusHistoryView.required_permissions,
            ('netops.device.view',),
        )

    def test_limit_out_of_range_is_rejected(self):
        for value in ('0', '201', 'abc'):
            request = SimpleNamespace(query_params={'limit': value})
            with self.assertRaises(ValidationError):
                self._view().get(request, 'intf-1')

    def test_missing_interface_returns_404(self):
        request = SimpleNamespace(query_params={})
        with patch.object(interface_history, 'engine_connection', lambda: _connection(FakeConn(exists=False))):
            with self.assertRaises(NotFound):
                self._view().get(request, 'missing')

    def test_success_returns_items(self):
        request = SimpleNamespace(query_params={'limit': '10'})
        conn = FakeConn(rows=[{'ts': 't', 'old_status': 'up', 'new_status': 'down', 'reason': 'r'}])
        with patch.object(interface_history, 'engine_connection', lambda: _connection(conn)):
            response = self._view().get(request, 'intf-1')
        self.assertEqual(response.data['items'][0]['new_status'], 'down')
