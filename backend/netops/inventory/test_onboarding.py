"""设备口令上手状态机：流转校验、凭据绑定、验证与视图单元测试。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.inventory import onboarding_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, device=None, credentials=None):
        self.device = device
        self.credentials = set(credentials or ())
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()).upper(), tuple(params)))
        text = ' '.join(sql.split()).upper()
        if text.startswith('SELECT * FROM DEVICES WHERE ID ='):
            return _Result([self.device] if self.device else [])
        if text.startswith('SELECT ID FROM CREDENTIALS WHERE ID ='):
            return _Result([{'id': params[0]}] if params[0] in self.credentials else [])
        return _Result()

    def commit(self):
        self.commits += 1


def _device(status='pending_credentials', **overrides):
    payload = {
        'id': 'device-1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'platform': 'cisco_ios',
        'vendor': 'cisco',
        'device_category': 'switch',
        'management_port': 22,
        'status': 'offline',
        'credential_id': '',
        'onboarding_status': status,
    }
    payload.update(overrides)
    return payload


@contextmanager
def _connection(conn):
    yield conn


def _request(data=None):
    return SimpleNamespace(
        data=data or {},
        query_params={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class OnboardingRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-device-onboard', args=['device-1']),
            '/api/netops/devices/device-1/onboard/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['onboard'], 'netops.device.manage',
        )


class TransitionTests(SimpleTestCase):
    def test_allowed_transitions(self):
        onboarding_ops.ensure_transition('pending_credentials', 'credentials_set')
        onboarding_ops.ensure_transition('credentials_set', 'verified')
        onboarding_ops.ensure_transition('verified', 'active')
        for status in ('credentials_set', 'verified', 'active'):
            onboarding_ops.ensure_transition(status, 'pending_credentials')

    def test_rejects_skipped_or_unknown_transitions(self):
        for current, target in (
            ('pending_credentials', 'verified'),
            ('active', 'credentials_set'),
            ('pending_credentials', 'pending_credentials'),
        ):
            with self.assertRaisesMessage(onboarding_ops.OnboardingConflict, '不能执行'):
                onboarding_ops.ensure_transition(current, target)

    def test_action_validation(self):
        self.assertEqual(onboarding_ops._action(' VERIFY '), 'verify')
        with self.assertRaisesMessage(ValueError, 'action 只接受'):
            onboarding_ops._action('approve')


class SetCredentialsTests(SimpleTestCase):
    def test_requires_credential_id(self):
        conn = _Conn(_device())
        with self.assertRaisesMessage(ValueError, '请选择要绑定的 SSH 凭据'):
            onboarding_ops.run(conn, 'device-1', {'action': 'set_credentials'})
        self.assertEqual(conn.commits, 0)

    def test_unknown_credential_is_rejected(self):
        conn = _Conn(_device())
        with self.assertRaisesMessage(LookupError, '凭据不存在'):
            onboarding_ops.run(
                conn, 'device-1',
                {'action': 'set_credentials', 'credential_id': 'cred-1'},
            )
        self.assertEqual(conn.commits, 0)

    def test_binds_existing_credential(self):
        conn = _Conn(_device(), credentials={'cred-1'})
        result = onboarding_ops.run(
            conn, 'device-1',
            {'action': 'set_credentials', 'credential_id': 'cred-1'},
        )
        self.assertEqual(result['onboarding_status'], 'credentials_set')
        self.assertEqual(result['previous_status'], 'pending_credentials')
        update = [call for call in conn.calls if call[0].startswith('UPDATE DEVICES')][0]
        self.assertEqual(update[1][0], 'cred-1')
        self.assertEqual(conn.commits, 1)


class VerifyActivateResetTests(SimpleTestCase):
    def test_verify_failure_keeps_status(self):
        conn = _Conn(_device('credentials_set'))
        with mock.patch.object(
            onboarding_ops, '_verify_ssh', return_value=(False, '认证失败。'),
        ):
            with self.assertRaisesMessage(ValueError, '连通性验证失败'):
                onboarding_ops.run(conn, 'device-1', {'action': 'verify'})
        self.assertEqual(conn.commits, 0)
        self.assertFalse([call for call in conn.calls if call[0].startswith('UPDATE')])

    def test_verify_success_moves_to_verified(self):
        conn = _Conn(_device('credentials_set'))
        with mock.patch.object(
            onboarding_ops, '_verify_ssh', return_value=(True, ''),
        ) as verify:
            result = onboarding_ops.run(conn, 'device-1', {'action': 'verify'})
        verify.assert_called_once()
        self.assertEqual(result['onboarding_status'], 'verified')
        self.assertEqual(conn.commits, 1)

    def test_activate_sets_device_online(self):
        conn = _Conn(_device('verified'))
        result = onboarding_ops.run(conn, 'device-1', {'action': 'activate'})
        self.assertEqual(result['onboarding_status'], 'active')
        self.assertEqual(result['status'], 'online')
        update = [call for call in conn.calls if call[0].startswith('UPDATE')][0]
        self.assertIn("STATUS = 'ONLINE'", update[0])

    def test_reset_returns_to_pending_credentials(self):
        conn = _Conn(_device('active'))
        result = onboarding_ops.run(conn, 'device-1', {'action': 'reset'})
        self.assertEqual(result['onboarding_status'], 'pending_credentials')

    def test_missing_device(self):
        conn = _Conn(None)
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            onboarding_ops.run(conn, 'device-1', {'action': 'reset'})


class OnboardingViewTests(SimpleTestCase):
    def test_view_returns_payload_and_mirrors_event(self):
        result = {
            'success': True,
            'device_id': 'device-1',
            'action': 'activate',
            'previous_status': 'verified',
            'onboarding_status': 'active',
            'status': 'online',
        }
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            inventory_views.onboarding_ops, 'run', return_value=result,
        ) as run, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = DeviceViewSet().onboard(
                _request({'action': 'activate'}), pk='device-1',
            )
        self.assertEqual(response.data, result)
        run.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.onboard')
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['onboarding_status'], 'active',
        )

    def test_view_translates_conflict(self):
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            inventory_views.onboarding_ops, 'run',
            side_effect=onboarding_ops.OnboardingConflict('不能执行该入网操作。'),
        ), mock.patch.object(inventory_views, 'mirror_failure') as failure:
            with self.assertRaises(NetopsConflict):
                DeviceViewSet().onboard(_request({'action': 'verify'}), pk='device-1')
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.device.onboard')

    def test_view_translates_not_found(self):
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            inventory_views.onboarding_ops, 'run',
            side_effect=LookupError('设备不存在。'),
        ), mock.patch.object(inventory_views, 'mirror_failure'):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().onboard(_request({'action': 'reset'}), pk='device-1')

    def test_view_translates_validation_error(self):
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            inventory_views.onboarding_ops, 'run',
            side_effect=ValueError('action 只接受 set_credentials、verify、activate 或 reset。'),
        ), mock.patch.object(inventory_views, 'mirror_failure'):
            with self.assertRaisesMessage(ValidationError, 'action 只接受'):
                DeviceViewSet().onboard(_request({'action': 'x'}), pk='device-1')
