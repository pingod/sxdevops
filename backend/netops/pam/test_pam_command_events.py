"""PAM 会话结构化命令事件的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import services
from netops.pam import views as pam_views
from netops.pam.views import PamSessionViewSet

URL = '/api/netops/pam/sessions/s1/command-events/'


class _Result:
    def __init__(self, rows=None, one=None):
        self.rows = list(rows or [])
        self.one = one

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, exists=True, rows=None, total=0):
        self.exists = exists
        self.rows = list(rows or [])
        self.total = total
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'COUNT(*) AS TOTAL' in text:
            return _Result(one={'total': self.total})
        if text.startswith('SELECT ID FROM PAM_SESSIONS'):
            return _Result(one={'id': params[0]} if self.exists else None)
        return _Result(rows=self.rows)


@contextmanager
def _connection(conn):
    yield conn


def _request(query_params=None):
    return SimpleNamespace(
        method='GET',
        data={},
        query_params=query_params or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _row(**overrides):
    payload = {
        'id': 'ce1',
        'command_index': 3,
        'command_safe': 'display current-configuration',
        'canonical_action': 'show_running_config',
        'vendor_platform': 'huawei_vrp',
        'cli_mode': 'system',
        'risk_level': 'l2',
        'risk_dimensions_json': '{"config_read": true}',
        'policy_decision': 'allow',
        'confirmation_required': 1,
        'accepted_state': 'accepted',
        'execution_status': 'completed',
        'started_at': '2026-12-04T10:00:01+00:00',
        'finished_at': '2026-12-04T10:00:03+00:00',
        'created_at': '2026-12-04T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_command_events_route_reverses(self):
        self.assertEqual(
            reverse('netops-pam-session-command-events', kwargs={'pk': 's1'}),
            URL,
        )

    def test_command_events_requires_view_permission(self):
        self.assertEqual(
            PamSessionViewSet.rbac_permissions['command_events'],
            'netops.pam.view',
        )


class ListCommandEventsTests(SimpleTestCase):
    def _call(self, conn, **kwargs):
        with mock.patch.object(services, 'engine_connection', lambda: _connection(conn)):
            return services.list_session_command_events('s1', **kwargs)

    def test_projects_whitelist_and_parses_risk_dimensions(self):
        conn = _Conn(rows=[_row()], total=12)
        payload = self._call(conn, limit=20, offset=40)
        self.assertEqual(payload['total'], 12)
        self.assertEqual(payload['limit'], 20)
        self.assertEqual(payload['offset'], 40)
        item = payload['items'][0]
        self.assertEqual(item['command_safe'], 'display current-configuration')
        self.assertEqual(item['canonical_action'], 'show_running_config')
        self.assertEqual(item['risk_level'], 'L2')
        self.assertEqual(item['risk_dimensions'], {'config_read': True})
        self.assertTrue(item['confirmation_required'])
        self.assertEqual(item['finished_at'], '2026-12-04T10:00:03+00:00')
        self.assertNotIn('risk_dimensions_json', item)
        self.assertNotIn('approval_id', item)
        self.assertNotIn('operation_event_id', item)

    def test_invalid_risk_dimensions_fall_back_to_empty_object(self):
        conn = _Conn(rows=[_row(risk_dimensions_json='not-json')], total=1)
        item = self._call(conn)['items'][0]
        self.assertEqual(item['risk_dimensions'], {})

    def test_missing_session_raises_lookup_error(self):
        conn = _Conn(exists=False)
        with self.assertRaisesMessage(LookupError, 'PAM 会话不存在'):
            self._call(conn)

    def test_pagination_is_forwarded_to_sql(self):
        conn = _Conn(rows=[], total=0)
        self._call(conn, limit=25, offset=50)
        row_call = next(call for call in conn.calls if 'LIMIT ? OFFSET ?' in call[0])
        self.assertEqual(row_call[1], ('s1', 25, 50))

    def test_limit_and_offset_are_bounded(self):
        conn = _Conn()
        for value in (0, 501, True, 'abc', None):
            with self.assertRaisesMessage(ValueError, 'limit'):
                self._call(conn, limit=value)
        for value in (-1, True, 'abc', None):
            with self.assertRaisesMessage(ValueError, 'offset'):
                self._call(conn, limit=20, offset=value)

    def test_session_id_is_required_and_bounded(self):
        with self.assertRaisesMessage(ValueError, 'session_id 不能为空'):
            services.list_session_command_events('', limit=20, offset=0)
        with self.assertRaisesMessage(ValueError, '不能超过 128 个字符'):
            services.list_session_command_events('x' * 129, limit=20, offset=0)


class ViewTests(SimpleTestCase):
    def _call(self, query_params):
        view = PamSessionViewSet()
        return view.command_events(_request(query_params), pk='s1')

    def test_view_returns_payload_and_forwards_pagination(self):
        payload = {'items': [], 'total': 0, 'limit': 50, 'offset': 100}
        with mock.patch.object(
            pam_views.services, 'list_session_command_events', return_value=payload,
        ) as call:
            response = self._call({'limit': '50', 'offset': '100'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        call.assert_called_once_with('s1', limit='50', offset='100')

    def test_view_defaults_to_limit_100_and_offset_0(self):
        with mock.patch.object(
            pam_views.services, 'list_session_command_events',
            return_value={'items': [], 'total': 0, 'limit': 100, 'offset': 0},
        ) as call:
            self._call({})
        call.assert_called_once_with('s1', limit=100, offset=0)

    def test_view_maps_validation_error_to_400(self):
        with mock.patch.object(
            pam_views.services, 'list_session_command_events',
            side_effect=ValueError('limit 必须在 1–500 之间。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'limit 必须在 1–500 之间'):
                self._call({'limit': '0'})

    def test_view_maps_missing_session_to_404(self):
        with mock.patch.object(
            pam_views.services, 'list_session_command_events',
            side_effect=LookupError('PAM 会话不存在'),
        ):
            with self.assertRaisesMessage(NotFound, 'PAM 会话不存在'):
                self._call({})
