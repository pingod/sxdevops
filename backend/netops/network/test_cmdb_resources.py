"""CMDB 统一资源检索、租户目录与字段权威质量的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import cmdb_resource_ops
from netops.network import views as network_views
from netops.network.views import CmdbResourceViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)


class FakeConn:
    """只响应标签查询的假连接。"""

    def __init__(self, tag_rows=None):
        self.tag_rows = tag_rows or []
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return FakeCursor(self.tag_rows)


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _engine_item(**overrides):
    item = {
        'device_id': 'device-1',
        'asset_id': 'asset-1',
        'hostname': 'demo-switch-01',
        'asset_tag': 'TAG-1',
        'serial_number': 'SN-1',
        'asset_type': 'network_device',
        'device_category': 'switch',
        'device_role': 'access',
        'vendor': 'VendorA',
        'model': 'model-1',
        'platform': 'nxos',
        'management_ip': '192.0.2.10',
        'business_ip': '198.51.100.10',
        'online_status': 'online',
        'lifecycle_status': 'production',
        'site_id': 'site-1',
        'site_code': 'S1',
        'site_name': '演示站点',
        'device_status': 'active',
        'interface_count': 24,
        'link_count': 6,
        'secret_token': 'must-not-leak',
    }
    item.update(overrides)
    return item


def _engine_page(items=None):
    items = [_engine_item()] if items is None else items
    return {
        'items': items,
        'total': len(items),
        'page': 1,
        'page_size': 50,
        'total_pages': 1,
    }


class CmdbResourceRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-resource-list'), '/api/netops/cmdb-resources/',
        )
        self.assertEqual(
            reverse('netops-cmdb-resource-tenants'),
            '/api/netops/cmdb-resources/tenants/',
        )
        self.assertEqual(
            reverse('netops-cmdb-resource-field-authority'),
            '/api/netops/cmdb-resources/field-authority/',
        )
        self.assertEqual(
            reverse('netops-cmdb-resource-backfill-authority'),
            '/api/netops/cmdb-resources/backfill-authority/',
        )

    def test_permissions_split_read_and_backfill(self):
        self.assertEqual(CmdbResourceViewSet.netops_module, 'cmdb')
        for action in ('list', 'tenants', 'field_authority'):
            self.assertEqual(
                CmdbResourceViewSet.rbac_permissions[action], 'netops.cmdb.view',
            )
        self.assertEqual(
            CmdbResourceViewSet.rbac_permissions['backfill_authority'],
            'netops.cmdb.manage',
        )


class NormalizeSearchFiltersTests(SimpleTestCase):
    def test_defaults(self):
        filters = cmdb_resource_ops.normalize_search_filters({})
        self.assertEqual(filters['search_field'], 'all')
        self.assertEqual(filters['search_mode'], 'fuzzy')
        self.assertEqual(filters['asset_type'], 'all')
        self.assertEqual(filters['status'], 'all')
        self.assertEqual(filters['lifecycle_status'], 'all')
        self.assertEqual(filters['tag_ids'], [])
        self.assertTrue(filters['tag_match_all'])
        self.assertEqual(filters['page'], 1)
        self.assertEqual(filters['page_size'], cmdb_resource_ops.DEFAULT_PAGE_SIZE)

    def test_passthrough_and_aliases(self):
        filters = cmdb_resource_ops.normalize_search_filters({
            'search': 'demo-switch-01',
            'search_field': 'hostname',
            'search_mode': 'exact',
            'site_id': 'site-1',
            'asset_type': 'network_device',
            'device_category': 'switch',
            'vendor': 'VendorA',
            'platform': 'nxos',
            'status': 'online',
            'lifecycle_status': 'production',
            'tag_match_all': 'false',
            'limit': '20',
        })
        self.assertEqual(filters['q'], 'demo-switch-01')
        self.assertEqual(filters['search_field'], 'hostname')
        self.assertEqual(filters['search_mode'], 'exact')
        self.assertEqual(filters['site_id'], 'site-1')
        self.assertEqual(filters['device_category'], 'switch')
        self.assertEqual(filters['lifecycle_status'], 'production')
        self.assertFalse(filters['tag_match_all'])
        self.assertEqual(filters['page_size'], 20)

    def test_rejects_unknown_search_field_and_mode(self):
        with self.assertRaisesMessage(ValueError, '检索字段'):
            cmdb_resource_ops.normalize_search_filters({'search_field': 'password'})
        with self.assertRaisesMessage(ValueError, '匹配方式'):
            cmdb_resource_ops.normalize_search_filters({'search_mode': 'regex'})

    def test_tag_ids_accept_array_and_separators(self):
        self.assertEqual(
            cmdb_resource_ops.normalize_search_filters({'tag_ids': ['tag-1', 'tag-2']})['tag_ids'],
            ['tag-1', 'tag-2'],
        )
        self.assertEqual(
            cmdb_resource_ops.normalize_search_filters(
                {'tag_ids': 'tag-1, tag-2;tag-1，tag-3'},
            )['tag_ids'],
            ['tag-1', 'tag-2', 'tag-3'],
        )

    def test_tag_ids_limits(self):
        with self.assertRaisesMessage(ValueError, '最多'):
            cmdb_resource_ops.normalize_search_filters({
                'tag_ids': [f'tag-{index}' for index in range(101)],
            })
        with self.assertRaisesMessage(ValueError, 'tag_ids'):
            cmdb_resource_ops.normalize_search_filters({'tag_ids': 42})

    def test_page_size_is_capped(self):
        filters = cmdb_resource_ops.normalize_search_filters({'page_size': '5000'})
        self.assertEqual(filters['page_size'], cmdb_resource_ops.MAX_PAGE_SIZE)

    def test_long_keyword_rejected(self):
        with self.assertRaisesMessage(ValueError, '关键词'):
            cmdb_resource_ops.normalize_search_filters({'q': 'x' * 129})


class CmdbResourceListViewTests(SimpleTestCase):
    def test_list_passes_filters_and_projects_whitelist(self):
        conn = FakeConn(tag_rows=[
            {'device_id': 'device-1', 'id': 'tag-1', 'category': 'lifecycle',
             'code': 'prod', 'label': 'Production', 'label_zh': '生产',
             'color': '#00aa00'},
        ])
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_resource_search',
            return_value=_engine_page(),
        ) as search:
            response = CmdbResourceViewSet().list(_request({
                'q': 'sw-demo', 'search_field': 'hostname', 'site_id': 'site-1',
                'tag_ids': 'tag-1', 'page': '2', 'page_size': '50',
            }))
        kwargs = search.call_args.kwargs
        self.assertEqual(kwargs['q'], 'sw-demo')
        self.assertEqual(kwargs['search_field'], 'hostname')
        self.assertEqual(kwargs['site_id'], 'site-1')
        self.assertEqual(kwargs['tag_ids'], ['tag-1'])
        self.assertEqual(kwargs['page'], 2)
        item = response.data['items'][0]
        self.assertEqual(set(item) - {'tags'}, set(cmdb_resource_ops.RESOURCE_FIELDS))
        self.assertNotIn('secret_token', item)
        self.assertEqual(item['tags'][0]['label_zh'], '生产')
        self.assertEqual(set(item['tags'][0]), set(cmdb_resource_ops.TAG_FIELDS))
        self.assertEqual(response.data['total'], 1)

    def test_list_skips_tag_query_without_items(self):
        conn = FakeConn()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_resource_search',
            return_value=_engine_page(items=[]),
        ):
            response = CmdbResourceViewSet().list(_request())
        self.assertEqual(response.data['items'], [])
        self.assertEqual(conn.calls, [])

    def test_list_invalid_search_field_returns_400(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_resource_search',
        ) as search:
            with self.assertRaisesMessage(ValidationError, '检索字段'):
                CmdbResourceViewSet().list(_request({'search_field': 'secret'}))
        self.assertFalse(search.called)


class CmdbTenantViewTests(SimpleTestCase):
    def test_tenants_project_display_fields_only(self):
        rows = [{
            'id': 'tenant-default', 'name': '默认组织', 'description': '演示组织',
            'created_at': '2026-12-02T00:00:00Z', 'settings': {'k': 'v'},
        }]
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.list_tenants', return_value=rows,
        ):
            response = CmdbResourceViewSet().tenants(_request())
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(
            set(response.data['items'][0]), {'id', 'name', 'description'},
        )
        self.assertEqual(response.data['items'][0]['id'], 'tenant-default')


class CmdbFieldAuthorityViewTests(SimpleTestCase):
    def test_field_authority_projects_labels_and_advice(self):
        payload = {
            'scope': 'cmdb_ipam_field_authority',
            'summary': {
                'devices': 3, 'interfaces': 8, 'ip_addresses': 5,
                'topology_links': 2, 'issue_count': 4,
            },
            'issues': {
                'site_id_missing': 2,
                'asset_id_orphaned': 0,
                'ip_missing_interface_id': 2,
            },
            'recommendations': ['Backfill devices.site_id before freezing devices.site.'],
        }
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_field_authority_quality',
            return_value=payload,
        ):
            response = CmdbResourceViewSet().field_authority(_request())
        data = response.data
        self.assertTrue(data['backfill_exposed'])
        labels = {item['code']: item for item in data['issues']}
        self.assertEqual(labels['site_id_missing']['label'], '设备缺少站点 ID')
        self.assertEqual(labels['site_id_missing']['count'], 2)
        self.assertEqual(len(data['recommendations']), 2)
        self.assertTrue(all('Backfill' not in text for text in data['recommendations']))
        self.assertEqual(data['summary']['issue_count'], 4)

    def test_field_authority_does_not_call_backfill(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.get_field_authority_quality',
            return_value={'issues': {}, 'summary': {}},
        ), mock.patch(
            'netops.engine.services.cmdb_service.backfill_field_authority',
        ) as backfill:
            CmdbResourceViewSet().field_authority(_request())
        self.assertFalse(backfill.called)
