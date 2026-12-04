"""机架 U 位快速校验的单元测试（不访问真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import rack_ops_service
from netops.network import views as network_views
from netops.network.views import RackDeviceViewSet

RACK = {
    'id': 'rack-1',
    'name': 'A 列 01 柜',
    'rack_name': 'A 列 01 柜',
    'rack_code': 'A-01',
}
URL = '/api/netops/cmdb-rack-devices/validate-u/'


class _Conn:
    """只为排除资产的占用查询返回行。"""

    def __init__(self, exclude_row=None):
        self.exclude_row = exclude_row
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        row = self.exclude_row
        return SimpleNamespace(fetchone=lambda: row)


@contextmanager
def _connection(conn=None):
    yield conn or _Conn()


def _request(query=None):
    return SimpleNamespace(
        method='GET',
        query_params=query or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_result(**overrides):
    payload = {'valid': True, 'errors': [], 'warnings': [], 'normalized': {}}
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_validate_u_route_reverses(self):
        self.assertEqual(
            reverse('netops-cmdb-rack-device-validate-u'),
            URL,
        )

    def test_validate_u_requires_cmdb_view(self):
        self.assertEqual(
            RackDeviceViewSet.rbac_permissions['validate_u'],
            'netops.cmdb.view',
        )


class ValidateUServiceTests(SimpleTestCase):
    def _call(self, conn=None, **overrides):
        payload = {
            'rack_ref': 'A-01',
            'start_u': 10,
            'u_height': 2,
        }
        payload.update(overrides)
        with mock.patch.object(
            rack_ops_service.rack_service, 'resolve_rack_reference',
            return_value=RACK,
        ) as resolve_call, mock.patch.object(
            rack_ops_service.rack_placement_service, 'validate',
            return_value=_engine_result(),
        ) as validate_call:
            result = rack_ops_service.validate_u(conn or _Conn(), **payload)
        return result, resolve_call, validate_call

    def test_requires_rack_reference(self):
        with self.assertRaisesMessage(ValueError, '必须指定机架'):
            rack_ops_service.validate_u(_Conn(), rack_ref='', start_u=1, u_height=1)

    def test_rejects_out_of_range_u(self):
        with self.assertRaisesMessage(ValueError, 'start_u 必须在 1–200 之间'):
            rack_ops_service.validate_u(
                _Conn(), rack_ref='A-01', start_u=201, u_height=1,
            )
        with self.assertRaisesMessage(ValueError, 'u_height 必须在 1–100 之间'):
            rack_ops_service.validate_u(
                _Conn(), rack_ref='A-01', start_u=1, u_height=0,
            )

    def test_unknown_rack_returns_lookup_error(self):
        with mock.patch.object(
            rack_ops_service.rack_service, 'resolve_rack_reference',
            return_value=None,
        ):
            with self.assertRaisesMessage(LookupError, '机架不存在：A-99'):
                rack_ops_service.validate_u(
                    _Conn(), rack_ref='A-99', start_u=1, u_height=1,
                )

    def test_returns_projection_and_passes_engine_arguments(self):
        result, resolve_call, validate_call = self._call()
        resolve_call.assert_called_once()
        self.assertEqual(validate_call.call_args.kwargs, {
            'rack_id': 'rack-1',
            'device_type_id': '',
            'start_u': 10,
            'position': 'front',
            'mount_kind': 'u_mount',
            'height_u': 2,
            'exclude_device_id': '',
            'check_asset': False,
        })
        self.assertEqual(result, {
            'valid': True,
            'rack_id': 'rack-1',
            'rack_name': 'A 列 01 柜',
            'rack_code': 'A-01',
            'start_u': 10,
            'u_height': 2,
            'position': 'front',
            'mount_kind': 'u_mount',
            'reason': '',
            'errors': [],
            'warnings': [],
        })

    def test_maps_excluded_asset_to_rack_device(self):
        conn = _Conn(exclude_row={'id': 'rd-9'})
        _, _, validate_call = self._call(conn=conn, exclude_asset_id=' asset-9 ')
        self.assertEqual(validate_call.call_args.kwargs['exclude_device_id'], 'rd-9')
        self.assertEqual(conn.calls[0][1], ('asset-9',))

    def test_missing_excluded_asset_keeps_empty_exclusion(self):
        conn = _Conn(exclude_row=None)
        _, _, validate_call = self._call(conn=conn, exclude_asset_id='asset-missing')
        self.assertEqual(validate_call.call_args.kwargs['exclude_device_id'], '')

    def test_conflicts_are_returned_as_reason_and_warnings(self):
        with mock.patch.object(
            rack_ops_service.rack_service, 'resolve_rack_reference',
            return_value=RACK,
        ), mock.patch.object(
            rack_ops_service.rack_placement_service, 'validate',
            return_value=_engine_result(
                valid=False,
                errors=['U10-11 已被占用', '与后方设备冲突'],
                warnings=['机架功率接近上限'],
            ),
        ):
            result = rack_ops_service.validate_u(
                _Conn(), rack_ref='A-01', start_u=10, u_height=2,
            )
        self.assertFalse(result['valid'])
        self.assertEqual(result['reason'], 'U10-11 已被占用; 与后方设备冲突')
        self.assertEqual(result['errors'], ['U10-11 已被占用', '与后方设备冲突'])
        self.assertEqual(result['warnings'], ['机架功率接近上限'])

    def test_non_list_errors_fall_back(self):
        with mock.patch.object(
            rack_ops_service.rack_service, 'resolve_rack_reference',
            return_value=RACK,
        ), mock.patch.object(
            rack_ops_service.rack_placement_service, 'validate',
            return_value=_engine_result(errors='bad', warnings=None),
        ):
            result = rack_ops_service.validate_u(
                _Conn(), rack_ref='A-01', start_u=1, u_height=1,
            )
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['warnings'], [])


class ValidateUViewTests(SimpleTestCase):
    def test_view_forwards_query_and_returns_payload(self):
        payload = {'valid': True, 'rack_id': 'rack-1'}
        request = _request({
            'rack': 'A-01',
            'start_u': '12',
            'u_height': '2',
            'position': 'rear',
            'mount_kind': 'u_mount',
            'exclude_asset_id': 'asset-1',
        })
        with mock.patch.object(network_views, '_run', return_value=payload) as run_call, \
                mock.patch.object(network_views, 'engine_connection', _connection):
            response = RackDeviceViewSet().validate_u(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        kwargs = run_call.call_args.kwargs
        self.assertEqual(kwargs['rack_ref'], 'A-01')
        self.assertEqual(kwargs['start_u'], '12')
        self.assertEqual(kwargs['u_height'], '2')
        self.assertEqual(kwargs['position'], 'rear')
        self.assertEqual(kwargs['exclude_asset_id'], 'asset-1')

    def test_view_accepts_rack_id_alias_and_defaults(self):
        with mock.patch.object(network_views, '_run', return_value={}) as run_call, \
                mock.patch.object(network_views, 'engine_connection', _connection):
            RackDeviceViewSet().validate_u(_request({'rack_id': 'rack-1', 'start_u': '1', 'u_height': '1'}))
        kwargs = run_call.call_args.kwargs
        self.assertEqual(kwargs['rack_ref'], 'rack-1')
        self.assertEqual(kwargs['position'], 'front')
        self.assertEqual(kwargs['mount_kind'], 'u_mount')

    def test_view_maps_value_error_to_400(self):
        with mock.patch.object(
            rack_ops_service, 'validate_u',
            side_effect=ValueError('start_u 必须是 1–200 的整数'),
        ), mock.patch.object(network_views, 'engine_connection', _connection):
            with self.assertRaisesMessage(ValidationError, 'start_u 必须是'):
                RackDeviceViewSet().validate_u(
                    _request({'rack': 'A-01', 'start_u': 'x', 'u_height': '1'}),
                )

    def test_view_maps_missing_rack_to_404(self):
        with mock.patch.object(
            rack_ops_service, 'validate_u',
            side_effect=LookupError('机架不存在：A-99'),
        ), mock.patch.object(network_views, 'engine_connection', _connection):
            with self.assertRaisesMessage(NotFound, '机架不存在：A-99'):
                RackDeviceViewSet().validate_u(
                    _request({'rack': 'A-99', 'start_u': '1', 'u_height': '1'}),
                )
