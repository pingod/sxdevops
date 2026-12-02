"""物理资产分类树接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import asset_tree
from netops.inventory.asset_views import AssetTreeView


@contextmanager
def _connection(conn):
    yield conn


class _Result:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeConn:
    """记录执行的语句，并返回预设的聚合行。"""

    def __init__(self, rows):
        self.rows = rows
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return _Result(self.rows)


def _row(site_id, site_label, asset_type, category, status, count):
    return {
        'site_id': site_id,
        'site_label': site_label,
        'asset_type': asset_type,
        'device_category': category,
        'online_status': status,
        'asset_count': count,
    }


def _tree_conn():
    return _FakeConn([
        _row('site-a', 'Site A', 'server', 'physical', 'online', 4),
        _row('site-a', 'Site A', 'server', 'physical', 'offline', 1),
        _row('site-a', 'Site A', 'network_device', 'switch', 'online', 3),
        _row('site-b', 'Site B', 'network_device', 'switch', 'pending', 2),
        _row('site-b', 'Site B', 'network_device', 'switch', 'mystery', 1),
        _row('', '', '', '', '', 2),
        _row('site-c', 'Site C', 'server', 'physical', 'online', 0),
    ])


class AssetTreeServiceTests(SimpleTestCase):
    def _now(self):
        return datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)

    def test_build_tree_groups_by_site_type_category_status(self):
        payload = asset_tree.build_tree(_tree_conn(), now=self._now())

        self.assertEqual(payload['total'], 13)
        self.assertEqual(payload['generated_at'], '2026-12-02T11:00:00+00:00')

        labels = [node['label'] for node in payload['items']]
        self.assertEqual(labels, ['Site A', 'Site B', '未分配站点'])

        site_a = payload['items'][0]
        self.assertEqual(site_a['kind'], 'site')
        self.assertEqual(site_a['count'], 8)
        self.assertEqual([node['label'] for node in site_a['children']], ['服务器', '网络设备'])

        server_type = site_a['children'][0]
        self.assertEqual(server_type['kind'], 'asset_type')
        self.assertEqual(server_type['count'], 5)
        physical = server_type['children'][0]
        self.assertEqual(physical['kind'], 'device_category')
        self.assertEqual(physical['count'], 5)
        self.assertEqual(
            [(node['label'], node['count']) for node in physical['children']],
            [('在线', 4), ('离线', 1)],
        )

    def test_unassigned_site_is_last_and_uses_other_labels(self):
        payload = asset_tree.build_tree(_tree_conn())
        last = payload['items'][-1]
        self.assertEqual(last['id'], 'unassigned')
        self.assertEqual(last['count'], 2)
        type_node = last['children'][0]
        self.assertEqual(type_node['label'], '其他类型')
        self.assertEqual(type_node['children'][0]['label'], '未分类')

    def test_zero_count_rows_are_skipped(self):
        payload = asset_tree.build_tree(_tree_conn())
        self.assertNotIn('Site C', [node['label'] for node in payload['items']])

    def test_status_children_are_ordered(self):
        payload = asset_tree.build_tree(_tree_conn())
        site_b = payload['items'][1]
        statuses = [
            node['label']
            for node in site_b['children'][0]['children'][0]['children']
        ]
        self.assertEqual(statuses, ['待确认', '未知'])
        unknown = site_b['children'][0]['children'][0]['children'][1]
        self.assertEqual(unknown['count'], 1)

    def test_site_and_type_nodes_carry_filter_branch(self):
        payload = asset_tree.build_tree(_tree_conn())
        site_a = payload['items'][0]
        self.assertEqual(site_a['branch'], {'site_id': 'site-a', 'asset_type': ''})
        server_type = site_a['children'][0]
        self.assertEqual(
            server_type['branch'], {'site_id': 'site-a', 'asset_type': 'server'},
        )
        physical = server_type['children'][0]
        self.assertNotIn('branch', physical)
        unassigned = payload['items'][-1]
        self.assertEqual(
            unassigned['branch'], {'site_id': 'unassigned', 'asset_type': ''},
        )

    def test_parent_counts_equal_child_sums(self):
        payload = asset_tree.build_tree(_tree_conn())
        for site in payload['items']:
            self.assertEqual(site['count'], sum(c['count'] for c in site['children']))
            for asset_type in site['children']:
                self.assertEqual(
                    asset_type['count'],
                    sum(c['count'] for c in asset_type['children']),
                )
                for category in asset_type['children']:
                    self.assertEqual(
                        category['count'],
                        sum(c['count'] for c in category['children']),
                    )

    def test_tree_sql_deduplicates_assets_and_has_no_sensitive_columns(self):
        conn = _tree_conn()
        asset_tree.build_tree(conn)
        sql = conn.statements[0][0]
        self.assertIn('COUNT(DISTINCT pa.id) AS asset_count', sql)
        self.assertIn('LEFT JOIN devices d ON d.asset_id = pa.id', sql)
        lowered = sql.lower()
        for column in ('password', 'snmp_community', 'vault_path', 'fingerprint',
                       'management_ip', 'mac_address'):
            self.assertNotIn(column, lowered)

    def test_unknown_status_maps_to_unknown(self):
        self.assertEqual(asset_tree.status_label(''), '未知')
        payload = asset_tree.build_tree(_FakeConn([_row('s', 'S', 'server', 'c', 'weird', 1)]))
        statuses = payload['items'][0]['children'][0]['children'][0]['children']
        self.assertEqual([(n['label'], n['count']) for n in statuses], [('未知', 1)])

    def test_unknown_type_and_category_keep_raw_key(self):
        self.assertEqual(asset_tree.type_label('rack'), 'rack')
        self.assertEqual(asset_tree.category_label('switch'), 'switch')
        self.assertEqual(asset_tree.type_label(''), '其他类型')
        self.assertEqual(asset_tree.category_label(''), '未分类')
        self.assertEqual(asset_tree.status_label(''), '未知')


class AssetTreeViewTests(SimpleTestCase):
    def _view(self):
        view = AssetTreeView()
        view.request = SimpleNamespace(query_params={})
        return view

    def test_view_requires_device_view_permission(self):
        self.assertEqual(AssetTreeView.required_permissions, ('netops.device.view',))
        self.assertEqual(AssetTreeView.netops_module, 'inventory')

    def test_view_returns_payload(self):
        payload = {'items': [], 'total': 0}
        view = self._view()
        with mock.patch.object(
            asset_tree, 'build_tree', return_value=payload,
        ), mock.patch('netops.inventory.asset_views.engine_connection',
                      lambda: _connection(None)):
            response = view.get(view.request)
        self.assertEqual(response.data, payload)

    def test_view_translates_engine_exception(self):
        view = self._view()
        with mock.patch.object(
            asset_tree, 'build_tree', side_effect=ValueError('bad tree'),
        ), mock.patch('netops.inventory.asset_views.engine_connection',
                      lambda: _connection(None)):
            with self.assertRaises(ValidationError) as ctx:
                view.get(view.request)
        self.assertIn('bad tree', str(ctx.exception.detail))

    def test_route_reverses(self):
        self.assertEqual(reverse('netops-asset-tree'), '/api/netops/assets/tree/')
