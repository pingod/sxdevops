"""PAM 远程桌面档案批量查询的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import remote_desktop
from netops.pam.views import PamRemoteDesktopProfileBatchView

URL = '/api/netops/pam/remote-desktop-profiles/'


def _request(asset_ids=None, query_params=None):
    return SimpleNamespace(
        method='GET',
        data={},
        query_params=query_params if query_params is not None else (
            {'asset_ids': asset_ids} if asset_ids is not None else {}
        ),
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


@contextmanager
def _connection(_conn=None):
    yield object()


def _profile(asset_id, protocol, **overrides):
    payload = {
        'id': f'p-{asset_id}-{protocol}',
        'asset_id': asset_id,
        'protocol': protocol,
        'profile_name': protocol.upper(),
        'enabled': True,
        'port': 3389 if protocol == 'rdp' else 5900,
        'normal_credential_id': '',
        'admin_credential_id': '',
        'rdp_domain': '',
        'rdp_security_mode': 'nla',
        'rdp_cert_fingerprint': '',
        'clipboard_enabled': False,
        'created_at': '2026-12-04T10:00:00+00:00',
        'updated_at': '2026-12-04T10:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class _Service:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.calls = []

    def list_scoped_profiles(self, conn, user, asset_ids):
        self.calls.append((user, list(asset_ids)))
        return self.rows


class RouteTests(SimpleTestCase):
    def test_batch_profile_route_reverses(self):
        self.assertEqual(
            reverse('netops-pam-remote-desktop-profiles-batch'),
            URL,
        )

    def test_batch_profile_permissions(self):
        self.assertEqual(
            PamRemoteDesktopProfileBatchView.required_permissions,
            ('netops.pam.view',),
        )
        self.assertEqual(PamRemoteDesktopProfileBatchView.netops_module, 'pam')


class ListProfilesBatchTests(SimpleTestCase):
    def _call(self, asset_ids, rows=None, user=None):
        service = _Service(rows)
        with mock.patch.object(remote_desktop, '_service', return_value=service):
            with mock.patch.object(remote_desktop, 'engine_connection', _connection):
                payload = remote_desktop.list_profiles_batch(asset_ids, user or {'id': 'u1'})
        return payload, service

    def test_empty_asset_ids_skip_engine(self):
        payload, service = self._call([])
        self.assertEqual(payload, {'asset_ids': [], 'items': [], 'by_asset': {}, 'count': 0})
        self.assertEqual(service.calls, [])

    def test_ids_are_trimmed_deduplicated_and_ordered(self):
        payload, service = self._call([' a1 ', 'a1', '', 'a2'])
        self.assertEqual(payload['asset_ids'], ['a1', 'a2'])
        self.assertEqual(service.calls[0][1], ['a1', 'a2'])

    def test_profiles_are_grouped_by_requested_asset(self):
        rows = [
            _profile('a1', 'rdp'),
            _profile('a1', 'vnc', enabled=False),
            _profile('other', 'rdp'),
        ]
        payload, _service = self._call(['a1', 'a2'], rows)
        self.assertEqual(payload['count'], 2)
        self.assertEqual([item['protocol'] for item in payload['by_asset']['a1']], ['rdp', 'vnc'])
        self.assertEqual(payload['by_asset']['a2'], [])
        self.assertNotIn('other', payload['by_asset'])

    def test_user_is_forwarded_to_scope_filter(self):
        user = {'id': 'u9', 'role': 'Viewer'}
        _payload, service = self._call(['a1'], user=user)
        self.assertEqual(service.calls[0][0], user)

    def test_more_than_200_assets_is_rejected_before_engine(self):
        service = _Service()
        with mock.patch.object(remote_desktop, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '单次最多查询 200 个资产'):
                remote_desktop.list_profiles_batch(
                    [f'a{i}' for i in range(201)], {'id': 'u1'},
                )
        self.assertEqual(service.calls, [])

    def test_overlong_asset_id_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '资产标识不能超过 200 个字符'):
            remote_desktop.list_profiles_batch(['x' * 201], {'id': 'u1'})


class ViewTests(SimpleTestCase):
    def _call(self, query_params):
        view = PamRemoteDesktopProfileBatchView()
        with mock.patch.object(
            PamRemoteDesktopProfileBatchView,
            'netops_user',
            return_value={'id': 'u1'},
        ):
            response = view.get(_request(query_params=query_params))
        return response

    def test_view_parses_comma_separated_asset_ids(self):
        payload = {'asset_ids': ['a1', 'a2'], 'items': [], 'by_asset': {}, 'count': 0}
        with mock.patch.object(
            remote_desktop, 'list_profiles_batch', return_value=payload,
        ) as call:
            response = self._call({'asset_ids': ' a1, a2,a1, '})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        call.assert_called_once_with(['a1', 'a2', 'a1'], {'id': 'u1'})

    def test_view_without_asset_ids_passes_empty_list(self):
        with mock.patch.object(
            remote_desktop, 'list_profiles_batch',
            return_value={'asset_ids': [], 'items': [], 'by_asset': {}, 'count': 0},
        ) as call:
            self._call({})
        call.assert_called_once_with([], {'id': 'u1'})

    def test_view_maps_validation_error_to_400(self):
        with mock.patch.object(
            remote_desktop, 'list_profiles_batch',
            side_effect=ValueError('单次最多查询 200 个资产的远程桌面档案。'),
        ):
            with self.assertRaisesMessage(ValidationError, '单次最多查询 200 个资产'):
                self._call({'asset_ids': 'a1'})

    def test_view_maps_permission_error_to_403(self):
        with mock.patch.object(
            remote_desktop, 'list_profiles_batch',
            side_effect=PermissionError('没有查看远程桌面档案的权限。'),
        ):
            with self.assertRaisesMessage(PermissionDenied, '没有查看远程桌面档案的权限'):
                self._call({'asset_ids': 'a1'})
