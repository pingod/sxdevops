"""告警备注更新单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_service, views as monitoring_views
from netops.monitoring.views import AlertViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _FakeConn:
    def __init__(self, alerts):
        self.alerts = alerts
        self.calls = []
        self.committed = False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        text = ' '.join(sql.split()).upper()
        if text.startswith('SELECT AE.*, D.HOSTNAME AS DEVICE_HOSTNAME'):
            row = self.alerts.get(params[0])
            return _Result([row] if row else [])
        if text.startswith('UPDATE ALERT_EVENTS SET NOTE = ?'):
            note, updated_at, alert_id = params
            row = self.alerts.get(alert_id)
            if row:
                row['note'] = note
                row['updated_at'] = updated_at
            return _Result()
        if text.startswith('INSERT INTO ALERT_ACTIVITY'):
            return _Result()
        raise AssertionError(f'unexpected SQL: {text}')

    def commit(self):
        self.committed = True


def _alert(alert_id='a1', **overrides):
    row = {
        'id': alert_id,
        'title': f'告警 {alert_id}',
        'workflow_status': 'open',
        'resolved_at': None,
        'note': '',
        'updated_at': '2026-12-03T00:00:00+00:00',
        'device_id': 'device-1',
        'device_hostname': 'demo-switch',
        'ip_address': '192.0.2.10',
        'platform': 'ios',
    }
    row.update(overrides)
    return row


@contextmanager
def _fake_connection(conn):
    yield conn


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        user=SimpleNamespace(username='tester'),
    )


class AlertNoteRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-alert-note', kwargs={'pk': 'a1'}),
            '/api/netops/alerts/a1/note/',
        )

    def test_action_is_registered_for_rbac_surface(self):
        self.assertEqual(
            AlertViewSet.rbac_permissions['note'], 'netops.alert.operate',
        )


class AlertNoteServiceTests(SimpleTestCase):
    def test_updates_note_and_appends_activity(self):
        conn = _FakeConn({'a1': _alert()})
        alert = alert_service.update_note(conn, 'a1', '  已联系机房  ', 'tester')
        self.assertEqual(alert['note'], '已联系机房')
        self.assertTrue(conn.committed)
        activities = [
            params for sql, params in conn.calls
            if 'INSERT INTO alert_activity' in sql
        ]
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities[0][2], 'noted')
        self.assertEqual(activities[0][3], 'tester')
        self.assertEqual(activities[0][6], '已联系机房')

    def test_empty_note_clears_and_records_placeholder(self):
        conn = _FakeConn({'a1': _alert(note='旧备注')})
        alert = alert_service.update_note(conn, 'a1', '   ', 'tester')
        self.assertEqual(alert['note'], '')
        activities = [
            params for sql, params in conn.calls
            if 'INSERT INTO alert_activity' in sql
        ]
        self.assertEqual(activities[0][6], '清空备注')

    def test_rejects_overlong_note(self):
        conn = _FakeConn({'a1': _alert()})
        with self.assertRaisesMessage(ValueError, '备注最多 2000 字'):
            alert_service.update_note(conn, 'a1', 'x' * 2001, 'tester')
        self.assertFalse(conn.committed)

    def test_missing_alert_raises_lookup(self):
        with self.assertRaises(LookupError):
            alert_service.update_note(_FakeConn({}), 'ghost', '备注', 'tester')


class AlertNoteViewTests(SimpleTestCase):
    def test_note_action_returns_alert_and_mirrors_event(self):
        updated = _alert(note='已处理')
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=_fake_connection(_FakeConn({'a1': _alert()})),
        ), mock.patch.object(
            alert_service, 'update_note', return_value=updated,
        ) as update, mock.patch.object(monitoring_views, 'mirror_event') as mirrored:
            response = AlertViewSet().note(_request({'note': '已处理'}), pk='a1')
        self.assertEqual(response.data, updated)
        update.assert_called_once()
        self.assertEqual(update.call_args.args[2:], ('已处理', 'tester'))
        mirrored.assert_called_once()
        self.assertEqual(mirrored.call_args.kwargs['action'], 'netops.alert.note')
        self.assertEqual(mirrored.call_args.kwargs['resource_id'], 'a1')

    def test_note_action_translates_service_errors(self):
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=_fake_connection(_FakeConn({})),
        ), mock.patch.object(
            alert_service, 'update_note', side_effect=ValueError('备注最多 2000 字'),
        ):
            with self.assertRaises(ValidationError):
                AlertViewSet().note(_request({'note': 'x'}), pk='a1')
