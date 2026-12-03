"""PAM 命令审批请求接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import approval_ops
from netops.pam import approval_views
from netops.pam.approval_views import PamApprovalViewSet

CREATE_ENGINE = 'netops.engine.services.pam_audit_service.create_approval_request'
DECIDE_ENGINE = 'netops.engine.services.pam_audit_service.decide_approval'
LIST_URL = '/api/netops/pam/approvals/'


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
        'id': 'apr_1',
        'tenant_id': 'tenant-default',
        'session_id': 's1',
        'command_event_id': 'e1',
        'requester_id': 'alice',
        'approver_id': None,
        'state': 'pending',
        'reason': '变更窗口内执行',
        'mfa_verified': 0,
        'expires_at': '2026-12-03T10:15:00+00:00',
        'decided_at': None,
        'decision_note': None,
        'created_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


def _request(method='GET', data=None, params=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=params or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteTests(SimpleTestCase):
    def test_approval_routes_reverse(self):
        self.assertEqual(reverse('netops-pam-approval-list'), LIST_URL)
        self.assertEqual(
            reverse('netops-pam-approval-detail', kwargs={'pk': 'apr_1'}),
            '/api/netops/pam/approvals/apr_1/',
        )
        self.assertEqual(
            reverse('netops-pam-approval-decide', kwargs={'pk': 'apr_1'}),
            '/api/netops/pam/approvals/apr_1/decide/',
        )

    def test_permission_map(self):
        self.assertEqual(
            PamApprovalViewSet.rbac_permissions,
            {
                'list': 'netops.pam.view',
                'retrieve': 'netops.pam.view',
                'create': 'netops.pam.request',
                'decide': 'netops.pam.operate',
            },
        )


class NormalizeTests(SimpleTestCase):
    def test_ttl_defaults_and_bounds(self):
        self.assertEqual(approval_ops.normalize_ttl(None), 900)
        self.assertEqual(approval_ops.normalize_ttl('120'), 120)
        for value in (59, 86401, -1):
            with self.assertRaisesMessage(ValueError, 'ttl_seconds 必须在 60–86400 之间'):
                approval_ops.normalize_ttl(value)
        with self.assertRaisesMessage(ValueError, 'ttl_seconds 必须是整数'):
            approval_ops.normalize_ttl(True)

    def test_state_normalization(self):
        self.assertEqual(approval_ops.normalize_state(''), '')
        self.assertEqual(approval_ops.normalize_state('ALL'), '')
        self.assertEqual(approval_ops.normalize_state('Pending'), 'pending')
        with self.assertRaisesMessage(ValueError, 'state 仅支持'):
            approval_ops.normalize_state('unknown')

    def test_bool_normalization(self):
        self.assertTrue(approval_ops.normalize_bool('yes', 'mine'))
        self.assertFalse(approval_ops.normalize_bool('off', 'mine'))
        self.assertTrue(approval_ops.normalize_bool(None, 'mine', True))
        with self.assertRaisesMessage(ValueError, 'mine 必须是布尔值'):
            approval_ops.normalize_bool('maybe', 'mine')


class ListTests(SimpleTestCase):
    def test_list_projects_rows_and_filters_tenant(self):
        conn = _Conn(total=1, rows=[_row()])
        payload = approval_ops.list_approvals(conn, {'tenant_id': 'tenant-a'}, {})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'apr_1')
        self.assertNotIn('tenant_id', payload['items'][0])
        self.assertFalse(payload['items'][0]['mfa_verified'])
        self.assertEqual(payload['items'][0]['decision_note'], '')
        count_sql, count_params = conn.calls[0]
        self.assertIn('tenant_id = ?', count_sql)
        self.assertEqual(count_params, ('tenant-a',))

    def test_list_applies_state_and_mine_filters(self):
        conn = _Conn(total=0)
        approval_ops.list_approvals(
            conn, {'tenant_id': 'tenant-a'}, {'state': 'pending', 'mine': 'true'},
        )
        count_sql, params = conn.calls[0]
        self.assertIn('state = ?', count_sql)
        self.assertIn('requester_id = ?', count_sql)
        self.assertEqual(params, ('tenant-a', 'pending', 'unknown'))

    def test_list_paginates_with_bounded_page_size(self):
        conn = _Conn(total=0)
        payload = approval_ops.list_approvals(conn, {}, {'page': '2', 'page_size': '999'})
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 200)
        list_sql, params = conn.calls[1]
        self.assertIn('LIMIT ? OFFSET ?', list_sql)
        self.assertEqual(params[-2:], (200, 200))

    def test_list_rejects_invalid_state_and_page(self):
        with self.assertRaisesMessage(ValueError, 'state 仅支持'):
            approval_ops.list_approvals(_Conn(), {}, {'state': 'bad'})
        with self.assertRaisesMessage(ValueError, 'page 必须大于 0'):
            approval_ops.list_approvals(_Conn(), {}, {'page': '0'})

    def test_get_approval_returns_projection_or_404(self):
        conn = _Conn(rows=[_row()])
        payload = approval_ops.get_approval(conn, {}, 'apr_1')
        self.assertEqual(payload['state'], 'pending')
        self.assertEqual(conn.calls[0][1], ('apr_1', 'tenant-default'))
        with self.assertRaisesMessage(LookupError, '审批请求不存在'):
            approval_ops.get_approval(_Conn(), {}, 'missing')


class RequestTests(SimpleTestCase):
    def test_request_calls_engine_and_hides_tenant(self):
        engine_result = {
            'id': 'apr_1', 'tenant_id': 'tenant-a', 'session_id': 's1',
            'command_event_id': 'e1', 'state': 'pending',
            'expires_at': '2026-12-03T10:15:00+00:00',
        }
        with mock.patch(CREATE_ENGINE, return_value=engine_result) as call:
            payload = approval_ops.request_approval(
                {'username': 'alice', 'tenant_id': 'tenant-a'},
                {'session_id': ' s1 ', 'command_event_id': 'e1', 'reason': '变更', 'ttl_seconds': '120'},
            )
        call.assert_called_once_with(
            tenant_id='tenant-a', session_id='s1', command_event_id='e1',
            requester_id='alice', reason='变更', ttl_seconds=120,
        )
        self.assertEqual(payload['id'], 'apr_1')
        self.assertNotIn('tenant_id', payload)

    def test_request_requires_session_and_command_event(self):
        with mock.patch(CREATE_ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'session_id 不能为空'):
                approval_ops.request_approval({}, {'command_event_id': 'e1'})
            with self.assertRaisesMessage(ValueError, 'command_event_id 不能为空'):
                approval_ops.request_approval({}, {'session_id': 's1'})
        call.assert_not_called()

    def test_request_bounds_reason(self):
        with self.assertRaisesMessage(ValueError, 'reason 不能超过 500 个字符'):
            approval_ops.request_approval(
                {}, {'session_id': 's1', 'command_event_id': 'e1', 'reason': 'x' * 501},
            )


class DecideTests(SimpleTestCase):
    def test_decide_passes_approver_and_flags(self):
        engine_result = {
            'id': 'apr_1', 'state': 'approved', 'approver_id': 'bob',
            'mfa_verified': True, 'command_event_id': 'e1',
        }
        with mock.patch(DECIDE_ENGINE, return_value=engine_result) as call:
            payload = approval_ops.decide_approval(
                'apr_1', {'username': 'bob', 'tenant_id': 'tenant-a'},
                {'approved': 'yes', 'mfa_verified': True, 'decision_note': '同意'},
            )
        call.assert_called_once_with(
            'apr_1', approver_id='bob', approved=True, mfa_verified=True,
            decision_note='同意', tenant_id='tenant-a',
        )
        self.assertEqual(payload['state'], 'approved')
        self.assertTrue(payload['mfa_verified'])

    def test_decide_requires_approved_flag(self):
        with mock.patch(DECIDE_ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'approved 必须是布尔值'):
                approval_ops.decide_approval('apr_1', {}, {})
        call.assert_not_called()

    def test_decide_defaults_to_deny_without_mfa(self):
        with mock.patch(DECIDE_ENGINE, return_value={
            'id': 'apr_1', 'state': 'denied', 'approver_id': 'bob',
            'mfa_verified': False, 'command_event_id': 'e1',
        }) as call:
            payload = approval_ops.decide_approval(
                'apr_1', {'username': 'bob'}, {'approved': False},
            )
        self.assertFalse(call.call_args.kwargs['mfa_verified'])
        self.assertEqual(payload['state'], 'denied')


class ViewTests(SimpleTestCase):
    def _view(self, request):
        view = PamApprovalViewSet()
        view.request = request
        return view

    def test_list_returns_payload(self):
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20}
        request = _request(params={'state': 'pending'})
        with mock.patch.object(PamApprovalViewSet, 'netops_user', return_value={}):
            with mock.patch.object(approval_views, 'engine_connection', lambda: _connection(_Conn())):
                with mock.patch.object(approval_ops, 'list_approvals', return_value=payload) as call:
                    response = self._view(request).list(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(call.call_args.args[2], {'state': 'pending'})

    def test_create_returns_201_and_mirrors_event(self):
        payload = {'id': 'apr_1', 'session_id': 's1', 'command_event_id': 'e1',
                   'state': 'pending', 'expires_at': '2026-12-03T10:15:00+00:00'}
        request = _request('POST', {'session_id': 's1', 'command_event_id': 'e1'})
        with mock.patch.object(PamApprovalViewSet, 'netops_user', return_value={}):
            with mock.patch.object(approval_ops, 'request_approval', return_value=payload):
                with mock.patch.object(approval_views, 'mirror_event') as mirror:
                    response = self._view(request).create(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(mirror.call_args.kwargs['action'], 'pam.approval.request')

    def test_decide_returns_payload_and_mirrors_warning_on_deny(self):
        payload = {'id': 'apr_1', 'state': 'denied', 'approver_id': 'bob',
                   'mfa_verified': False, 'command_event_id': 'e1'}
        request = _request('POST', {'approved': False})
        with mock.patch.object(PamApprovalViewSet, 'netops_user', return_value={}):
            with mock.patch.object(approval_ops, 'decide_approval', return_value=payload):
                with mock.patch.object(approval_views, 'mirror_event') as mirror:
                    response = self._view(request).decide(request, pk='apr_1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')
        self.assertEqual(mirror.call_args.kwargs['action'], 'pam.approval.decide')

    def test_retrieve_maps_lookup_error_to_404(self):
        request = _request()
        with mock.patch.object(PamApprovalViewSet, 'netops_user', return_value={}):
            with mock.patch.object(approval_views, 'engine_connection', lambda: _connection(_Conn())):
                with mock.patch.object(approval_ops, 'get_approval', side_effect=LookupError('审批请求不存在。')):
                    with self.assertRaises(NotFound):
                        self._view(request).retrieve(request, pk='missing')

    def test_create_maps_validation_and_permission_errors(self):
        request = _request('POST', {})
        with mock.patch.object(PamApprovalViewSet, 'netops_user', return_value={}):
            with mock.patch.object(approval_ops, 'request_approval', side_effect=ValueError('session_id 不能为空。')):
                with self.assertRaisesMessage(ValidationError, 'session_id 不能为空'):
                    self._view(request).create(request)
            with mock.patch.object(approval_ops, 'request_approval', side_effect=PermissionError('没有权限。')):
                with self.assertRaisesMessage(PermissionDenied, '没有权限'):
                    self._view(request).create(request)
