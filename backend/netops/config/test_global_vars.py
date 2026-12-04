"""配置模板全局变量库的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import global_vars, views
from netops.config.views import GlobalVarViewSet
from netops.core.views import NetopsConflict

VAR_ROW = {
    'id': 'var-1',
    'key': 'SITE_CODE',
    'value': 'demo',
    'created_at': '2026-12-04T00:00:00+00:00',
    'updated_at': '2026-12-04T00:00:00+00:00',
    'internal_secret': 'hidden',
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 形态返回预设结果并记录调用。"""

    def __init__(self, rows=None, by_id=None, duplicate=None, deleted_key=''):
        self.rows = list(rows or [])
        self.by_id = by_id
        self.duplicate = duplicate
        self.deleted_key = deleted_key
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith(('INSERT INTO GLOBAL_VARS', 'UPDATE GLOBAL_VARS', 'DELETE FROM GLOBAL_VARS')):
            return _Result()
        if 'FROM GLOBAL_VARS' not in text:
            raise AssertionError(f'未预期的 SQL: {text}')
        if text.startswith('SELECT') and 'LOWER(KEY) = LOWER(?)' in text:
            if 'ID <>' in text:
                return _Result([{'id': 'var-2'}] if self.duplicate else [])
            return _Result([{'id': 'var-1'}] if self.duplicate else [])
        if text.startswith('SELECT ID, CREATED_AT FROM GLOBAL_VARS WHERE ID'):
            return _Result([self.by_id] if self.by_id else [])
        if text.startswith('SELECT ID, KEY FROM GLOBAL_VARS WHERE ID'):
            if self.by_id is None:
                return _Result()
            return _Result([{'id': self.by_id['id'], 'key': self.deleted_key}])
        if text.startswith('SELECT') and 'WHERE ID = ?' in text:
            return _Result([self.by_id] if self.by_id else [])
        if text.startswith('SELECT'):
            return _Result(self.rows)
        raise AssertionError(f'未预期的 SQL: {text}')

    def commit(self):
        self.commits += 1


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request(data=None, method='GET', query=None):
    return SimpleNamespace(
        method=method,
        query_params=query or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = GlobalVarViewSet()
    view.request = request
    return view


class RouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-global-var-list'), '/api/netops/global-vars/'
        )
        self.assertEqual(
            reverse('netops-global-var-detail', kwargs={'pk': 'var-1'}),
            '/api/netops/global-vars/var-1/',
        )

    def test_permissions_split_view_and_manage(self):
        self.assertEqual(
            GlobalVarViewSet.rbac_permissions['list'], 'netops.config.view',
        )
        self.assertEqual(
            GlobalVarViewSet.rbac_permissions['retrieve'], 'netops.config.view',
        )
        for action in ('create', 'update', 'partial_update', 'destroy'):
            self.assertEqual(
                GlobalVarViewSet.rbac_permissions[action],
                'netops.config.manage',
            )


class ListVarsTests(SimpleTestCase):
    def test_projects_whitelisted_fields(self):
        conn = _Conn(rows=[VAR_ROW])
        payload = global_vars.list_vars(conn)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(
            payload['items'][0],
            {
                'id': 'var-1',
                'key': 'SITE_CODE',
                'value': 'demo',
                'created_at': '2026-12-04T00:00:00+00:00',
                'updated_at': '2026-12-04T00:00:00+00:00',
            },
        )

    def test_keyword_filters_by_lower_key(self):
        conn = _Conn(rows=[])
        global_vars.list_vars(conn, '  site  ')
        text, params = conn.calls[0]
        self.assertIn('LOWER(KEY) LIKE ?', text)
        self.assertEqual(params, ('%site%',))

    def test_keyword_is_truncated(self):
        conn = _Conn(rows=[])
        global_vars.list_vars(conn, 'x' * (global_vars.MAX_KEYWORD + 20))
        _text, params = conn.calls[0]
        self.assertEqual(len(params[0]), global_vars.MAX_KEYWORD + 2)

    def test_none_value_projects_empty_string(self):
        row = dict(VAR_ROW, value=None)
        payload = global_vars.list_vars(_Conn(rows=[row]))
        self.assertEqual(payload['items'][0]['value'], '')


class GetVarTests(SimpleTestCase):
    def test_missing_raises_lookup(self):
        with self.assertRaises(LookupError):
            global_vars.get_var(_Conn(), 'missing')

    def test_returns_projection(self):
        payload = global_vars.get_var(_Conn(by_id=VAR_ROW), 'var-1')
        self.assertEqual(payload['key'], 'SITE_CODE')
        self.assertNotIn('internal_secret', payload)


