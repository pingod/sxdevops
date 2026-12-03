"""PAM 会话操作摘要接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import session_summary_ops
from netops.pam import views as pam_views
from netops.pam.views import PamSessionViewSet

ENGINE = 'netops.engine.services.pam_audit_service.generate_session_summary'
URL = '/api/netops/pam/sessions/s1/summary/'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, exists=True):
        self.exists = exists
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID FROM PAM_SESSIONS'):
            return _Result([{'id': params[0]}] if self.exists else [])
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _request():
    return SimpleNamespace(
        method='GET',
        query_params={},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_result(**overrides):
    payload = {
        'id': 'sum_1',
        'tenant_id': 'tenant-default',
        'session_id': 's1',
        'command_count': 5,
        'configuration_command_count': 2,
        'high_risk_count': 1,
        'blocked_count': 1,
        'commands_by_action': {'CONFIG_CHANGE': 2, 'SHOW_COMMAND': 3},
        'final_verification': 'REVIEW',
        'generated_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_summary_route_reverses(self):
        self.assertEqual(
            reverse('netops-pam-session-summary', kwargs={'pk': 's1'}), URL,
        )

    def test_summary_requires_pam_view(self):
        self.assertEqual(
            PamSessionViewSet.rbac_permissions['summary'], 'netops.pam.view',
        )


class SummaryOpsTests(SimpleTestCase):
    def _run(self, conn=None, engine=None, tenant_id=''):
        with mock.patch(ENGINE, engine or mock.Mock(return_value=_engine_result())):
            return session_summary_ops.get_summary(
                conn or _Conn(), 's1', tenant_id=tenant_id,
            )

    def test_projects_whitelisted_summary(self):
        payload = self._run()
        self.assertEqual(payload, {
            'session_id': 's1',
            'command_count': 5,
            'configuration_command_count': 2,
            'high_risk_count': 1,
            'blocked_count': 1,
            'commands_by_action': {'CONFIG_CHANGE': 2, 'SHOW_COMMAND': 3},
            'final_verification': 'REVIEW',
            'generated_at': '2026-12-03T10:00:00+00:00',
        })
        self.assertNotIn('tenant_id', payload)
        self.assertNotIn('id', payload)

    def test_tenant_defaults_and_is_forwarded(self):
        engine = mock.Mock(return_value=_engine_result())
        self._run(engine=engine)
        self.assertEqual(engine.call_args.kwargs['tenant_id'], 'tenant-default')
        self.assertEqual(engine.call_args.kwargs['generated_by'], 'sxdevops')

        engine = mock.Mock(return_value=_engine_result())
        self._run(engine=engine, tenant_id='tenant-a')
        self.assertEqual(engine.call_args.kwargs['tenant_id'], 'tenant-a')

    def test_missing_session_is_not_found(self):
        with self.assertRaisesMessage(LookupError, 'PAM 会话不存在'):
            session_summary_ops.get_summary(_Conn(exists=False), 's1')

    def test_empty_session_id_is_rejected(self):
        for value in ('', '   ', None):
            with self.assertRaisesMessage(ValueError, '会话 ID 不能为空。'):
                session_summary_ops.get_summary(_Conn(), value)

    def test_counts_and_actions_are_normalized(self):
        engine = mock.Mock(return_value=_engine_result(
            command_count='7',
            high_risk_count=None,
            commands_by_action={'CONFIG_CHANGE': '2', 'BAD': object()},
            final_verification='',
        ))
        payload = self._run(engine=engine)
        self.assertEqual(payload['command_count'], 7)
        self.assertEqual(payload['high_risk_count'], 0)
        self.assertEqual(payload['commands_by_action']['CONFIG_CHANGE'], 2)
        self.assertEqual(payload['commands_by_action']['BAD'], 0)
        self.assertEqual(payload['final_verification'], 'unknown')

    def test_non_mapping_engine_result_is_projected(self):
        payload = self._run(engine=mock.Mock(return_value=None))
        self.assertEqual(payload['session_id'], 's1')
        self.assertEqual(payload['command_count'], 0)
        self.assertEqual(payload['commands_by_action'], {})

    def test_engine_value_error_is_translated(self):
        engine = mock.Mock(side_effect=ValueError('bad rows'))
        with self.assertRaisesMessage(ValueError, '生成会话摘要失败'):
            self._run(engine=engine)


class ViewTests(SimpleTestCase):
    def _call(self, tenant_id='tenant-a'):
        view = PamSessionViewSet()
        request = _request()
        view.request = request
        with mock.patch.object(PamSessionViewSet, 'netops_user', return_value={'tenant_id': tenant_id}):
            with mock.patch.object(pam_views, 'engine_connection', lambda: _connection(_Conn())):
                return view.summary(request, pk='s1')

    def test_view_returns_summary_and_forwards_tenant(self):
        payload = {'session_id': 's1', 'command_count': 1}
        with mock.patch.object(session_summary_ops, 'get_summary', return_value=payload) as getter:
            response = self._call()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(getter.call_args.kwargs['tenant_id'], 'tenant-a')

    def test_view_maps_lookup_error_to_404(self):
        with mock.patch.object(
            session_summary_ops, 'get_summary', side_effect=LookupError('PAM 会话不存在'),
        ):
            with self.assertRaisesMessage(NotFound, 'PAM 会话不存在'):
                self._call()

    def test_view_maps_value_error_to_400(self):
        with mock.patch.object(
            session_summary_ops, 'get_summary', side_effect=ValueError('会话 ID 不能为空。'),
        ):
            with self.assertRaisesMessage(ValidationError, '会话 ID 不能为空。'):
                self._call()
