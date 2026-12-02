"""SNMP MIB 资源库：参数校验、字段裁剪、路由与视图测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import mib_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import (
    MibBuiltinResetView,
    MibDetailView,
    MibNodeCatalogView,
    MibNodeSearchView,
    MibRepositoryView,
)


def _mib(index=1):
    return {
        'id': f'mib-{index}',
        'name': f'MIB-{index}',
        'vendor': 'VendorA',
        'filename': f'MIB-{index}.mib',
        'file_size': 1024,
        'node_count': 12,
        'source_type': 'builtin',
        'source_id': '',
        'source_commit': '',
        'relative_path': '',
        'sha256': '',
        'parse_status': 'parsed',
        'parse_error': '',
        'parser_version': 'v1',
        'created_at': '2026-12-02T00:00:00Z',
        'updated_at': '2026-12-02T00:00:00Z',
        'content_text': 'SECRET MIB SOURCE',
    }


def _node(index=1, oid='1.3.6.1.2.1.1.1'):
    return {
        'id': f'node-{index}',
        'mib_id': 'mib-1',
        'mib_name': 'MIB-1',
        'vendor': 'VendorA',
        'source_type': 'builtin',
        'node_name': f'sysDescr{index}',
        'oid': oid,
        'syntax_type': 'DisplayString',
        'access_type': 'read-only',
        'status': 'current',
        'description': 'd' * 800,
        'recommended_mode': 'direct_value',
        'recommended_counter_bits': None,
        'internal_field': 'hidden',
    }


class _FakeService:
    def __init__(self, items=None, total=0, detail=None, nodes=None, stats=None,
                 node_total=None, vendors=None, delete_ok=True):
        self.items = items if items is not None else []
        self.total = total
        self.detail = detail
        self.nodes = nodes if nodes is not None else []
        self.stats = stats if stats is not None else {'module_count': 1}
        self.node_total = node_total
        self.vendors = vendors if vendors is not None else []
        self.delete_ok = delete_ok
        self.calls = []

    def list_mibs_page(self, conn, **kwargs):
        self.calls.append(('list', conn, kwargs))
        return self.items, self.total

    def get_mib_repository_stats(self, conn, **kwargs):
        self.calls.append(('stats', conn, kwargs))
        return self.stats

    def get_mib_detail(self, conn, mib_id):
        self.calls.append(('detail', conn, mib_id))
        return self.detail

    def search_mib_nodes(self, conn, **kwargs):
        self.calls.append(('nodes', conn, kwargs))
        return self.nodes

    def count_mib_nodes(self, conn, **kwargs):
        self.calls.append(('count', conn, kwargs))
        if self.node_total is not None:
            return self.node_total
        return len(self.nodes)

    def list_mib_node_vendors(self, conn, **kwargs):
        self.calls.append(('vendors', conn, kwargs))
        return self.vendors

    def delete_mib(self, conn, mib_id):
        self.calls.append(('delete', conn, mib_id))
        return self.delete_ok


class _FakeConn:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


class _FakePreset:
    def __init__(self, count=9, error=None):
        self.count = count
        self.error = error
        self.calls = 0

    def seed_builtin_mibs(self):
        self.calls += 1
        return self.count

    def reset_builtin_mibs(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.count


def _request(params=None):
    return SimpleNamespace(query_params=params or {}, user=SimpleNamespace())


class ValidationTests(SimpleTestCase):
    def test_page_defaults(self):
        self.assertEqual(mib_ops._page_params({}), (1, 40))

    def test_page_values(self):
        self.assertEqual(mib_ops._page_params({'page': 2, 'page_size': 10}), (2, 10))
        self.assertEqual(mib_ops._page_params({'page': '3', 'page_size': 100}), (3, 100))

    def test_page_errors(self):
        with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
            mib_ops._page_params({'page': 0})
        with self.assertRaisesMessage(ValueError, 'page 不能超过 100000'):
            mib_ops._page_params({'page': 100001})
        with self.assertRaisesMessage(ValueError, 'page_size 必须是 10 到 100'):
            mib_ops._page_params({'page_size': 9})
        with self.assertRaisesMessage(ValueError, 'page_size 必须是 10 到 100'):
            mib_ops._page_params({'page_size': 101})

    def test_status(self):
        self.assertEqual(mib_ops._status(''), '')
        self.assertEqual(mib_ops._status('PARSED'), 'parsed')
        self.assertEqual(mib_ops._status('unresolved_oid'), 'unresolved_oid')
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            mib_ops._status('unknown')

    def test_scope(self):
        self.assertEqual(mib_ops._scope(None), 'all')
        self.assertEqual(mib_ops._scope('NODE'), 'node')
        with self.assertRaisesMessage(ValueError, 'scope 仅支持'):
            mib_ops._scope('description')

    def test_node_limit(self):
        self.assertEqual(mib_ops._node_limit(None), 50)
        self.assertEqual(mib_ops._node_limit('200'), 200)
        for value in (0, 201, 'x'):
            with self.assertRaisesMessage(ValueError, 'limit 必须是 1 到 200'):
                mib_ops._node_limit(value)

    def test_category(self):
        self.assertEqual(mib_ops._category(None), 'public')
        self.assertEqual(mib_ops._category('PRIVATE'), 'private')
        with self.assertRaisesMessage(ValueError, 'category 仅支持 public 或 private'):
            mib_ops._category('vendor')

    def test_allowed_vendors_only_for_private(self):
        self.assertIsNone(mib_ops._allowed_vendors('public'))
        vendors = mib_ops._allowed_vendors('private')
        self.assertIn('Cisco', vendors)
        self.assertIn('Fortinet', vendors)
        self.assertNotIn('Standard', vendors)


class ListTests(SimpleTestCase):
    def _list(self, fake, preset=None, params=None):
        with mock.patch.object(mib_ops, '_service', return_value=fake), \
                mock.patch.object(mib_ops, '_ensure_seeded') as seed:
            if preset is not None:
                seed.side_effect = lambda conn: preset.seed_builtin_mibs()
            return mib_ops.list_mibs(params or {}, object()), seed

    def test_list_strips_source_text_and_passes_filters(self):
        fake = _FakeService([_mib()], total=7)
        payload, seed = self._list(
            fake, params={'search': ' cisco ', 'vendor': 'VendorA',
                          'status': 'PARSED', 'page': 2, 'page_size': 10},
        )
        self.assertEqual(payload['items'][0]['name'], 'MIB-1')
        self.assertNotIn('content_text', payload['items'][0])
        self.assertEqual(payload['total'], 7)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 10)
        self.assertEqual(payload['stats'], {'module_count': 1})
        seed.assert_called_once()
        self.assertEqual(fake.calls[0][2], {
            'search': 'cisco', 'vendor': 'VendorA', 'page': 2,
            'page_size': 10, 'status': 'parsed',
        })
        self.assertEqual(fake.calls[1][2], {
            'search': 'cisco', 'vendor': 'VendorA', 'status': 'parsed',
        })

    def test_list_empty_repository_triggers_seed(self):
        preset = _FakePreset()
        payload, _ = self._list(_FakeService(), preset=preset)
        self.assertEqual(preset.calls, 1)
        self.assertEqual(payload['items'], [])

    def test_list_invalid_params_do_not_call_service(self):
        fake = _FakeService()
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            self._list(fake, params={'status': 'bad'})
        self.assertEqual(fake.calls, [])


class DetailTests(SimpleTestCase):
    def _detail(self, fake, mib_id='mib-1'):
        with mock.patch.object(mib_ops, '_service', return_value=fake):
            return mib_ops.get_mib(mib_id, object())

    def test_missing_mib_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'MIB 模块不存在'):
            self._detail(_FakeService(detail=None))

    def test_requires_mib_id(self):
        with self.assertRaisesMessage(ValueError, 'mib_id 不能为空'):
            self._detail(_FakeService(), mib_id='')

    def test_detail_strips_source_text_and_trims_nodes(self):
        detail = _mib(1)
        detail['description'] = 'x' * 800
        detail['nodes'] = [_node(index) for index in range(1, 502)]
        detail['resolved_node_count'] = 501
        detail['unresolved_node_count'] = 0
        payload = self._detail(_FakeService(detail=detail))
        self.assertNotIn('content_text', payload)
        self.assertEqual(len(payload['nodes']), mib_ops.MAX_NODES)
        self.assertEqual(payload['node_total'], 501)
        self.assertTrue(payload['truncated'])
        self.assertEqual(len(payload['description']), mib_ops.MAX_DESCRIPTION)
        self.assertNotIn('internal_field', payload['nodes'][0])
        self.assertEqual(
            len(payload['nodes'][0]['description']), mib_ops.MAX_DESCRIPTION,
        )
        self.assertEqual(payload['resolved_node_count'], 501)

    def test_detail_without_nodes(self):
        detail = _mib(1)
        detail['nodes'] = None
        payload = self._detail(_FakeService(detail=detail))
        self.assertEqual(payload['nodes'], [])
        self.assertEqual(payload['node_total'], 0)
        self.assertFalse(payload['truncated'])


class SearchNodeTests(SimpleTestCase):
    def _search(self, fake, params):
        with mock.patch.object(mib_ops, '_service', return_value=fake), \
                mock.patch.object(mib_ops, '_ensure_seeded'):
            return mib_ops.search_nodes(params, object())

    def test_requires_query(self):
        with self.assertRaisesMessage(ValueError, 'query 不能为空'):
            self._search(_FakeService(), {})

    def test_search_passes_filters_and_strips_fields(self):
        fake = _FakeService(nodes=[_node(1)])
        payload = self._search(fake, {
            'query': ' sysDescr ', 'vendor': 'VendorA',
            'mib_id': 'mib-1', 'scope': 'node', 'limit': '25',
        })
        self.assertEqual(payload['query'], 'sysDescr')
        self.assertEqual(payload['scope'], 'node')
        self.assertEqual(payload['limit'], 25)
        self.assertEqual(payload['total'], 1)
        self.assertNotIn('internal_field', payload['items'][0])
        self.assertEqual(
            len(payload['items'][0]['description']), mib_ops.MAX_DESCRIPTION,
        )
        self.assertEqual(fake.calls[0][2], {
            'query': 'sysDescr', 'vendor': 'VendorA', 'mib_id': 'mib-1',
            'limit': 25, 'scope': 'node',
        })

    def test_search_rejects_long_query(self):
        with self.assertRaisesMessage(ValueError, 'query长度不能超过 128'):
            self._search(_FakeService(), {'query': 'x' * 129})


class ResetTests(SimpleTestCase):
    def test_reset_returns_count(self):
        preset = _FakePreset(count=11)
        with mock.patch.object(mib_ops, '_preset', return_value=preset):
            self.assertEqual(mib_ops.reset_builtin(), {'count': 11})
        self.assertEqual(preset.calls, 1)

    def test_reset_propagates_error(self):
        preset = _FakePreset(error=RuntimeError('boom'))
        with mock.patch.object(mib_ops, '_preset', return_value=preset):
            with self.assertRaisesMessage(RuntimeError, 'boom'):
                mib_ops.reset_builtin()


class NodeCatalogTests(SimpleTestCase):
    def _catalog(self, fake, params=None):
        with mock.patch.object(mib_ops, '_service', return_value=fake), \
                mock.patch.object(mib_ops, '_ensure_seeded') as seed:
            return mib_ops.list_nodes(params or {}, object()), seed

    def test_public_category_passes_no_vendor_scope(self):
        fake = _FakeService(nodes=[_node(1)], node_total=42, vendors=['Standard'])
        payload, seed = self._catalog(
            fake, {'q': ' cpu ', 'category': 'public', 'page': 2, 'page_size': 10},
        )
        self.assertEqual(payload['query'], 'cpu')
        self.assertEqual(payload['category'], 'public')
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 10)
        self.assertEqual(payload['total'], 42)
        self.assertEqual(payload['vendors'], ['Standard'])
        self.assertNotIn('internal_field', payload['items'][0])
        self.assertEqual(
            len(payload['items'][0]['description']), mib_ops.MAX_DESCRIPTION,
        )
        seed.assert_called_once()
        self.assertEqual(fake.calls[0][2], {
            'query': 'cpu', 'vendor': '', 'category': 'public',
            'allowed_vendors': None,
        })
        self.assertEqual(fake.calls[1][2], {
            'query': 'cpu', 'vendor': '', 'limit': 10, 'offset': 10,
            'category': 'public', 'allowed_vendors': None,
        })
        self.assertEqual(fake.calls[2][2], {
            'category': 'public', 'allowed_vendors': None,
        })

    def test_private_category_scopes_registered_vendors(self):
        fake = _FakeService(nodes=[_node(1)], node_total=1, vendors=['VendorA'])
        payload, _ = self._catalog(
            fake, {'category': 'private', 'vendor': 'VendorA'},
        )
        self.assertEqual(payload['category'], 'private')
        allowed = fake.calls[0][2]['allowed_vendors']
        self.assertIsInstance(allowed, list)
        self.assertIn('Cisco', allowed)
        self.assertIn('Fortinet', allowed)
        self.assertEqual(fake.calls[0][2]['vendor'], 'VendorA')
        self.assertEqual(payload['vendors'], ['VendorA'])

    def test_category_defaults_to_public(self):
        fake = _FakeService()
        payload, _ = self._catalog(fake)
        self.assertEqual(payload['category'], 'public')
        self.assertEqual(fake.calls[0][2]['category'], 'public')

    def test_invalid_params_do_not_call_service(self):
        fake = _FakeService()
        with self.assertRaisesMessage(ValueError, 'category 仅支持 public 或 private'):
            self._catalog(fake, {'category': 'vendor'})
        with self.assertRaisesMessage(ValueError, 'page_size 必须是 10 到 100'):
            self._catalog(fake, {'page_size': 5})
        with self.assertRaisesMessage(ValueError, 'q长度不能超过 128'):
            self._catalog(fake, {'q': 'x' * 129})
        self.assertEqual(fake.calls, [])


class DeleteTests(SimpleTestCase):
    def _delete(self, fake, mib_id='mib-1', conn=None):
        conn = conn or _FakeConn()
        with mock.patch.object(mib_ops, '_service', return_value=fake):
            return mib_ops.delete_module(mib_id, conn), conn

    def test_requires_mib_id(self):
        with self.assertRaisesMessage(ValueError, 'mib_id 不能为空'):
            self._delete(_FakeService(), mib_id='')

    def test_missing_module_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'MIB 模块不存在'):
            self._delete(_FakeService(detail=None))

    def test_delete_returns_name_and_released_nodes_and_commits(self):
        detail = _mib(1)
        detail['nodes'] = [_node(index) for index in range(1, 4)]
        payload, conn = self._delete(_FakeService(detail=detail))
        self.assertEqual(payload, {
            'id': 'mib-1', 'name': 'MIB-1', 'released_nodes': 3,
        })
        self.assertEqual(conn.commits, 1)

    def test_delete_falls_back_to_node_count(self):
        detail = _mib(1)
        detail['nodes'] = None
        detail['node_count'] = 12
        payload, _ = self._delete(_FakeService(detail=detail))
        self.assertEqual(payload['released_nodes'], 12)

    def test_engine_delete_failure_raises_lookup_without_commit(self):
        conn = _FakeConn()
        with self.assertRaisesMessage(LookupError, 'MIB 模块不存在'):
            self._delete(_FakeService(detail=_mib(1), delete_ok=False), conn=conn)
        self.assertEqual(conn.commits, 0)


class MibRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-mibs'), '/api/netops/monitoring/mibs/',
        )
        self.assertEqual(
            reverse('netops-monitoring-mib-detail', args=['mib-1']),
            '/api/netops/monitoring/mibs/mib-1/',
        )
        self.assertEqual(
            reverse('netops-monitoring-mib-nodes'),
            '/api/netops/monitoring/mibs/nodes/',
        )
        self.assertEqual(
            reverse('netops-monitoring-mib-node-search'),
            '/api/netops/monitoring/mibs/nodes/search/',
        )
        self.assertEqual(
            reverse('netops-monitoring-mib-reset-builtin'),
            '/api/netops/monitoring/mibs/reset-builtin/',
        )
        self.assertIs(
            resolve('/api/netops/monitoring/mibs/').func.cls, MibRepositoryView,
        )
        self.assertIs(
            resolve('/api/netops/monitoring/mibs/nodes/').func.cls,
            MibNodeCatalogView,
        )
        self.assertIs(
            resolve('/api/netops/monitoring/mibs/nodes/search/').func.cls,
            MibNodeSearchView,
        )
        self.assertIs(
            resolve('/api/netops/monitoring/mibs/mib-1/').func.cls,
            MibDetailView,
        )

    def test_permissions(self):
        for view in (
            MibRepositoryView, MibDetailView, MibNodeSearchView,
            MibNodeCatalogView,
        ):
            self.assertEqual(view.required_permissions, ('netops.monitoring.view',))
            self.assertEqual(view.netops_module, 'monitoring')
        self.assertEqual(
            MibBuiltinResetView.required_permissions,
            ('netops.monitoring.manage',),
        )

    def test_delete_requires_manage_permission(self):
        view = MibDetailView()
        view.request = SimpleNamespace(method='DELETE')
        with mock.patch('rbac.permissions.build_rbac_permission') as build:
            build.return_value = mock.Mock(return_value=object())
            view.get_permissions()
        self.assertEqual(build.call_args.args, ('netops.monitoring.manage',))

        view.request = SimpleNamespace(method='GET')
        with mock.patch('netops.core.views.build_rbac_permission') as build:
            build.return_value = mock.Mock(return_value=object())
            view.get_permissions()
        self.assertEqual(build.call_args.args, ('netops.monitoring.view',))


class MibViewTests(SimpleTestCase):
    def test_list_returns_payload(self):
        payload = {'items': [], 'total': 0, 'stats': {}}
        with mock.patch.object(
            monitoring_views.mib_ops, 'list_mibs', return_value=payload,
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection:
            connection.return_value.__enter__.return_value = object()
            response = MibRepositoryView().get(_request({'search': 'x'}))
        self.assertEqual(response.data, payload)

    def test_detail_translates_lookup(self):
        with mock.patch.object(
            monitoring_views.mib_ops, 'get_mib',
            side_effect=LookupError('MIB 模块不存在。'),
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection:
            connection.return_value.__enter__.return_value = object()
            with self.assertRaisesMessage(NotFound, 'MIB 模块不存在'):
                MibDetailView().get(_request(), mib_id='missing')

    def test_reset_mirrors_event(self):
        with mock.patch.object(
            monitoring_views.mib_ops, 'reset_builtin', return_value={'count': 9},
        ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = MibBuiltinResetView().post(_request())
        self.assertEqual(response.data, {'count': 9})
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.monitoring.mib_reset')
        self.assertEqual(mirror.call_args.kwargs['metadata'], {'count': 9})

    def test_reset_failure_mirrors_and_raises(self):
        with mock.patch.object(
            monitoring_views.mib_ops, 'reset_builtin',
            side_effect=ValueError('boom'),
        ), mock.patch.object(monitoring_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, 'boom'):
                MibBuiltinResetView().post(_request())
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.monitoring.mib_reset',
        )
        self.assertIn('重建内置 MIB 资源库失败', failure.call_args.kwargs['error'])

    def test_node_search_translates_validation(self):
        with mock.patch.object(
            monitoring_views.mib_ops, 'search_nodes',
            side_effect=ValueError('query 不能为空。'),
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection:
            connection.return_value.__enter__.return_value = object()
            with self.assertRaisesMessage(ValidationError, 'query 不能为空'):
                MibNodeSearchView().get(_request({}))

    def test_node_catalog_returns_payload(self):
        payload = {'items': [], 'total': 0, 'category': 'public', 'vendors': []}
        with mock.patch.object(
            monitoring_views.mib_ops, 'list_nodes', return_value=payload,
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection:
            connection.return_value.__enter__.return_value = object()
            response = MibNodeCatalogView().get(_request({'category': 'public'}))
        self.assertEqual(response.data, payload)

    def test_delete_mirrors_event(self):
        payload = {'id': 'mib-1', 'name': 'MIB-1', 'released_nodes': 3}
        with mock.patch.object(
            monitoring_views.mib_ops, 'delete_module', return_value=payload,
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection, \
                mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            connection.return_value.__enter__.return_value = object()
            response = MibDetailView().delete(_request(), mib_id='mib-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.monitoring.mib_delete',
        )
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'mib-1')
        self.assertEqual(mirror.call_args.kwargs['metadata'], {'released_nodes': 3})

    def test_delete_missing_module_mirrors_failure(self):
        with mock.patch.object(
            monitoring_views.mib_ops, 'delete_module',
            side_effect=LookupError('MIB 模块不存在。'),
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection, \
                mock.patch.object(monitoring_views, 'mirror_failure') as failure:
            connection.return_value.__enter__.return_value = object()
            with self.assertRaisesMessage(NotFound, 'MIB 模块不存在'):
                MibDetailView().delete(_request(), mib_id='missing')
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.monitoring.mib_delete',
        )
        self.assertIn('删除 MIB 模块失败', failure.call_args.kwargs['error'])