class CreateVarTests(SimpleTestCase):
    def test_rejects_empty_key(self):
        with self.assertRaises(ValueError):
            global_vars.create_var(_Conn(), {'key': '  ', 'value': 'x'})

    def test_rejects_invalid_key(self):
        for key in ('1ABC', 'SITE-CODE', 'A B', '变量'):
            with self.assertRaises(ValueError):
                global_vars.create_var(_Conn(), {'key': key, 'value': 'x'})

    def test_rejects_too_long_key(self):
        with self.assertRaises(ValueError):
            global_vars.create_var(
                _Conn(), {'key': 'A' + 'b' * global_vars.MAX_KEY, 'value': 'x'},
            )

    def test_rejects_too_long_value(self):
        with self.assertRaises(ValueError):
            global_vars.create_var(
                _Conn(),
                {'key': 'SITE_CODE', 'value': 'x' * (global_vars.MAX_VALUE + 1)},
            )

    def test_duplicate_key_raises_exists(self):
        with self.assertRaises(FileExistsError):
            global_vars.create_var(
                _Conn(duplicate=True), {'key': 'SITE_CODE', 'value': 'x'},
            )

    def test_inserts_and_commits(self):
        conn = _Conn()
        payload = global_vars.create_var(
            conn, {'key': 'SITE_CODE', 'value': 'demo'},
        )
        self.assertEqual(payload['key'], 'SITE_CODE')
        self.assertEqual(payload['value'], 'demo')
        self.assertTrue(payload['id'])
        self.assertEqual(conn.commits, 1)
        insert = [call for call in conn.calls if call[0].startswith('INSERT')][0]
        self.assertEqual(insert[1][1:3], ('SITE_CODE', 'demo'))


class UpdateVarTests(SimpleTestCase):
    def test_missing_raises_lookup(self):
        with self.assertRaises(LookupError):
            global_vars.update_var(
                _Conn(), 'missing', {'key': 'SITE_CODE', 'value': 'x'},
            )

    def test_duplicate_other_id_raises_exists(self):
        with self.assertRaises(FileExistsError):
            global_vars.update_var(
                _Conn(by_id=VAR_ROW, duplicate=True), 'var-1',
                {'key': 'SITE_CODE', 'value': 'x'},
            )

    def test_updates_and_commits(self):
        conn = _Conn(by_id=VAR_ROW)
        payload = global_vars.update_var(
            conn, 'var-1', {'key': 'SITE_NAME', 'value': '总部'},
        )
        self.assertEqual(payload['key'], 'SITE_NAME')
        self.assertEqual(payload['value'], '总部')
        self.assertEqual(payload['created_at'], VAR_ROW['created_at'])
        self.assertEqual(conn.commits, 1)


class DeleteVarTests(SimpleTestCase):
    def test_missing_raises_lookup(self):
        with self.assertRaises(LookupError):
            global_vars.delete_var(_Conn(), 'missing')

    def test_deletes_and_returns_key(self):
        conn = _Conn(by_id=VAR_ROW, deleted_key='SITE_CODE')
        payload = global_vars.delete_var(conn, 'var-1')
        self.assertEqual(payload, {'success': True, 'id': 'var-1', 'key': 'SITE_CODE'})
        self.assertEqual(conn.commits, 1)


class ViewTests(SimpleTestCase):
    def test_list_returns_items(self):
        request = _request(query={'keyword': 'site'})
        conn = _Conn(rows=[VAR_ROW])
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(conn),
        ):
            response = _view(request).list(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)

    def test_retrieve_maps_lookup_to_404(self):
        request = _request()
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(_Conn()),
        ):
            with self.assertRaises(NotFound):
                _view(request).retrieve(request, pk='missing')

    def test_create_requires_manage_permission(self):
        request = _request({'key': 'SITE_CODE', 'value': 'x'}, method='POST')
        with mock.patch(
            'rbac.services.user_has_permissions', return_value=False,
        ):
            with self.assertRaises(PermissionDenied):
                _view(request).create(request)

    def test_create_maps_duplicate_to_conflict(self):
        request = _request({'key': 'SITE_CODE', 'value': 'x'}, method='POST')
        with mock.patch.object(
            views, 'engine_connection',
            return_value=_Context(_Conn(duplicate=True)),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_failure') as failure:
            with self.assertRaises(NetopsConflict):
                _view(request).create(request)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.global_var.create',
        )

    def test_create_maps_validation_to_400_and_mirrors_failure(self):
        request = _request({'key': '1BAD', 'value': 'x'}, method='POST')
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_failure') as failure:
            with self.assertRaises(ValidationError):
                _view(request).create(request)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.global_var.create',
        )

    def test_create_mirrors_event(self):
        request = _request({'key': 'SITE_CODE', 'value': 'x'}, method='POST')
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_event') as event:
            response = _view(request).create(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.global_var.create',
        )

    def test_update_maps_lookup_to_404(self):
        request = _request({'key': 'SITE_CODE', 'value': 'x'}, method='PUT')
        with mock.patch.object(
            views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_failure') as failure:
            with self.assertRaises(NotFound):
                _view(request).update(request, pk='missing')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.global_var.update',
        )

    def test_partial_update_delegates_to_update(self):
        request = _request({'value': 'x'}, method='PATCH')
        with mock.patch.object(
            views, 'engine_connection',
            return_value=_Context(_Conn(by_id=VAR_ROW)),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_event'):
            with self.assertRaises(ValidationError):
                _view(request).partial_update(request, pk='var-1')

    def test_delete_returns_204_and_mirrors(self):
        request = _request(method='DELETE')
        with mock.patch.object(
            views, 'engine_connection',
            return_value=_Context(_Conn(by_id=VAR_ROW, deleted_key='SITE_CODE')),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(views, 'mirror_event') as event:
            response = _view(request).destroy(request, pk='var-1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.global_var.delete',
        )

    def test_delete_requires_manage_permission(self):
        request = _request(method='DELETE')
        with mock.patch(
            'rbac.services.user_has_permissions', return_value=False,
        ):
            with self.assertRaises(PermissionDenied):
                _view(request).destroy(request, pk='var-1')
