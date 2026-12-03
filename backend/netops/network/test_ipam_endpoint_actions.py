"""发现终端登记与 MAC 校准接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_endpoint_action_ops
from netops.network.views import ReconciliationViewSet

AUTHORIZE = 'netops.engine.core.rbac.authorize_resource'
EXPECTED_MAC = 'aa:bb:cc:dd:ee:ff'
OBSERVED_MAC = '11:22:33:44:55:66'
VIEWS = 'netops.network.views'


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, prefix=None, address=None):
        self.prefix = prefix
        self.address = address
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'FROM IP_ADDRESSES' in text:
            return _Result([self.address] if self.address else [])
        if 'FROM PREFIXES' in text:
            return _Result([self.prefix] if self.prefix else [])
        return _Result()


@contextmanager
def _connection(conn):
    yield conn


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
    )


def _service(register_result=None, calibrate_result=None):
    return SimpleNamespace(
        register_current_endpoint_observation=mock.Mock(
            return_value=register_result or {
                'ok': True,
                'ipam_address_id': 'addr-1',
                'observation_id': 'obs-1',
                'created': True,
                'scope': {
                    'tenant_id': 'tenant-1', 'site_id': 'site-1',
                    'vrf_id': '', 'subnet_id': 'subnet-1',
                },
                'source_scope': {
                    'tenant_id': 'tenant-1', 'site_id': 'site-1',
                    'vrf_id': '', 'address_space_id': 'space-1',
                    'context_status': 'explicit_global',
                },
            },
        ),
        calibrate_current_endpoint_mac=mock.Mock(
            return_value=calibrate_result or {
                'ok': True,
                'ipam_address_id': 'addr-1',
                'observation_id': 'obs-1',
                'previous_mac': 'aa:bb:cc:dd:ee:ff',
                'mac': '11:22:33:44:55:66',
                'observed_at': '2026-12-03T08:00:00+00:00',
                'scope': {
                    'tenant_id': 'tenant-1', 'site_id': 'site-1',
                    'vrf_id': '', 'address_space_id': 'space-1',
                },
            },
        ),
    )


def _register_data(**overrides):
    payload = {
        'observation_id': 'obs-1',
        'subnet_id': 'subnet-1',
        'expected_observed_at': '2026-12-03T08:00:00+00:00',
        'confirmed_scope': True,
    }
    payload.update(overrides)
    return payload


def _calibrate_data(**overrides):
    payload = {
        'observation_id': 'obs-1',
        'ipam_address_id': 'addr-1',
        'expected_observed_at': '2026-12-03T08:00:00+00:00',
        'expected_mac_address': 'aa:bb:cc:dd:ee:ff',
        'confirmed': True,
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_register_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-reconciliation-register'),
            '/api/netops/reconciliation/register/',
        )

    def test_calibrate_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-reconciliation-calibrate'),
            '/api/netops/reconciliation/calibrate/',
        )

    def test_actions_require_ipam_manage(self):
        mapping = ReconciliationViewSet.rbac_permissions
        self.assertEqual(mapping['register'], 'netops.ipam.manage')
        self.assertEqual(mapping['calibrate'], 'netops.ipam.manage')


class ParamTests(SimpleTestCase):
    def test_required_trims_and_limits(self):
        self.assertEqual(
            ipam_endpoint_action_ops._required(
                {'observation_id': '  obs-1  '}, 'observation_id',
                'observation_id', 128,
            ),
            'obs-1',
        )
        with self.assertRaisesMessage(ValueError, 'observation_id'):
            ipam_endpoint_action_ops._required({}, 'observation_id', 'observation_id', 128)

    def test_bool_parsing(self):
        for value in (True, '1', 'true', 'YES', 'on'):
            self.assertTrue(ipam_endpoint_action_ops._as_bool(value))
        for value in (False, '0', 'no', '', None):
            self.assertFalse(ipam_endpoint_action_ops._as_bool(value))

    def test_error_message_mapping(self):
        self.assertEqual(
            ipam_endpoint_action_ops._message(
                'scope_confirmation_required',
                ipam_endpoint_action_ops.REGISTER_ERRORS,
                'fallback',
            ),
            '请确认目标前缀与终端实际范围一致。',
        )
        self.assertEqual(
            ipam_endpoint_action_ops._message(
                'unknown_code', ipam_endpoint_action_ops.REGISTER_ERRORS, 'fallback',
            ),
            'fallback',
        )


class RegisterOpsTests(SimpleTestCase):
    def _call(self, data=None, conn=None, allowed=True, service=None):
        conn = conn or _Conn(prefix={'id': 'subnet-1', 'tenant_id': 'tenant-1', 'site_id': 'site-1'})
        service = service or _service()
        with mock.patch.object(
            ipam_endpoint_action_ops, '_service', return_value=service,
        ), mock.patch(AUTHORIZE, return_value=allowed):
            payload = ipam_endpoint_action_ops.register(
                conn, {'role': 'Operator', 'id': 'u1'}, data or _register_data(),
                requested_by='tester',
            )
        return payload, service

    def test_register_success_projection(self):
        payload, service = self._call()
        kwargs = service.register_current_endpoint_observation.call_args.kwargs
        self.assertEqual(kwargs['observation_id'], 'obs-1')
        self.assertEqual(kwargs['subnet_id'], 'subnet-1')
        self.assertEqual(kwargs['expected_observed_at'], '2026-12-03T08:00:00+00:00')
        self.assertTrue(kwargs['confirmed_scope'])
        self.assertEqual(kwargs['requested_by'], 'tester')
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['ipam_address_id'], 'addr-1')
        self.assertNotIn('tenant_id', payload['scope'])
        self.assertNotIn('tenant_id', payload['source_scope'])

    def test_missing_subnet_is_404(self):
        with self.assertRaisesMessage(LookupError, '目标前缀不存在'):
            self._call(conn=_Conn(prefix=None))

    def test_visibility_denied_is_permission_error(self):
        with self.assertRaisesMessage(PermissionError, '写权限'):
            self._call(allowed=False)

    def test_confirmation_required(self):
        with self.assertRaisesMessage(ValueError, '请确认目标前缀'):
            self._call(data=_register_data(confirmed_scope=False))

    def test_engine_value_error_is_translated(self):
        service = _service()
        service.register_current_endpoint_observation.side_effect = ValueError(
            'ip_not_in_subnet'
        )
        with self.assertRaisesMessage(ValueError, '终端 IP 不在所选前缀内'):
            self._call(service=service)

    def test_engine_lookup_error_is_translated(self):
        service = _service()
        service.register_current_endpoint_observation.side_effect = LookupError(
            'observation_not_current'
        )
        with self.assertRaisesMessage(LookupError, '该终端观测已失效'):
            self._call(service=service)

    def test_unknown_engine_error_uses_fallback(self):
        service = _service()
        service.register_current_endpoint_observation.side_effect = ValueError(
            'some_new_code'
        )
        with self.assertRaisesMessage(ValueError, '终端登记失败'):
            self._call(service=service)


class CalibrateOpsTests(SimpleTestCase):
    def _call(self, data=None, conn=None, allowed=True, service=None):
        conn = conn or _Conn(address={'tenant_id': 'tenant-1', 'site_id': 'site-1'})
        service = service or _service()
        with mock.patch.object(
            ipam_endpoint_action_ops, '_service', return_value=service,
        ), mock.patch(AUTHORIZE, return_value=allowed):
            payload = ipam_endpoint_action_ops.calibrate(
                conn, {'role': 'Operator', 'id': 'u1'}, data or _calibrate_data(),
            )
        return payload, service

    def test_calibrate_success_projection(self):
        payload, service = self._call()
        kwargs = service.calibrate_current_endpoint_mac.call_args.kwargs
        self.assertEqual(kwargs['ipam_address_id'], 'addr-1')
        self.assertEqual(kwargs['expected_mac_address'], EXPECTED_MAC)
        self.assertTrue(kwargs['confirmed'])
        self.assertEqual(payload['previous_mac'], EXPECTED_MAC)
        self.assertEqual(payload['mac'], OBSERVED_MAC)
        self.assertNotIn('tenant_id', payload['scope'])

    def test_missing_address_is_404(self):
        with self.assertRaisesMessage(LookupError, 'IPAM 地址不存在'):
            self._call(conn=_Conn(address=None))

    def test_visibility_denied_is_permission_error(self):
        with self.assertRaisesMessage(PermissionError, '写权限'):
            self._call(allowed=False)

    def test_confirmation_required(self):
        with self.assertRaisesMessage(ValueError, '请确认将 IPAM MAC'):
            self._call(data=_calibrate_data(confirmed=False))

    def test_engine_value_error_is_translated(self):
        service = _service()
        service.calibrate_current_endpoint_mac.side_effect = ValueError(
            'ipam_mac_version_changed'
        )
        with self.assertRaisesMessage(ValueError, 'IPAM MAC 已被其他操作更新'):
            self._call(service=service)

    def test_engine_lookup_error_is_translated(self):
        service = _service()
        service.calibrate_current_endpoint_mac.side_effect = LookupError(
            'ipam_address_not_found'
        )
        with self.assertRaisesMessage(LookupError, 'IPAM 地址不存在'):
            self._call(service=service)


class ViewTests(SimpleTestCase):
    def test_register_view_success(self):
        payload = {'ok': True, 'ipam_address_id': 'addr-1'}
        with mock.patch.object(
            ipam_endpoint_action_ops, 'register', return_value=payload,
        ) as run, mock.patch(
            f'{VIEWS}.engine_connection', return_value=_connection(_Conn()),
        ), mock.patch.object(
            ReconciliationViewSet, 'netops_user', return_value={},
        ), mock.patch(f'{VIEWS}.mirror_event') as event:
            response = ReconciliationViewSet().register(_request(_register_data()))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        self.assertEqual(run.call_args.args[2]['subnet_id'], 'subnet-1')
        self.assertEqual(event.call_args.kwargs['action'], 'netops.ipam.discovery.register')

    def test_register_view_permission_error_is_403(self):
        with mock.patch.object(
            ipam_endpoint_action_ops, 'register',
            side_effect=PermissionError('当前账号没有该地址的写权限。'),
        ), mock.patch(
            f'{VIEWS}.engine_connection', return_value=_connection(_Conn()),
        ), mock.patch.object(
            ReconciliationViewSet, 'netops_user', return_value={},
        ):
            with self.assertRaisesMessage(PermissionDenied, '写权限'):
                ReconciliationViewSet().register(_request(_register_data()))

    def test_register_view_value_error_is_400(self):
        with mock.patch.object(
            ipam_endpoint_action_ops, 'register',
            side_effect=ValueError('请确认目标前缀与终端实际范围一致。'),
        ), mock.patch(
            f'{VIEWS}.engine_connection', return_value=_connection(_Conn()),
        ), mock.patch.object(
            ReconciliationViewSet, 'netops_user', return_value={},
        ):
            with self.assertRaisesMessage(ValidationError, '请确认目标前缀'):
                ReconciliationViewSet().register(_request(_register_data()))

    def test_calibrate_view_success(self):
        payload = {'ok': True, 'ipam_address_id': 'addr-1', 'mac': OBSERVED_MAC}
        with mock.patch.object(
            ipam_endpoint_action_ops, 'calibrate', return_value=payload,
        ) as run, mock.patch(
            f'{VIEWS}.engine_connection', return_value=_connection(_Conn()),
        ), mock.patch.object(
            ReconciliationViewSet, 'netops_user', return_value={},
        ), mock.patch(f'{VIEWS}.mirror_event') as event:
            response = ReconciliationViewSet().calibrate(_request(_calibrate_data()))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(run.call_args.args[2]['ipam_address_id'], 'addr-1')
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.ipam.discovery.mac_calibrate',
        )

    def test_calibrate_view_not_found_is_404(self):
        with mock.patch.object(
            ipam_endpoint_action_ops, 'calibrate',
            side_effect=LookupError('IPAM 地址不存在。'),
        ), mock.patch(
            f'{VIEWS}.engine_connection', return_value=_connection(_Conn()),
        ), mock.patch.object(
            ReconciliationViewSet, 'netops_user', return_value={},
        ):
            with self.assertRaisesMessage(NotFound, 'IPAM 地址不存在'):
                ReconciliationViewSet().calibrate(_request(_calibrate_data()))
