"""PAM 延迟动作登记接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import deferred_action_ops, deferred_action_views
from netops.pam.deferred_action_views import PamDeferredActionViewSet

CREATE_ENGINE = 'netops.engine.services.pam_audit_service.create_deferred_action'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, total=0, rows=None):
        self.total = total
        self.rows = list(rows or [])
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()), tuple(params)))
        if 'COUNT(*)' in sql:
            return _Result([{'total': self.total}])
        return _Result(self.rows)


@contextmanager
def _connection(conn):
    yield conn


def _row(**overrides):
    payload = {
        'id': 'def_1',
        'tenant_id': 'tenant-default',
        'session_id': 's1',
        'command_event_id': 'e1',
        'action_code': 'show running-config',
        'execute_at': '2026-12-05T02:00:00+00:00',
        'state': 'scheduled',
        'risk_level': 'L3',
        'reason': '变更窗口后执行',
        'created_by': 'alice',
        'created_at': '2026-12-03T10:00:00+00:00',
        'updated_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


def _future():
    return (datetime.now(timezone.utc) + timedelta(hours=2)).replace(microsecond=0)


class RouteTests(SimpleTestCase):
    def test_deferred_action_routes_reverse(self):
        self.assertEqual(
            reverse('netops-pam-deferred-action-list'),
            '/api/netops/pam/deferred-actions/',
        )

    def test_permissions(self):
        self.assertEqual(
            PamDeferredActionViewSet.rbac_permissions,
            {'list': 'netops.pam.view', 'create': 'netops.pam.operate'},
        )


class NormalizationTests(SimpleTestCase):
    def test_risk_level_defaults_and_validates(self):
        self.assertEqual(deferred_action_ops.normalize_risk_level(''), 'L3')
        self.assertEqual(deferred_action_ops.normalize_risk_level('l4'), 'L4')
        with self.assertRaisesMessage(ValueError, 'risk_level 仅支持'):
            deferred_action_ops.normalize_risk_level('L9')

    def test_execute_at_requires_timezone_and_future(self):
        future = _future()
        self.assertEqual(
            deferred_action_ops.normalize_execute_at(future.isoformat(), now=datetime.now(timezone.utc)),
            future.isoformat(),
        )
        with self.assertRaisesMessage(ValueError, '必须是 ISO-8601'):
            deferred_action_ops.normalize_execute_at('tomorrow')
        with self.assertRaisesMessage(ValueError, '必须包含时区'):
            deferred_action_ops.normalize_execute_at('2026-12-05T02:00:00')
        with self.assertRaisesMessage(ValueError, '必须晚于当前时间'):
            deferred_action_ops.normalize_execute_at(
                (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            )
        with self.assertRaisesMessage(ValueError, 'execute_at 不能为空'):
            deferred_action_ops.normalize_execute_at('')

    def test_state_and_bool_normalization(self):
        self.assertEqual(deferred_action_ops.normalize_state(' ALL '), '')
        self.assertEqual(deferred_action_ops.normalize_state('Executed'), 'executed')
        with self.assertRaisesMessage(ValueError, 'state 仅支持'):
            deferred_action_ops.normalize_state('pending')
        self.assertTrue(deferred_action_ops.normalize_bool('yes', 'mine'))
        with self.assertRaisesMessage(ValueError, 'mine 必须是布尔值'):
            deferred_action_ops.normalize_bool('maybe', 'mine')


class ListTests(SimpleTestCase):
    def test_list_projects_rows_and_filters_tenant(self):
        conn = _Conn(total=1, rows=[_row()])
        payload = deferred_action_ops.list_deferred_actions(
            conn, {'tenant_id': 'tenant-a'}, {},
        )
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['action_code'], 'show running-config')
        self.assertEqual(item['risk_level'], 'L3')
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('updated_at', item)
        count_sql, count_params = conn.calls[0]
        self.assertIn('tenant_id = ?', count_sql)
        self.assertEqual(count_params, ('tenant-a',))

    def test_list_applies_state_and_mine_filters(self):
        conn = _Conn(total=0)
        deferred_action_ops.list_deferred_actions(
            conn, {'tenant_id': 'tenant-a', 'username': 'alice'},
            {'state': 'scheduled', 'mine': 'true'},
        )
        count_sql, params = conn.calls[0]
        self.assertIn('state = ?', count_sql)
        self.assertIn('created_by = ?', count_sql)
        self.assertEqual(params, ('tenant-a', 'scheduled', 'alice'))

    def test_list_paginates_with_bounded_page_size(self):
        conn = _Conn(total=0)
        payload = deferred_action_ops.list_deferred_actions(
            conn, {}, {'page': '2', 'page_size': '999'},
        )
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 200)
        list_sql, params = conn.calls[1]
        self.assertIn('ORDER BY execute_at ASC', list_sql)
        self.assertEqual(params[-2:], (200, 200))

    def test_list_rejects_invalid_filters(self):
        with self.assertRaisesMessage(ValueError, 'state 仅支持'):
            deferred_action_ops.list_deferred_actions(_Conn(), {}, {'state': 'bad'})
        with self.assertRaisesMessage(ValueError, 'page 必须大于 0'):
            deferred_action_ops.list_deferred_actions(_Conn(), {}, {'page': '0'})


class CreateTests(SimpleTestCase):
    def test_create_calls_engine_and_hides_tenant(self):
        execute_at = _future()
        engine_result = _row(
            id='def_9', tenant_id='tenant-a', execute_at=execute_at.isoformat(),
        )
        with mock.patch(CREATE_ENGINE, return_value=engine_result) as call:
            payload = deferred_action_ops.create_deferred_action(
                {'username': 'alice', 'tenant_id': 'tenant-a'},
                {
                    'session_id': ' s1 ', 'command_event_id': ' e1 ',
                    'action_code': ' show running-config ', 'execute_at': execute_at.isoformat(),
                    'risk_level': 'l4', 'reason': ' 变更窗口后执行 ',
                },
            )
        call.assert_called_once_with(
            tenant_id='tenant-a', session_id='s1', command_event_id='e1',
            action_code='show running-config', execute_at=execute_at.isoformat(),
            created_by='alice', risk_level='L4', reason='变更窗口后执行',
        )
        self.assertEqual(payload['id'], 'def_9')
        self.assertEqual(payload['risk_level'], 'L3')
        self.assertNotIn('tenant_id', payload)

    def test_create_requires_action_code(self):
        with mock.patch(CREATE_ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'action_code 不能为空'):
                deferred_action_ops.create_deferred_action(
                    {}, {'execute_at': _future().isoformat()},
                )
        call.assert_not_called()

    def test_create_bounds_fields(self):
        with mock.patch(CREATE_ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'session_id 不能超过 128 个字符'):
                deferred_action_ops.create_deferred_action(
                    {}, {'session_id': 'x' * 129, 'action_code': 'show', 'execute_at': _future().isoformat()},
                )
            with self.assertRaisesMessage(ValueError, 'action_code 不能超过 120 个字符'):
                deferred_action_ops.create_deferred_action(
                    {}, {'action_code': 'x' * 121, 'execute_at': _future().isoformat()},
                )
            with self.assertRaisesMessage(ValueError, 'reason 不能超过 500 个字符'):
                deferred_action_ops.create_deferred_action(
                    {}, {'action_code': 'show', 'execute_at': _future().isoformat(), 'reason': 'x' * 501},
                )
        call.assert_not_called()

    def test_create_allows_empty_session_reference(self):
        execute_at = _future()
        with mock.patch(CREATE_ENGINE, return_value=_row()) as call:
            deferred_action_ops.create_deferred_action(
                {'username': 'alice'},
                {'action_code': 'show logging', 'execute_at': execute_at.isoformat()},
            )
        self.assertIsNone(call.call_args.kwargs['session_id'])
        self.assertIsNone(call.call_args.kwargs['command_event_id'])


class ViewTests(SimpleTestCase):
    def _view(self, request):
        view = PamDeferredActionViewSet()
        view.request = request
        return view

    def _request(self, method='GET', data=None, params=None):
        return SimpleNamespace(
            method=method,
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
        )

    def test_list_returns_payload(self):
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20}
        request = self._request(params={'state': 'scheduled'})
        with mock.patch.object(PamDeferredActionViewSet, 'netops_user', return_value={}):
            with mock.patch.object(
                deferred_action_views, 'engine_connection', lambda: _connection(_Conn()),
            ):
                with mock.patch.object(
                    deferred_action_ops, 'list_deferred_actions', return_value=payload,
                ) as call:
                    response = self._view(request).list(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(call.call_args.args[2], {'state': 'scheduled'})

    def test_create_returns_201_and_mirrors_event(self):
        payload = _row()
        request = self._request('POST', {'action_code': 'show', 'execute_at': _future().isoformat()})
        with mock.patch.object(PamDeferredActionViewSet, 'netops_user', return_value={}):
            with mock.patch.object(
                deferred_action_ops, 'create_deferred_action', return_value=payload,
            ):
                with mock.patch.object(deferred_action_views, 'mirror_event') as mirror:
                    response = self._view(request).create(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(mirror.call_args.kwargs['action'], 'pam.deferred_action.create')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'def_1')

    def test_create_maps_validation_and_permission_errors(self):
        request = self._request('POST', {})
        with mock.patch.object(PamDeferredActionViewSet, 'netops_user', return_value={}):
            with mock.patch.object(
                deferred_action_ops, 'create_deferred_action',
                side_effect=ValueError('action_code 不能为空。'),
            ):
                with self.assertRaisesMessage(ValidationError, 'action_code 不能为空'):
                    self._view(request).create(request)
            with mock.patch.object(
                deferred_action_ops, 'create_deferred_action',
                side_effect=PermissionError('没有权限。'),
            ):
                with self.assertRaises(PermissionDenied):
                    self._view(request).create(request)
