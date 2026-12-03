"""告警邮件通道（SMTP）配置档案的单元测试。

不连接真实数据库、不发起真实 SMTP 连接或发信。
"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services import notification_service
from netops.monitoring import email_profile_ops
from netops.monitoring.email_profile_views import (
    AlertEmailProfileViewSet, EmailTestFailed,
)

PROFILE_ROW = {
    'id': 'smtp-1',
    'tenant_id': 'tenant-default',
    'name': 'primary',
    'display_name': '值班邮件',
    'enabled': True,
    'host': 'smtp.example.com',
    'port': 587,
    'security': 'starttls',
    'username': 'netops',
    'password_ciphertext': 'cipher',
    'from_address': 'netops@example.com',
    'from_name': 'Nexora',
    'reply_to': '',
    'connect_timeout_seconds': 10,
    'send_timeout_seconds': 20,
    'rate_limit_per_minute': 60,
    'recipient_targets_json': json.dumps([{'kind': 'group', 'group_name': 'ops'}]),
    'created_by': 'admin',
    'created_at': '2026-12-03T00:00:00+00:00',
    'updated_by': 'admin',
    'updated_at': '2026-12-03T00:00:00+00:00',
}

USERS = [
    {
        'id': 'user-1',
        'username': 'operator',
        'display_name': '值班员',
        'email': 'operator@example.com',
        'group_name': 'ops',
    },
    {
        'id': 'user-2',
        'username': 'auditor',
        'display_name': '',
        'email': '',
        'group_name': '',
    },
]


class _Cursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _Conn:
    def __init__(self, profiles=None, users=None):
        self.profiles = [dict(item) for item in (profiles or [])]
        self.users = list(users if users is not None else USERS)
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        norm = ' '.join(sql.split()).upper()
        self.statements.append((norm, tuple(params)))
        if norm.startswith('SELECT * FROM NOTIFICATION_SMTP_CONFIGS WHERE TENANT_ID = ? AND ID = ?'):
            match = [
                item for item in self.profiles
                if item['tenant_id'] == params[0] and item['id'] == params[1]
            ]
            return _Cursor(match[:1])
        if norm.startswith('SELECT * FROM NOTIFICATION_SMTP_CONFIGS WHERE TENANT_ID = ? ORDER BY'):
            rows = [item for item in self.profiles if item['tenant_id'] == params[0]]
            return _Cursor(rows)
        if norm.startswith('SELECT 1 FROM USERS'):
            if 'GROUP_NAME' in norm:
                rows = [
                    item for item in self.users
                    if item.get('group_name') == params[0]
                ]
            else:
                rows = [item for item in self.users if item.get('id') == params[0]]
            return _Cursor([{'present': 1}] if rows else [])
        if norm.startswith('INSERT INTO NOTIFICATION_SMTP_CONFIGS'):
            row = {
                'id': params[0],
                'tenant_id': params[1],
                'name': params[2],
                'display_name': params[3],
                'enabled': bool(params[4]),
                'host': params[5],
                'port': params[6],
                'security': params[7],
                'username': params[8],
                'password_ciphertext': params[9],
                'from_address': params[10],
                'from_name': params[11],
                'reply_to': params[12],
                'connect_timeout_seconds': params[13],
                'send_timeout_seconds': params[14],
                'rate_limit_per_minute': params[15],
                'recipient_targets_json': params[16],
                'created_by': params[17],
                'created_at': params[18],
                'updated_by': params[19],
                'updated_at': params[20],
            }
            for index, item in enumerate(self.profiles):
                if (item['tenant_id'], item['name']) == (row['tenant_id'], row['name']):
                    self.profiles[index] = row
                    break
            else:
                self.profiles.append(row)
            return _Cursor()
        if norm.startswith('UPDATE NOTIFICATION_SMTP_CONFIGS SET ENABLED'):
            for item in self.profiles:
                if item['tenant_id'] == params[3] and item['id'] == params[4]:
                    item['enabled'] = bool(params[0])
            return _Cursor()
        if norm.startswith('DELETE FROM NOTIFICATION_SMTP_CONFIGS'):
            self.profiles = [
                item for item in self.profiles
                if not (item['tenant_id'] == params[0] and item['id'] == params[1])
            ]
            return _Cursor()
        if norm.startswith('SELECT ID, USERNAME, DISPLAY_NAME, EMAIL, GROUP_NAME FROM USERS'):
            return _Cursor(self.users)
        raise AssertionError(f'unexpected SQL: {norm}')

    def commit(self):
        self.commits += 1


def _request(data=None, params=None, method='POST', user=None):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=user or SimpleNamespace(
            username='tester', email='tester@example.com',
        ),
    )


class EmailProfileRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        cases = {
            'netops-alert-email-profile-list': ('/api/netops/alert-email-profiles/', {}),
            'netops-alert-email-profile-detail': (
                '/api/netops/alert-email-profiles/smtp-1/', {'pk': 'smtp-1'},
            ),
            'netops-alert-email-profile-enabled': (
                '/api/netops/alert-email-profiles/smtp-1/enabled/', {'pk': 'smtp-1'},
            ),
            'netops-alert-email-profile-test-connection': (
                '/api/netops/alert-email-profiles/smtp-1/test-connection/',
                {'pk': 'smtp-1'},
            ),
            'netops-alert-email-profile-test-email': (
                '/api/netops/alert-email-profiles/smtp-1/test/', {'pk': 'smtp-1'},
            ),
            'netops-alert-email-profile-recipients': (
                '/api/netops/alert-email-profiles/recipients/', {},
            ),
        }
        for name, (expected, kwargs) in cases.items():
            self.assertEqual(reverse(name, kwargs=kwargs), expected)

    def test_actions_are_registered_for_rbac_surface(self):
        for action in (
            'list', 'retrieve', 'recipients', 'create', 'update',
            'partial_update', 'destroy', 'enabled', 'test_connection', 'test_email',
        ):
            self.assertIn(action, AlertEmailProfileViewSet.rbac_permissions)


class EmailProfileOpsTests(SimpleTestCase):
    def test_list_masks_password_and_projects_whitelist(self):
        conn = _Conn([PROFILE_ROW])
        payload = email_profile_ops.list_profiles(conn)
        item = payload['items'][0]
        self.assertEqual(item['id'], 'smtp-1')
        self.assertTrue(item['has_password'])
        self.assertTrue(item['configured'])
        self.assertEqual(item['recipient_targets'], [{'kind': 'group', 'group_name': 'ops'}])
        self.assertNotIn('password_ciphertext', item)
        self.assertNotIn('cipher', json.dumps(item))
        self.assertFalse(item['inherited'])

    def test_get_profile_missing_raises_lookup(self):
        with self.assertRaises(LookupError):
            email_profile_ops.get_profile(_Conn(), 'missing')

    def test_create_encrypts_password_and_sets_defaults(self):
        conn = _Conn()
        with mock.patch.object(
            email_profile_ops, '_encrypt_password', return_value='new-cipher',
        ) as encrypt:
            result = email_profile_ops.save_profile(
                conn,
                {
                    'name': 'primary',
                    'display_name': '值班邮件',
                    'host': 'smtp.example.com',
                    'from_address': 'netops@example.com',
                    'username': 'netops',
                    'password': 'hidden',
                    'enabled': True,
                    'recipient_targets': [
                        {'kind': 'group', 'group_name': 'ops'},
                        {'kind': 'user', 'user_id': 'user-1'},
                    ],
                },
                user={'username': 'admin'},
            )
        encrypt.assert_called_once_with('hidden')
        self.assertEqual(result['id'].startswith('smtp_'), True)
        self.assertEqual(result['security'], 'starttls')
        self.assertEqual(result['port'], 587)
        self.assertTrue(result['has_password'])
        self.assertEqual(len(result['recipient_targets']), 2)
        self.assertEqual(conn.commits, 1)
        stored = conn.profiles[0]
        self.assertEqual(stored['password_ciphertext'], 'new-cipher')
        self.assertNotIn('hidden', json.dumps(stored, default=str))

    def test_create_requires_recipient_targets(self):
        conn = _Conn()
        with self.assertRaises(ValueError):
            email_profile_ops.save_profile(
                conn,
                {
                    'host': 'smtp.example.com',
                    'from_address': 'netops@example.com',
                    'recipient_targets': [],
                },
            )

    def test_create_rejects_unknown_recipient(self):
        conn = _Conn()
        with self.assertRaises(ValueError):
            email_profile_ops.save_profile(
                conn,
                {
                    'host': 'smtp.example.com',
                    'from_address': 'netops@example.com',
                    'recipient_targets': [{'kind': 'user', 'user_id': 'ghost'}],
                },
            )

    def test_create_rejects_invalid_security_and_email(self):
        conn = _Conn()
        base = {
            'host': 'smtp.example.com',
            'from_address': 'netops@example.com',
            'recipient_targets': [{'kind': 'group', 'group_name': 'ops'}],
        }
        with self.assertRaises(ValueError):
            email_profile_ops.save_profile(conn, {**base, 'security': 'plain'})
        with self.assertRaises(ValueError):
            email_profile_ops.save_profile(conn, {**base, 'from_address': 'not-an-email'})
        with self.assertRaises(ValueError):
            email_profile_ops.save_profile(conn, {**base, 'port': 70000})

    def test_update_keeps_password_when_omitted(self):
        conn = _Conn([PROFILE_ROW])
        result = email_profile_ops.save_profile(
            conn,
            {'display_name': '新名称', 'host': 'smtp2.example.com'},
            profile_id='smtp-1',
            user={'username': 'admin'},
        )
        self.assertEqual(result['display_name'], '新名称')
        self.assertEqual(result['host'], 'smtp2.example.com')
        self.assertTrue(result['has_password'])
        self.assertEqual(result['recipient_targets'], [{'kind': 'group', 'group_name': 'ops'}])
        self.assertEqual(conn.profiles[0]['name'], 'primary')

    def test_update_can_clear_password(self):
        conn = _Conn([PROFILE_ROW])
        result = email_profile_ops.save_profile(
            conn,
            {'clear_password': True},
            profile_id='smtp-1',
        )
        self.assertFalse(result['has_password'])
        self.assertEqual(conn.profiles[0]['password_ciphertext'], '')

    def test_update_missing_profile_raises_lookup(self):
        with self.assertRaises(LookupError):
            email_profile_ops.save_profile(_Conn(), {'host': 'x'}, profile_id='ghost')

    def test_set_enabled_and_delete(self):
        conn = _Conn([PROFILE_ROW])
        toggled = email_profile_ops.set_enabled(conn, 'smtp-1', False, user={'username': 'admin'})
        self.assertFalse(toggled['enabled'])
        deleted = email_profile_ops.delete_profile(conn, 'smtp-1')
        self.assertEqual(deleted, {
            'deleted': True, 'id': 'smtp-1', 'display_name': '值班邮件',
        })
        self.assertEqual(conn.profiles, [])
        with self.assertRaises(LookupError):
            email_profile_ops.delete_profile(conn, 'smtp-1')

    def test_list_recipients_groups_and_whitelist(self):
        payload = email_profile_ops.list_recipients(_Conn())
        self.assertEqual(payload['groups'], [{'name': 'ops', 'member_count': 1}])
        self.assertEqual(payload['users'][0]['id'], 'user-1')
        self.assertEqual(payload['users'][0]['email'], 'operator@example.com')
        self.assertNotIn('password', json.dumps(payload))


class EmailProfileViewTests(SimpleTestCase):
    def test_create_returns_201_and_mirrors_event(self):
        saved = {'id': 'smtp-1', 'display_name': '值班邮件', 'enabled': True}
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'save_profile', return_value=saved,
        ) as save, mock.patch(
            'netops.monitoring.email_profile_views.mirror_event',
        ) as mirrored:
            connection.return_value.__enter__.return_value = _Conn()
            response = AlertEmailProfileViewSet().create(
                _request({'host': 'smtp.example.com'}),
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, saved)
        self.assertEqual(save.call_args.kwargs['user'], {'username': 'tester'})
        mirrored.assert_called_once()
        self.assertEqual(
            mirrored.call_args.kwargs['action'],
            'netops.alert.email_profile.create',
        )

    def test_create_service_error_maps_to_validation_error(self):
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'save_profile', side_effect=ValueError('服务器地址必填。'),
        ):
            connection.return_value.__enter__.return_value = _Conn()
            with self.assertRaises(ValidationError):
                AlertEmailProfileViewSet().create(_request({}))

    def test_enabled_requires_boolean(self):
        with self.assertRaises(ValidationError):
            AlertEmailProfileViewSet().enabled(
                _request({'enabled': 'yes'}, method='POST'), pk='smtp-1',
            )

    def test_test_connection_success(self):
        engine = SimpleNamespace(
            test_smtp_connection=mock.Mock(
                return_value={'success': True, 'connected': True, 'authenticated': True},
            ),
        )
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'get_raw_profile', return_value=dict(PROFILE_ROW),
        ), mock.patch.object(
            notification_service, 'test_smtp_connection',
            engine.test_smtp_connection,
        ):
            connection.return_value.__enter__.return_value = _Conn([PROFILE_ROW])
            response = AlertEmailProfileViewSet().test_connection(
                _request(method='POST'), pk='smtp-1',
            )
        self.assertEqual(response.data, {
            'success': True, 'connected': True, 'authenticated': True,
        })

    def test_test_connection_failure_maps_to_502(self):
        engine = SimpleNamespace(
            test_smtp_connection=mock.Mock(
                return_value={'success': False, 'error_code': 'smtp_connect_failed'},
            ),
        )
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'get_raw_profile', return_value=dict(PROFILE_ROW),
        ), mock.patch.object(
            notification_service, 'test_smtp_connection',
            engine.test_smtp_connection,
        ):
            connection.return_value.__enter__.return_value = _Conn([PROFILE_ROW])
            with self.assertRaises(EmailTestFailed) as ctx:
                AlertEmailProfileViewSet().test_connection(
                    _request(method='POST'), pk='smtp-1',
                )
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn('smtp_connect_failed', str(ctx.exception.detail))

    def test_test_email_uses_request_user_email(self):
        sent = SimpleNamespace(
            send_email=mock.Mock(return_value={'success': True, 'recipient_count': 1}),
        )
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'get_raw_profile', return_value=dict(PROFILE_ROW),
        ), mock.patch.object(
            notification_service, 'send_email', sent.send_email,
        ), mock.patch(
            'netops.monitoring.email_profile_views.mirror_event',
        ) as mirrored:
            connection.return_value.__enter__.return_value = _Conn([PROFILE_ROW])
            response = AlertEmailProfileViewSet().test_email(
                _request({}, method='POST'), pk='smtp-1',
            )
        self.assertEqual(response.data, {'success': True, 'recipient_count': 1})
        self.assertEqual(sent.send_email.call_args.args[1], ['tester@example.com'])
        self.assertTrue(sent.send_email.call_args.kwargs['test_mode'])
        mirrored.assert_called_once()

    def test_test_email_rejects_bad_recipient(self):
        with self.assertRaises(ValidationError):
            AlertEmailProfileViewSet().test_email(
                _request({'recipient': 'bad'}, method='POST'), pk='smtp-1',
            )

    def test_test_email_requires_configured_email(self):
        requester = SimpleNamespace(username='nobody', email='')
        with self.assertRaises(ValidationError):
            AlertEmailProfileViewSet().test_email(
                _request(method='POST', user=requester), pk='smtp-1',
            )

    def test_recipients_returns_directory(self):
        directory = {'groups': [], 'users': []}
        with mock.patch(
            'netops.monitoring.email_profile_views.engine_connection',
        ) as connection, mock.patch.object(
            email_profile_ops, 'list_recipients', return_value=directory,
        ):
            connection.return_value.__enter__.return_value = _Conn()
            response = AlertEmailProfileViewSet().recipients(_request(method='GET'))
        self.assertEqual(response.data, directory)
