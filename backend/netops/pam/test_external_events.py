"""PAM 外发审计事件接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import external_event_ops
from netops.pam import external_event_views
from netops.pam.external_event_views import PamExternalEventView

ENGINE = 'netops.engine.services.pam_audit_service.queue_external_event'
URL = '/api/netops/pam/external-events/'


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


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_result(**overrides):
    payload = {
        'id': 'ext_1',
        'tenant_id': 'tenant-default',
        'session_id': 's1',
        'destination_type': 'json',
        'state': 'queued',
        'metadata_keys': ['action', 'risk'],
        'created_at': '2026-12-03T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_external_event_route_reverses(self):
        self.assertEqual(reverse('netops-pam-external-event'), URL)

    def test_external_event_requires_operate(self):
        self.assertEqual(
            PamExternalEventView.required_permissions, ('netops.pam.operate',),
        )


class NormalizeTests(SimpleTestCase):
    def test_destination_defaults_to_json(self):
        self.assertEqual(external_event_ops.normalize_destination(None), 'json')
        self.assertEqual(external_event_ops.normalize_destination(' SYSLOG '), 'syslog')

    def test_unsupported_destination_is_rejected(self):
        for value in ('ftp', 'file', 'smtp'):
            with self.assertRaisesMessage(ValueError, '不支持的外发目标类型'):
                external_event_ops.normalize_destination(value)

    def test_event_type_is_sanitized(self):
        self.assertEqual(
            external_event_ops.normalize_event_type('pam audit#1'),
            'pam_audit_1',
        )
        self.assertEqual(external_event_ops.normalize_event_type(''), 'pam.audit')

    def test_event_type_length_is_bounded(self):
        with self.assertRaisesMessage(ValueError, '不能超过 100 个字符'):
            external_event_ops.normalize_event_type('a' * 101)

    def test_session_id_is_bounded(self):
        self.assertIsNone(external_event_ops.normalize_session_id(''))
        with self.assertRaisesMessage(ValueError, '不能超过 128 个字符'):
            external_event_ops.normalize_session_id('s' * 129)

    def test_payload_must_be_object(self):
        self.assertEqual(external_event_ops.normalize_payload(None), {})
        for value in ('raw', [1, 2], 3):
            with self.assertRaisesMessage(ValueError, 'payload 必须是 JSON 对象'):
                external_event_ops.normalize_payload(value)

    def test_payload_size_is_bounded(self):
        with self.assertRaisesMessage(ValueError, '不能超过 32768 字节'):
            external_event_ops.normalize_payload({'raw_output': 'x' * 33000})


class QueueEventTests(SimpleTestCase):
    def _run(self, data, conn=None, engine=None, tenant_id=''):
        with mock.patch(ENGINE, engine or mock.Mock(return_value=_engine_result())) as call:
            payload = external_event_ops.queue_event(
                conn or _Conn(), data, tenant_id=tenant_id,
            )
        return payload, call

    def test_queues_and_projects_event(self):
        payload, call = self._run(
            {
                'destination_type': 'syslog',
                'event_type': 'pam.audit',
                'session_id': 's1',
                'payload': {'action': 'copy', 'risk': 'L1'},
            },
            engine=mock.Mock(return_value=_engine_result(destination_type='syslog')),
            tenant_id='tenant-a',
        )
        call.assert_called_once_with(
            tenant_id='tenant-a',
            session_id='s1',
            event_type='pam.audit',
            destination_type='syslog',
            payload={'action': 'copy', 'risk': 'L1'},
        )
        self.assertEqual(payload, {
            'id': 'ext_1',
            'session_id': 's1',
            'event_type': 'pam.audit',
            'destination_type': 'syslog',
            'state': 'queued',
            'metadata_keys': ['action', 'risk'],
            'created_at': '2026-12-03T10:00:00+00:00',
        })
        self.assertNotIn('tenant_id', payload)

    def test_missing_session_is_not_found(self):
        with mock.patch(ENGINE) as call:
            with self.assertRaisesMessage(LookupError, 'PAM 会话不存在'):
                external_event_ops.queue_event(
                    _Conn(exists=False), {'session_id': 's1'},
                )
        call.assert_not_called()

    def test_session_is_optional(self):
        payload, call = self._run({})
        self.assertIsNone(payload['session_id'])
        self.assertIsNone(call.call_args.kwargs['session_id'])

    def test_tenant_defaults(self):
        _payload, call = self._run({})
        self.assertEqual(call.call_args.kwargs['tenant_id'], 'tenant-default')

    def test_invalid_payload_does_not_reach_engine(self):
        with mock.patch(ENGINE) as call:
            with self.assertRaisesMessage(ValueError, 'payload 必须是 JSON 对象'):
                external_event_ops.queue_event(_Conn(), {'payload': 'raw'})
        call.assert_not_called()

    def test_engine_unsupported_destination_is_translated(self):
        engine = mock.Mock(side_effect=ValueError('unsupported external event destination'))
        with self.assertRaisesMessage(ValueError, '不支持的外发目标类型'):
            self._run({'destination_type': 'json'}, engine=engine)


class ViewTests(SimpleTestCase):
    def _call(self, data):
        view = PamExternalEventView()
        request = _request(data)
        view.request = request
        with mock.patch.object(PamExternalEventView, 'netops_user', return_value={'tenant_id': 'tenant-a'}):
            with mock.patch.object(external_event_views, 'engine_connection', lambda: _connection(_Conn())):
                with mock.patch.object(external_event_views, 'mirror_event') as mirror:
                    response = view.post(request)
        return response, mirror

    def test_view_queues_event_and_writes_event_wall(self):
        projected = {
            'id': 'ext_1', 'session_id': 's1', 'event_type': 'pam.audit',
            'destination_type': 'syslog', 'state': 'queued',
            'metadata_keys': [], 'created_at': 'now',
        }
        with mock.patch.object(external_event_ops, 'queue_event', return_value=projected) as queue:
            response, mirror = self._call({'destination_type': 'syslog'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, projected)
        self.assertEqual(queue.call_args.kwargs['tenant_id'], 'tenant-a')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'pam.audit.external_event.queue',
        )

    def test_view_maps_validation_error_to_400(self):
        with mock.patch.object(external_event_ops, 'queue_event', side_effect=ValueError('payload 必须是 JSON 对象。')):
            with self.assertRaisesMessage(ValidationError, 'payload 必须是 JSON 对象'):
                self._call({'payload': 'raw'})

    def test_view_maps_lookup_error_to_404(self):
        with mock.patch.object(external_event_ops, 'queue_event', side_effect=LookupError('PAM 会话不存在')):
            with self.assertRaisesMessage(NotFound, 'PAM 会话不存在'):
                self._call({'session_id': 's1'})
