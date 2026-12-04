"""服务器资产密码轮换状态的单元测试（不访问真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import rotation
from netops.inventory.asset_views import ServerAssetRotationStatusView

ASSET_ID = 'asset-1'
URL = f'/api/netops/assets/servers/{ASSET_ID}/rotation-status/'


class _Conn:
    """按顺序返回两次 fetchone 结果：资产行、设备行。"""

    def __init__(self, asset_row, device_row):
        self._rows = [asset_row, device_row]
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        row = self._rows.pop(0) if self._rows else None
        return SimpleNamespace(fetchone=lambda: row)


@contextmanager
def _connection(conn=None):
    yield conn or _Conn({'id': ASSET_ID}, None)


def _request():
    return SimpleNamespace(method='GET', query_params={})


class RouteTests(SimpleTestCase):
    def test_rotation_status_route_reverses(self):
        self.assertEqual(
            reverse('netops-server-asset-rotation-status', args=[ASSET_ID]),
            URL,
        )

    def test_rotation_status_requires_device_view(self):
        self.assertEqual(
            ServerAssetRotationStatusView.required_permissions,
            ('netops.device.view',),
        )


class RotationStatusOpsTests(SimpleTestCase):
    def test_missing_asset_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, '资产不存在。'):
            rotation.get_asset_rotation_status(_Conn(None, None), ASSET_ID)

    def test_asset_without_device_returns_none_status(self):
        payload = rotation.get_asset_rotation_status(
            _Conn({'id': ASSET_ID}, None), ASSET_ID,
        )
        self.assertEqual(payload, {
            'asset_id': ASSET_ID,
            'rotation_status': 'none',
            'lifecycle_status': '',
            'password_last_rotated': '',
            'takeover_error': '',
        })

    def test_projects_device_rotation_fields(self):
        device = {
            'rotation_status': 'failed',
            'lifecycle_status': '',
            'password_last_rotated': '2026-12-01T00:00:00Z',
            'takeover_error': '  takeover rejected  ',
        }
        payload = rotation.get_asset_rotation_status(
            _Conn({'id': ASSET_ID}, device), ASSET_ID,
        )
        self.assertEqual(payload, {
            'asset_id': ASSET_ID,
            'rotation_status': 'failed',
            'lifecycle_status': 'staging',
            'password_last_rotated': '2026-12-01T00:00:00Z',
            'takeover_error': 'takeover rejected',
        })

    def test_truncates_long_takeover_error(self):
        device = {
            'rotation_status': 'failed',
            'lifecycle_status': 'active',
            'password_last_rotated': '',
            'takeover_error': 'x' * 800,
        }
        payload = rotation.get_asset_rotation_status(
            _Conn({'id': ASSET_ID}, device), ASSET_ID,
        )
        self.assertEqual(len(payload['takeover_error']), 500)


class RotationStatusViewTests(SimpleTestCase):
    def test_view_returns_payload(self):
        payload = {'asset_id': ASSET_ID, 'rotation_status': 'none'}
        with mock.patch.object(
            rotation, 'get_asset_rotation_status', return_value=payload,
        ) as status_call, mock.patch(
            'netops.inventory.asset_views.engine_connection', _connection,
        ):
            response = ServerAssetRotationStatusView().get(_request(), ASSET_ID)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(status_call.call_args.args[1], ASSET_ID)

    def test_view_maps_missing_asset_to_404(self):
        with mock.patch.object(
            rotation, 'get_asset_rotation_status',
            side_effect=LookupError('资产不存在。'),
        ), mock.patch(
            'netops.inventory.asset_views.engine_connection', _connection,
        ):
            with self.assertRaisesMessage(NotFound, '资产不存在。'):
                ServerAssetRotationStatusView().get(_request(), ASSET_ID)

    def test_view_maps_unexpected_error_to_502(self):
        with mock.patch.object(
            rotation, 'get_asset_rotation_status',
            side_effect=RuntimeError('boom'),
        ), mock.patch(
            'netops.inventory.asset_views.engine_connection', _connection,
        ):
            with self.assertRaises(Exception) as ctx:
                ServerAssetRotationStatusView().get(_request(), ASSET_ID)
        self.assertEqual(ctx.exception.status_code, 502)
