"""告警批量确认与指派单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_service, views as monitoring_views
from netops.monitoring.views import AlertViewSet


def _alert(alert_id, status='open', resolved_at=None):
    return {
        'id': alert_id,
        'title': f'告警 {alert_id}',
        'workflow_status': status,
        'resolved_at': resolved_at,
    }


class _Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakeConn:
    def __init__(self, alerts):
        self.alerts = alerts
        self.calls = []
        self.committed = False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        text = ' '.join(sql.split())
        if text.startswith(
            'SELECT id, title, workflow_status, resolved_at FROM alert_events WHERE id = ?'
        ):
            row = self.alerts.get(params[0])
            return _Result([row] if row else [])
        return _Result([])

    def commit(self):
        self.committed = True


@contextmanager
def _fake_connection(conn):
    yield conn


class BatchIdValidationTests(SimpleTestCase):
    def test_requires_list_and_items(self):
        with self.assertRaisesMessage(ValueError, '必须是数组'):
            alert_service._batch_ids('a1')
        with self.assertRaisesMessage(ValueError, '至少选择一条'):
            alert_service._batch_ids([])
        with self.assertRaisesMessage(ValueError, '至少选择一条'):
            alert_service._batch_ids(['  ', ''])

    def test_trims_deduplicates_and_limits(self):
        self.assertEqual(
            alert_service._batch_ids([' a1 ', 'a1', '', 'a2']), ['a1', 'a2'],
        )
        with self.assertRaisesMessage(ValueError, '最多处理 200'):
            alert_service._batch_ids([f'a{index}' for index in range(201)])


class BatchAcknowledgeTests(SimpleTestCase):
    def test_updates_open_alerts_and_skips_resolved_or_missing(self):
        conn = _FakeConn({
            'a1': _alert('a1'),
            'a2': _alert('a2', resolved_at='2026-12-01T00:00:00+00:00'),
        })
        payload = alert_service.batch_acknowledge(
            conn, ['a1', 'a2', 'missing'], 'tester', 'investigating', '处理中',
        )
        self.assertEqual(payload, {'updated_count': 1, 'skipped_count': 2})
        self.assertTrue(conn.committed)
        updates = [
            (sql, params) for sql, params in conn.calls
            if 'UPDATE alert_events' in sql
        ]
        self.assertEqual(len(updates), 1)
        self.assertIn('investigating', updates[0][1])
        activities = [
            (sql, params) for sql, params in conn.calls
            if 'INSERT INTO alert_activity' in sql
        ]
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities[0][1][2], 'investigating')
        self.assertEqual(activities[0][1][3], 'tester')
        self.assertEqual(activities[0][1][5], 'investigating')
        self.assertEqual(activities[0][1][6], '处理中')

    def test_defaults_to_acknowledged(self):
        conn = _FakeConn({'a1': _alert('a1')})
        payload = alert_service.batch_acknowledge(conn, ['a1'], 'tester')
        self.assertEqual(payload, {'updated_count': 1, 'skipped_count': 0})
        update = next(
            params for sql, params in conn.calls if 'UPDATE alert_events' in sql
        )
        self.assertEqual(update[0], 'acknowledged')

    def test_rejects_unknown_status(self):
        conn = _FakeConn({'a1': _alert('a1')})
        with self.assertRaisesMessage(ValueError, '仅支持 acknowledged 或 investigating'):
            alert_service.batch_acknowledge(conn, ['a1'], 'tester', 'resolved')
        self.assertFalse(conn.calls)


class BatchAssignTests(SimpleTestCase):
    def test_assigns_and_skips_missing(self):
        conn = _FakeConn({'a1': _alert('a1')})
        payload = alert_service.batch_assign(
            conn, ['a1', 'missing'], 'alice', 'tester',
        )
        self.assertEqual(payload, {'updated_count': 1, 'skipped_count': 1})
        self.assertTrue(conn.committed)
        update = next(
            params for sql, params in conn.calls if 'UPDATE alert_events' in sql
        )
        self.assertEqual(update[0], 'alice')
        activity = next(
            params for sql, params in conn.calls if 'INSERT INTO alert_activity' in sql
        )
        self.assertEqual(activity[2], 'assigned')
        self.assertEqual(activity[6], '指派给 alice')

    def test_requires_assignee(self):
        conn = _FakeConn({'a1': _alert('a1')})
        with self.assertRaisesMessage(ValueError, '处理人不能为空'):
            alert_service.batch_assign(conn, ['a1'], '   ', 'tester')
        self.assertFalse(conn.calls)


class BatchRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-alert-batch-acknowledge'),
            '/api/netops/alerts/batch-acknowledge/',
        )
        self.assertEqual(
            reverse('netops-alert-batch-assign'),
            '/api/netops/alerts/batch-assign/',
        )

    def test_routes_resolve_to_actions(self):
        match = resolve('/api/netops/alerts/batch-acknowledge/')
        self.assertIs(match.func.cls, AlertViewSet)
        self.assertEqual(match.func.actions, {'post': 'batch_acknowledge'})
        match = resolve('/api/netops/alerts/batch-assign/')
        self.assertIs(match.func.cls, AlertViewSet)
        self.assertEqual(match.func.actions, {'post': 'batch_assign'})

    def test_permissions(self):
        self.assertEqual(
            AlertViewSet.rbac_permissions['batch_acknowledge'],
            'netops.alert.operate',
        )
        self.assertEqual(
            AlertViewSet.rbac_permissions['batch_assign'],
            'netops.alert.operate',
        )


class BatchViewTests(SimpleTestCase):
    def _request(self, data):
        return SimpleNamespace(data=data, user=SimpleNamespace(username='tester'))

    def test_batch_acknowledge_mirrors_event(self):
        view = AlertViewSet()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn({})),
        ), mock.patch.object(
            monitoring_views.alert_service, 'batch_acknowledge',
            return_value={'updated_count': 2, 'skipped_count': 0},
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = view.batch_acknowledge(self._request({
                'alert_ids': ['a1', 'a2'], 'status': 'investigating',
            }))
        self.assertEqual(response.data, {'updated_count': 2, 'skipped_count': 0})
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.alert.batch_acknowledge',
        )
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['alert_ids'], ['a1', 'a2'],
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['status'], 'investigating')

    def test_batch_assign_mirrors_event(self):
        view = AlertViewSet()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn({})),
        ), mock.patch.object(
            monitoring_views.alert_service, 'batch_assign',
            return_value={'updated_count': 1, 'skipped_count': 1},
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = view.batch_assign(self._request({
                'alert_ids': ['a1', 'missing'], 'assignee': 'alice',
            }))
        self.assertEqual(response.data, {'updated_count': 1, 'skipped_count': 1})
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.alert.batch_assign',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['assignee'], 'alice')

    def test_validation_errors_are_translated(self):
        view = AlertViewSet()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            side_effect=lambda: _fake_connection(_FakeConn({})),
        ):
            with self.assertRaisesMessage(ValidationError, '至少选择一条'):
                view.batch_acknowledge(self._request({'alert_ids': []}))
            with self.assertRaisesMessage(ValidationError, '处理人不能为空'):
                view.batch_assign(self._request({
                    'alert_ids': ['a1'], 'assignee': '',
                }))