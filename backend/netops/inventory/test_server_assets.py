"""服务器资产只读接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import asset_ops, asset_views
from netops.inventory.asset_ops import (
    ASSET_COLUMNS,
    SECRET_COLUMNS,
    normalize_filters,
)
from netops.inventory.urls import router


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
    def __init__(self, handler):
        self.handler = handler
        self.calls = []

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        self.calls.append((normalized, list(params or [])))
        return self.handler(normalized, list(params or []))


def _request(params=None, asset_id=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _asset_row(**overrides):
    values = {column: '' for column in ASSET_COLUMNS}
    values.update({
        'id': 'asset-1',
        'asset_type': 'server',
        'hostname': 'srv-1',
        'management_ip': '192.0.2.10',
        'vendor': 'dell',
        'model': 'R750',
        'status': 'active',
        'lifecycle_status': 'production',
        'is_managed': 1,
        'site_id': 'site-1',
        'site_code': 'S1',
        'site_name': '站点一',
        'device_id': '',
    })
    values.update(overrides)
    return values


class ServerAssetRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-server-asset-list'), '/api/netops/assets/servers/',
        )
        self.assertEqual(
            reverse('netops-server-asset-options'),
            '/api/netops/assets/servers/options/',
        )
        self.assertEqual(
            reverse('netops-server-asset-detail', kwargs={'asset_id': 'asset-1'}),
            '/api/netops/assets/servers/asset-1/',
        )

    def test_router_prefixes_are_unchanged(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes, {'credentials', 'devices', 'stack-members', 'tags'},
        )


class ServerAssetFilterTests(SimpleTestCase):
    def test_default_asset_type_is_server(self):
        filters = normalize_filters({})
        self.assertEqual(filters['asset_type'], 'server')
        self.assertEqual(filters['sort_key'], 'hostname')
        self.assertEqual(filters['sort_direction'], 'asc')
        self.assertEqual(filters['page_size'], 20)

    def test_asset_type_all_clears_filter(self):
        self.assertEqual(normalize_filters({'asset_type': 'all'})['asset_type'], '')

    def test_keyword_is_trimmed_and_truncated(self):
        filters = normalize_filters({'keyword': '  ' + 'x' * 300 + '  '})
        self.assertEqual(len(filters['keyword']), asset_ops.MAX_KEYWORD_LENGTH)

    def test_unknown_sort_key_falls_back(self):
        filters = normalize_filters({'sort_key': 'password', 'sort_direction': 'DESC'})
        self.assertEqual(filters['sort_key'], 'hostname')
        self.assertEqual(filters['sort_direction'], 'desc')

    def test_page_size_is_capped(self):
        self.assertEqual(normalize_filters({'page_size': '9999'})['page_size'], 200)

    def test_is_managed_flag_is_parsed(self):
        self.assertTrue(normalize_filters({'is_managed': 'true'})['is_managed'])
        self.assertFalse(normalize_filters({'is_managed': '0'})['is_managed'])
        self.assertIsNone(normalize_filters({'is_managed': 'maybe'})['is_managed'])

    def test_select_never_references_secret_columns(self):
        sql = asset_ops._SELECT_SQL
        for column in SECRET_COLUMNS:
            self.assertNotIn(f'pa.{column}', sql)
        self.assertNotIn('pa.*', sql)


class ServerAssetQueryTests(SimpleTestCase):
    def test_list_assets_returns_pagination(self):
        calls = []

        def handler(sql, params):
            calls.append((sql, params))
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 1})
            return _Result(rows=[_asset_row()])

        conn = _FakeConn(handler)
        filters = normalize_filters({'keyword': 'srv'})
        payload = asset_ops.list_assets(conn, filters, offset=20, limit=10)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['hostname'], 'srv-1')
        self.assertEqual(payload['limit'], 10)
        self.assertEqual(payload['offset'], 20)
        count_sql, count_params = calls[0]
        self.assertIn("COALESCE(NULLIF(pa.asset_type, ''), 'other') = ?", count_sql)
        self.assertEqual(count_params[0], 'server')
        self.assertIn('ILIKE ?', count_sql)
        self.assertEqual(count_params[-1], '%srv%')
        self.assertIn('LIMIT ? OFFSET ?', calls[1][0])
        self.assertEqual(calls[1][1][-2:], [10, 20])

    def test_list_assets_hides_secret_values(self):
        row = _asset_row()
        row['snmp_community'] = 'should-not-leak'

        def handler(sql, params):
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 1})
            return _Result(rows=[row])

        payload = asset_ops.list_assets(_FakeConn(handler), normalize_filters({}), 0, 20)
        item = payload['items'][0]
        for column in SECRET_COLUMNS:
            self.assertNotIn(column, item)
        self.assertNotIn('should-not-leak', str(item))

    def test_list_assets_sorts_descending(self):
        calls = []

        def handler(sql, params):
            calls.append(sql)
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 0})
            return _Result(rows=[])

        filters = normalize_filters({'sort_key': 'updated_at', 'sort_direction': 'desc'})
        asset_ops.list_assets(_FakeConn(handler), filters, 0, 20)
        self.assertIn('ORDER BY COALESCE(pa.updated_at, \'\') DESC, pa.id', calls[-1])

    def test_get_asset_returns_none_when_missing(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        self.assertIsNone(asset_ops.get_asset(conn, 'missing'))

    def test_get_asset_rejects_blank_id(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        self.assertIsNone(asset_ops.get_asset(conn, '   '))
        self.assertEqual(conn.calls, [])


class ServerAssetViewTests(SimpleTestCase):
    def test_list_view_returns_metadata(self):
        conn = _FakeConn(
            lambda sql, params: (
                _Result(row={'cnt': 1})
                if sql.startswith('SELECT COUNT')
                else _Result(rows=[_asset_row()])
            ),
        )
        with mock.patch.object(asset_views, 'engine_connection', return_value=_connection(conn)):
            response = asset_views.ServerAssetListView().get(
                _request({'page_size': '10', 'offset': '10'}),
            )
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['page'], 2)
        self.assertEqual(response.data['page_size'], 10)
        self.assertEqual(response.data['total_pages'], 1)
        self.assertEqual(response.data['filters']['asset_type'], 'server')

    def test_list_view_rejects_bad_offset(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            asset_views.ServerAssetListView().get(_request({'offset': 'abc'}))

    def test_detail_view_returns_404_when_missing(self):
        from rest_framework.exceptions import NotFound

        conn = _FakeConn(lambda sql, params: _Result(row=None))
        with mock.patch.object(asset_views, 'engine_connection', return_value=_connection(conn)):
            with self.assertRaises(NotFound):
                asset_views.ServerAssetDetailView().get(_request(), asset_id='missing')

    def test_detail_view_returns_asset(self):
        conn = _FakeConn(lambda sql, params: _Result(row=_asset_row()))
        with mock.patch.object(asset_views, 'engine_connection', return_value=_connection(conn)):
            response = asset_views.ServerAssetDetailView().get(_request(), asset_id='asset-1')
        self.assertEqual(response.data['id'], 'asset-1')
        self.assertEqual(response.data['site_name'], '站点一')

    def test_options_view_returns_filter_lists(self):
        def handler(sql, params):
            if sql.startswith('SELECT DISTINCT'):
                if 'asset_type' in sql:
                    return _Result(rows=[{'value': 'server'}, {'value': 'network_device'}])
                if 'vendor' in sql:
                    return _Result(rows=[{'value': 'dell'}])
                return _Result(rows=[{'value': 'active'}])
            return _Result(rows=[
                {'id': 'site-1', 'site_code': 'S1', 'site_name': '站点一'},
            ])

        conn = _FakeConn(handler)
        with mock.patch.object(asset_views, 'engine_connection', return_value=_connection(conn)):
            response = asset_views.ServerAssetOptionsView().get(_request())
        self.assertEqual(response.data['asset_types'], ['server', 'network_device'])
        self.assertEqual(response.data['vendors'], ['dell'])
        self.assertEqual(response.data['sites'][0]['site_name'], '站点一')
        self.assertEqual(response.data['default_asset_type'], 'server')
