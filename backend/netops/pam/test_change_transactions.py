"""PAM 变更事务与回滚检查点的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import change_transaction_ops
from netops.pam import views as pam_views
from netops.pam.views import PamChangeTransactionViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 前缀应答事务/检查点查询。"""

    def __init__(self, transaction=None, checkpoints=None, total=0, rows=None):
        self.transaction = transaction
        self.checkpoints = checkpoints or []
        self.total = total
        self.rows = rows or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT COUNT(*) AS CNT FROM PAM_CHANGE_TRANSACTIONS'):
            return _Result([{'cnt': self.total}])
        if text.startswith('SELECT * FROM PAM_CHANGE_TRANSACTIONS WHERE ID ='):
            return _Result([self.transaction] if self.transaction else [])
        if text.startswith('SELECT ID FROM PAM_CHANGE_TRANSACTIONS'):
            return _Result([{'id': self.transaction['id']}] if self.transaction else [])
        if text.startswith('SELECT * FROM PAM_CHANGE_TRANSACTIONS'):
            return _Result(self.rows)
        if text.startswith('SELECT * FROM PAM_ROLLBACK_CHECKPOINTS WHERE CHANGE_TRANSACTION_ID'):
            return _Result(self.checkpoints)
        if text.startswith('SELECT ID FROM PAM_ROLLBACK_CHECKPOINTS'):
            ids = {item['id'] for item in self.checkpoints}
            return _Result([{'id': params[0]}] if params[0] in ids else [])
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _request(data=None, params=None):
    return SimpleNamespace(
        method='POST',
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = PamChangeTransactionViewSet()
    view.request = request
    return view


def _transaction(**overrides):
    payload = {
        'id': 'chg_1',
        'tenant_id': 'tenant-default',
        'session_id': 'session-1',
        'device_id': 'device-1',
        'ticket_id': 'CHG-1',
        'state': 'draft',
        'risk_level': 'L3',
        'diff_json': '{"summary": "调整 ACL"}',
        'rollback_plan_json': '{"plan": "回滚 ACL"}',
        'created_by': 'tester',
        'target_type': 'device',
        'target_name': 'edge-sw',
        'config_diff_id': '',
        'verification_state': 'pending',
        'rollback_state': 'not_requested',
        'commit_model': 'direct',
        'created_at': '2026-12-03T00:00:00+00:00',
        'updated_at': '2026-12-03T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


def _checkpoint(**overrides):
    payload = {
        'id': 'chk_1',
        'tenant_id': 'tenant-default',
        'change_transaction_id': 'chg_1',
        'device_id': 'device-1',
        'checkpoint_type': 'pre_change',
        'snapshot_id': 'snap-1',
        'health_state': 'unknown',
        'verification_state': 'pending',
        'rollback_state': 'not_requested',
        'details_json': '{"note": "变更前"}',
        'created_at': '2026-12-03T00:00:00+00:00',
        'updated_at': '2026-12-03T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-pam-change-transaction-list'),
            '/api/netops/pam/change-transactions/',
        )
        self.assertEqual(
            reverse('netops-pam-change-transaction-checkpoints', args=['chg_1']),
            '/api/netops/pam/change-transactions/chg_1/checkpoints/',
        )
        self.assertEqual(
            reverse(
                'netops-pam-change-transaction-verify-checkpoint',
                args=['chg_1', 'chk_1'],
            ),
            '/api/netops/pam/change-transactions/chg_1/checkpoints/chk_1/verify/',
        )

    def test_permissions_split_view_and_operate(self):
        self.assertEqual(
            PamChangeTransactionViewSet.rbac_permissions['list'], 'netops.pam.view',
        )
        self.assertEqual(
            PamChangeTransactionViewSet.rbac_permissions['retrieve'], 'netops.pam.view',
        )
        for action in ('create', 'checkpoints', 'verify_checkpoint'):
            self.assertEqual(
                PamChangeTransactionViewSet.rbac_permissions[action],
                'netops.pam.operate',
            )


class CreateTransactionTests(SimpleTestCase):
    def test_rejects_invalid_payload(self):
        with self.assertRaisesMessage(ValueError, '风险等级'):
            change_transaction_ops.create_transaction({'risk_level': 'L9'}, 'tester')
        with self.assertRaisesMessage(ValueError, '变更说明必须是 JSON 对象'):
            change_transaction_ops.create_transaction({'diff': ['x']}, 'tester')
        with self.assertRaisesMessage(ValueError, '目标名称不能超过'):
            change_transaction_ops.create_transaction({'target_name': 'x' * 201}, 'tester')
        with self.assertRaisesMessage(ValueError, '创建人不能为空'):
            change_transaction_ops.create_transaction({}, '')

    def test_calls_engine_with_tenant_and_projects_result(self):
        engine_result = _transaction(diff={'summary': '调整 ACL'}, rollback_plan={'plan': '回滚 ACL'})
        engine_result.pop('diff_json')
        engine_result.pop('rollback_plan_json')
        with mock.patch(
            'netops.engine.services.pam_audit_service.create_change_transaction',
            return_value=engine_result,
        ) as create:
            payload = change_transaction_ops.create_transaction({
                'device_id': 'device-1',
                'ticket_id': 'CHG-1',
                'risk_level': 'l4',
                'diff': {'summary': '调整 ACL'},
                'rollback_plan': {'plan': '回滚 ACL'},
                'target_name': 'edge-sw',
            }, 'tester')
        kwargs = create.call_args.kwargs
        self.assertEqual(kwargs['tenant_id'], 'tenant-default')
        self.assertEqual(kwargs['created_by'], 'tester')
        self.assertEqual(kwargs['risk_level'], 'L4')
        self.assertEqual(kwargs['diff'], {'summary': '调整 ACL'})
        self.assertEqual(payload['id'], 'chg_1')
        self.assertEqual(payload['diff'], {'summary': '调整 ACL'})
        self.assertNotIn('tenant_id', payload)


class ListAndDetailTests(SimpleTestCase):
    def test_list_filters_and_projects_without_plan(self):
        conn = _Conn(total=1, rows=[_transaction()])
        payload = change_transaction_ops.list_transactions(
            conn,
            {'state': 'draft', 'device_id': 'device-1', 'keyword': 'edge', 'page': '2'},
        )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page'], 2)
        item = payload['items'][0]
        self.assertNotIn('diff', item)
        self.assertNotIn('tenant_id', item)
        self.assertEqual(item['id'], 'chg_1')
        count_sql, count_args = conn.calls[0]
        self.assertIn('STATE = ?', count_sql)
        self.assertIn('DEVICE_ID = ?', count_sql)
        self.assertIn('LOWER(TICKET_ID) LIKE ?', count_sql)
        self.assertEqual(count_args[0], 'tenant-default')
        self.assertEqual(count_args[-1], '%edge%')

    def test_page_size_is_capped(self):
        conn = _Conn(total=0)
        payload = change_transaction_ops.list_transactions(conn, {'page_size': '500'})
        self.assertEqual(payload['page_size'], change_transaction_ops.MAX_PAGE_SIZE)

    def test_detail_returns_checkpoints(self):
        conn = _Conn(
            transaction=_transaction(),
            checkpoints=[_checkpoint()],
        )
        payload = change_transaction_ops.load_transaction(conn, 'chg_1')
        self.assertEqual(payload['diff'], {'summary': '调整 ACL'})
        self.assertEqual(payload['rollback_plan'], {'plan': '回滚 ACL'})
        self.assertEqual(payload['checkpoints'][0]['details'], {'note': '变更前'})
        self.assertNotIn('details_json', payload['checkpoints'][0])

    def test_missing_transaction(self):
        with self.assertRaisesMessage(LookupError, '变更事务不存在'):
            change_transaction_ops.load_transaction(_Conn(), 'chg_x')


class CheckpointTests(SimpleTestCase):
    def test_create_requires_existing_transaction(self):
        with self.assertRaisesMessage(LookupError, '变更事务不存在'):
            change_transaction_ops.create_checkpoint(_Conn(), 'chg_x', {})

    def test_create_validates_type(self):
        conn = _Conn(transaction=_transaction())
        with self.assertRaisesMessage(ValueError, '检查点类型'):
            change_transaction_ops.create_checkpoint(
                conn, 'chg_1', {'checkpoint_type': 'manual'},
            )

    def test_create_calls_engine(self):
        conn = _Conn(transaction=_transaction())
        with mock.patch(
            'netops.engine.services.pam_audit_service.create_rollback_checkpoint',
            return_value=_checkpoint(),
        ) as create:
            payload = change_transaction_ops.create_checkpoint(
                conn, 'chg_1', {'checkpoint_type': 'post_change', 'details': {'note': 'x'}},
            )
        self.assertEqual(create.call_args.kwargs['change_transaction_id'], 'chg_1')
        self.assertEqual(payload['id'], 'chk_1')
        self.assertEqual(payload['details'], {'note': '变更前'})

    def test_verify_rejects_foreign_checkpoint(self):
        conn = _Conn(transaction=_transaction(), checkpoints=[])
        with self.assertRaisesMessage(LookupError, '不属于该变更事务'):
            change_transaction_ops.verify_checkpoint(
                conn, 'chg_1', 'chk_x', {'health_state': 'UP', 'passed': True},
            )

    def test_verify_validates_health_state(self):
        conn = _Conn(transaction=_transaction(), checkpoints=[_checkpoint()])
        with self.assertRaisesMessage(ValueError, '健康状态'):
            change_transaction_ops.verify_checkpoint(
                conn, 'chg_1', 'chk_1', {'health_state': 'GOOD'},
            )

    def test_verify_passes_bool_and_details(self):
        conn = _Conn(transaction=_transaction(), checkpoints=[_checkpoint()])
        with mock.patch(
            'netops.engine.services.pam_audit_service.verify_rollback_checkpoint',
            return_value={
                'id': 'chk_1', 'health_state': 'DOWN', 'verification_state': 'failed',
                'rollback_state': 'requested', 'rollback_execution': 'not_started',
            },
        ) as verify:
            payload = change_transaction_ops.verify_checkpoint(
                conn, 'chg_1', 'chk_1',
                {'health_state': 'down', 'passed': 'false', 'details': {'probe': 'x'}},
            )
        kwargs = verify.call_args.kwargs
        self.assertEqual(kwargs['health_state'], 'DOWN')
        self.assertFalse(kwargs['passed'])
        self.assertEqual(kwargs['tenant_id'], 'tenant-default')
        self.assertEqual(payload['rollback_state'], 'requested')


class ViewTests(SimpleTestCase):
    def test_create_mirrors_event(self):
        engine_result = _transaction(diff={}, rollback_plan={})
        engine_result.pop('diff_json')
        engine_result.pop('rollback_plan_json')
        with mock.patch.object(
            pam_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.engine.services.pam_audit_service.create_change_transaction',
            return_value=engine_result,
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value={'username': 'tester'},
        ), mock.patch.object(pam_views, 'mirror_event') as event:
            response = _view(_request({'risk_level': 'L2'})).create(_request({'risk_level': 'L2'}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.pam.change_transaction.create',
        )

    def test_create_failure_mirrors_and_translates(self):
        with mock.patch.object(
            pam_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.engine.services.pam_audit_service.create_change_transaction',
            side_effect=_EngineError('变更说明必须是 JSON 对象。', 400),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value={'username': 'tester'},
        ), mock.patch.object(pam_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '变更说明必须是 JSON 对象'):
                _view(_request({'diff': ['x']})).create(_request({'diff': ['x']}))
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.pam.change_transaction.create',
        )

    def test_list_and_retrieve_use_connection(self):
        with mock.patch.object(
            pam_views, 'engine_connection',
            lambda: _connection(_Conn(total=1, rows=[_transaction()])),
        ):
            payload = PamChangeTransactionViewSet().list(_request()).data
        self.assertEqual(payload['total'], 1)
        with mock.patch.object(
            pam_views, 'engine_connection',
            lambda: _connection(_Conn(transaction=_transaction())),
        ):
            detail = PamChangeTransactionViewSet().retrieve(_request(), pk='chg_1').data
        self.assertEqual(detail['id'], 'chg_1')

    def test_checkpoint_and_verify_mirror_events(self):
        conn = _Conn(transaction=_transaction(), checkpoints=[_checkpoint()])
        with mock.patch.object(
            pam_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.pam_audit_service.create_rollback_checkpoint',
            return_value=_checkpoint(),
        ), mock.patch.object(pam_views, 'mirror_event') as event:
            response = PamChangeTransactionViewSet().checkpoints(
                _request({'checkpoint_type': 'pre_change'}), pk='chg_1',
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.pam.rollback_checkpoint.create',
        )
        with mock.patch.object(
            pam_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.pam_audit_service.verify_rollback_checkpoint',
            return_value={
                'id': 'chk_1', 'health_state': 'UP',
                'verification_state': 'passed', 'rollback_state': 'not_requested',
            },
        ), mock.patch.object(pam_views, 'mirror_event') as event:
            response = PamChangeTransactionViewSet().verify_checkpoint(
                _request({'health_state': 'UP', 'passed': True}),
                pk='chg_1', checkpoint_id='chk_1',
            )
        self.assertEqual(response.data['verification_state'], 'passed')
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.pam.rollback_checkpoint.verify',
        )


class _EngineError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code
