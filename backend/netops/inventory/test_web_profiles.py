"""服务器 Web 访问入口接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import web_profile_ops, web_profile_views
from netops.inventory.web_profile_views import (
    ServerWebProfileDetailView,
    ServerWebProfileListView,
)

SERVICE = 'netops.engine.services.pam_web_service'
SCOPE = 'netops.engine.services.rack_scope_service.enforce_loaded_resource'

USER = {'id': 'sx-tester', 'username': 'tester', 'role': 'Administrator'}


@contextmanager
def _connection(conn):
    yield conn


class _Result:
    def __init__(self, rows=None, row=None):
        self._rows = list(rows or [])
        self._row = row

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._row


class _FakeConn:
    def __init__(self, handler=None):
        self.handler = handler or (lambda sql, params: _Result())
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        self.calls.append((normalized, list(params or [])))
        return self.handler(normalized, list(params or []))

    def commit(self):
        self.commits += 1


def _request(method='GET', data=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _asset_row():
    return {'id': 'asset-1', 'site_id': 'site-1', 'site_tenant_id': ''}


def _profile_row(**overrides):
    values = {
        'id': 'web-1',
        'asset_id': 'asset-1',
        'profile_name': 'iDRAC',
        'scheme': 'https',
        'port': 443,
        'path': '/',
        'enabled': 1,
        'credential_mode': 'inherit_asset',
        'normal_username': 'root',
        'normal_password': 'enc:v2:secret',
        'admin_username': '',
        'admin_password': '',
        'credential_id': '',
        'admin_credential_id': '',
        'created_at': '2026-12-02T00:00:00+00:00',
        'updated_at': '2026-12-02T00:00:00+00:00',
    }
    values.update(overrides)
    return values


def _view_get(view_cls, request, **kwargs):
    view = view_cls()
    with mock.patch.object(
        web_profile_views.NetopsAPIView, 'netops_user', return_value=USER,
    ):
        return view.get(request, **kwargs)


class WebProfileRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-server-web-profile-list', kwargs={'asset_id': 'asset-1'}),
            '/api/netops/assets/servers/asset-1/web-profiles/',
        )
        self.assertEqual(
            reverse(
                'netops-server-web-profile-detail',
                kwargs={'asset_id': 'asset-1', 'profile_id': 'web-1'},
            ),
            '/api/netops/assets/servers/asset-1/web-profiles/web-1/',
        )

    def test_routes_resolve_to_views(self):
        self.assertIs(
            resolve('/api/netops/assets/servers/asset-1/web-profiles/').func.cls,
            ServerWebProfileListView,
        )
        self.assertIs(
            resolve('/api/netops/assets/servers/asset-1/web-profiles/web-1/').func.cls,
            ServerWebProfileDetailView,
        )

    def test_asset_detail_route_still_resolves(self):
        self.assertEqual(
            reverse('netops-server-asset-detail', kwargs={'asset_id': 'asset-1'}),
            '/api/netops/assets/servers/asset-1/',
        )

    def test_permissions(self):
        self.assertEqual(
            ServerWebProfileListView.required_permissions, ('netops.device.view',),
        )
        self.assertEqual(
            ServerWebProfileDetailView.required_permissions, ('netops.device.manage',),
        )
        self.assertEqual(ServerWebProfileListView.netops_module, 'inventory')

    def test_list_write_methods_require_manage(self):
        view = ServerWebProfileListView()
        view.request = _request(method='POST')
        codes = view.get_permissions()[-1].required_permissions
        self.assertEqual(codes, ('netops.device.manage',))
        view.request = _request(method='GET')
        codes = view.get_permissions()[-1].required_permissions
        self.assertEqual(codes, ('netops.device.view',))


class WebProfileNormalizeTests(SimpleTestCase):
    def test_defaults_follow_scheme(self):
        payload = web_profile_ops.normalize_profile({'scheme': 'http'})
        self.assertEqual(payload['port'], 80)
        self.assertEqual(payload['path'], '/')
        self.assertEqual(payload['profile_name'], 'Web management')
        self.assertEqual(payload['credential_mode'], 'inherit_asset')
        self.assertTrue(payload['enabled'])

    def test_invalid_scheme_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'http 或 https'):
            web_profile_ops.normalize_profile({'scheme': 'ftp'})

    def test_invalid_port_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '1 到 65535'):
            web_profile_ops.normalize_profile({'port': 70000})
        with self.assertRaisesMessage(ValueError, '1 到 65535'):
            web_profile_ops.normalize_profile({'port': 0})

    def test_invalid_path_is_rejected(self):
        for path in ('management', '//evil', '/bad\x01path'):
            with self.assertRaisesMessage(ValueError, '以 / 开头'):
                web_profile_ops.normalize_profile({'path': path})

    def test_invalid_credential_mode_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'inherit_asset 或 independent'):
            web_profile_ops.normalize_profile({'credential_mode': 'shared'})

    def test_name_and_username_lengths_are_bounded(self):
        with self.assertRaisesMessage(ValueError, '访问入口名称'):
            web_profile_ops.normalize_profile({'profile_name': 'x' * 101})
        with self.assertRaisesMessage(ValueError, '账号长度'):
            web_profile_ops.normalize_profile({'normal_username': 'x' * 256})

    def test_password_over_limit_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '密码长度'):
            web_profile_ops.normalize_profile({'normal_password': 'x' * 513})

    def test_blank_password_is_treated_as_unchanged(self):
        payload = web_profile_ops.normalize_profile({'normal_password': ''})
        self.assertIsNone(payload['normal_password'])


class WebProfileSanitizeTests(SimpleTestCase):
    def test_password_values_are_never_returned(self):
        item = web_profile_ops.sanitize_profile(_profile_row())
        self.assertNotIn('normal_password', item)
        self.assertNotIn('admin_password', item)
        self.assertTrue(item['normal_password_set'])
        self.assertFalse(item['admin_password_set'])
        self.assertNotIn('enc:v2:secret', str(item))
        self.assertIs(item['enabled'], True)
        self.assertEqual(item['port'], 443)

    def test_unknown_fields_are_dropped(self):
        item = web_profile_ops.sanitize_profile(
            _profile_row(tenant_id='tenant-secret', metadata='x'),
        )
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('metadata', item)


class WebProfileQueryTests(SimpleTestCase):
    def test_list_profiles_returns_items(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE) as enforce:
            payload = web_profile_ops.list_profiles(conn, USER, 'asset-1')
        enforce.assert_called_once()
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['profile_name'], 'iDRAC')
        self.assertEqual(payload['max_profiles'], web_profile_ops.MAX_PROFILES)

    def test_list_profiles_returns_none_when_asset_missing(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        self.assertIsNone(web_profile_ops.list_profiles(conn, USER, 'missing'))

    def test_list_profiles_rejects_blank_asset_id(self):
        conn = _FakeConn()
        self.assertIsNone(web_profile_ops.list_profiles(conn, USER, '  '))
        self.assertEqual(conn.calls, [])

    def test_create_profile_appends_and_commits(self):
        calls = []

        def handler(sql, params):
            calls.append((sql, params))
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            if sql.startswith('SELECT id, asset_id'):
                return _Result(rows=[_profile_row()])
            return _Result()

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(
            f'{SERVICE}.replace_asset_web_profiles',
            return_value=[_profile_row(), _profile_row(id='web-2', profile_name='IPMI')],
        ) as replace:
            created = web_profile_ops.create_profile(
                conn, USER, 'asset-1', {'profile_name': 'IPMI', 'scheme': 'http'},
            )
        self.assertEqual(created['id'], 'web-2')
        self.assertEqual(created['profile_name'], 'IPMI')
        self.assertEqual(conn.commits, 1)
        submitted = replace.call_args[0][2]
        self.assertEqual(len(submitted), 2)
        self.assertEqual(submitted[-1]['port'], 80)

    def test_create_profile_rejects_duplicates(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(f'{SERVICE}.replace_asset_web_profiles') as replace:
            with self.assertRaisesMessage(ValueError, '相同协议、端口与路径'):
                web_profile_ops.create_profile(
                    conn, USER, 'asset-1', {'scheme': 'https', 'port': 443, 'path': '/'},
                )
        replace.assert_not_called()
        self.assertEqual(conn.commits, 0)

    def test_create_profile_caps_profile_count(self):
        rows = [_profile_row(id=f'web-{index}') for index in range(web_profile_ops.MAX_PROFILES)]

        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=rows)

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(f'{SERVICE}.replace_asset_web_profiles'):
            with self.assertRaisesMessage(ValueError, '最多维护'):
                web_profile_ops.create_profile(conn, USER, 'asset-1', {'profile_name': 'x'})

    def test_create_profile_maps_missing_credential(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(
            f'{SERVICE}.replace_asset_web_profiles',
            side_effect=ValueError('Web credential does not exist: cred-9'),
        ):
            with self.assertRaisesMessage(ValueError, 'Web 访问凭据不存在：cred-9'):
                web_profile_ops.create_profile(
                    conn, USER, 'asset-1', {'credential_id': 'cred-9'},
                )

    def test_create_profile_hides_engine_validation_text(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(
            f'{SERVICE}.replace_asset_web_profiles',
            side_effect=ValueError('Duplicate Web profile: https://:443/'),
        ):
            with self.assertRaisesMessage(ValueError, 'Web 访问入口内容不合法'):
                web_profile_ops.create_profile(conn, USER, 'asset-1', {})

    def test_update_profile_requires_existing_id(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(f'{SERVICE}.replace_asset_web_profiles'):
            self.assertIsNone(
                web_profile_ops.update_profile(
                    conn, USER, 'asset-1', 'missing', {'profile_name': 'x'},
                ),
            )

    def test_update_profile_replaces_target(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        with mock.patch(SCOPE), mock.patch(
            f'{SERVICE}.replace_asset_web_profiles',
            return_value=[_profile_row(profile_name='BMC', path='/ui')],
        ) as replace:
            updated = web_profile_ops.update_profile(
                conn, USER, 'asset-1', 'web-1', {'profile_name': 'BMC', 'path': '/ui'},
            )
        self.assertEqual(updated['profile_name'], 'BMC')
        submitted = replace.call_args[0][2]
        self.assertEqual(submitted[0]['id'], 'web-1')
        self.assertEqual(conn.commits, 1)

    def test_delete_profile_removes_row(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            if sql.startswith('SELECT id FROM asset_web_access_profiles'):
                return _Result(row={'id': 'web-1'})
            return _Result()

        conn = _FakeConn(handler)
        with mock.patch(SCOPE):
            self.assertTrue(web_profile_ops.delete_profile(conn, USER, 'asset-1', 'web-1'))
        self.assertEqual(conn.commits, 1)
        self.assertTrue(
            any(sql.startswith('DELETE FROM asset_web_access_profiles') for sql, _ in conn.calls),
        )

    def test_delete_profile_returns_false_when_missing(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(row=None)

        conn = _FakeConn(handler)
        with mock.patch(SCOPE):
            self.assertFalse(web_profile_ops.delete_profile(conn, USER, 'asset-1', 'web-9'))
        self.assertEqual(conn.commits, 0)


class WebProfileViewTests(SimpleTestCase):
    def test_list_view_returns_404_when_asset_missing(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)):
            with self.assertRaises(NotFound):
                _view_get(ServerWebProfileListView, _request(), asset_id='missing')

    def test_list_view_returns_profiles(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch(SCOPE):
            response = _view_get(ServerWebProfileListView, _request(), asset_id='asset-1')
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['items'][0]['profile_name'], 'iDRAC')

    def test_create_view_mirrors_event(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[])

        conn = _FakeConn(handler)
        request = _request(method='POST', data={'profile_name': 'BMC', 'scheme': 'http'})
        view = ServerWebProfileListView()
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(web_profile_views.NetopsAPIView, 'netops_user', return_value=USER), \
                mock.patch(SCOPE), \
                mock.patch(
                    f'{SERVICE}.replace_asset_web_profiles',
                    return_value=[_profile_row(id='web-2', profile_name='BMC', scheme='http', port=80)],
                ), \
                mock.patch.object(web_profile_views, 'mirror_event') as mirror:
            response = view.post(request, asset_id='asset-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'web-2')
        mirror.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.web_profile.create')

    def test_create_view_rejects_invalid_payload(self):
        conn = _FakeConn(lambda sql, params: _Result(row=_asset_row()))
        request = _request(method='POST', data={'scheme': 'ftp'})
        view = ServerWebProfileListView()
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(web_profile_views.NetopsAPIView, 'netops_user', return_value=USER), \
                mock.patch(SCOPE), \
                mock.patch.object(web_profile_views, 'mirror_failure'):
            with self.assertRaises(ValidationError):
                view.post(request, asset_id='asset-1')

    def test_detail_view_returns_404_when_profile_missing(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            return _Result(rows=[_profile_row()])

        conn = _FakeConn(handler)
        view = ServerWebProfileDetailView()
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(web_profile_views.NetopsAPIView, 'netops_user', return_value=USER), \
                mock.patch(SCOPE):
            with self.assertRaises(NotFound):
                view.put(_request(method='PUT', data={}), asset_id='asset-1', profile_id='web-9')

    def test_delete_view_returns_ok(self):
        def handler(sql, params):
            if sql.startswith('SELECT pa.id'):
                return _Result(row=_asset_row())
            if sql.startswith('SELECT id FROM asset_web_access_profiles'):
                return _Result(row={'id': 'web-1'})
            return _Result()

        conn = _FakeConn(handler)
        view = ServerWebProfileDetailView()
        with mock.patch.object(web_profile_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(web_profile_views.NetopsAPIView, 'netops_user', return_value=USER), \
                mock.patch(SCOPE), \
                mock.patch.object(web_profile_views, 'mirror_event') as mirror:
            response = view.delete(_request(method='DELETE'), asset_id='asset-1', profile_id='web-1')
        self.assertEqual(response.data, {'ok': True})
        mirror.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.web_profile.delete')
