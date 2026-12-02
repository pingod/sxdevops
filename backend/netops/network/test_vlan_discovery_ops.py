"""VLAN 目录观测证据与目录重算适配层、路由与视图的单元测试。

所有引擎函数与数据库连接均为 mock，不访问真实引擎或数据库。
"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import vlan_discovery_ops, views as network_views
from netops.network.views import VlanViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeConn:
    """按 SQL 特征路由的只读连接桩。"""

    def __init__(self, *, vlan_row=None, interface_rows=None, arp_rows=None,
                 mac_rows=None, cli_rows=None):
        self.vlan_row = vlan_row
        self.rows = {
            'FROM interfaces i': interface_rows or [],
            'FROM arp_table t': arp_rows or [],
            'FROM mac_table t': mac_rows or [],
            'FROM cmdb_device_vlan_observations o': cli_rows or [],
        }
        self.executed = []
        self.committed = False

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self

    def fetchone(self):
        return self.vlan_row

    def fetchall(self):
        sql = self.executed[-1][0] if self.executed else ''
        for marker, rows in self.rows.items():
            if marker in sql:
                return list(rows)
        return []

    def commit(self):
        self.committed = True


def _scope(*, tenant_id=None, site_ids=None, device_group_ids=None):
    return SimpleNamespace(
        tenant_id=tenant_id, site_ids=site_ids, device_group_ids=device_group_ids,
    )


def _patch_scope(scope):
    return mock.patch(
        'netops.engine.services.rack_scope_service.allowed_resource_scope',
        return_value=scope,
    )


def _vlan_row(**overrides):
    row = {
        'id': 'vlan-1', 'vlan_id': 100, 'name': '业务', 'site_id': 'site-1',
        'status': 'active', 'discovery_source': 'interface_vlan',
        'first_discovered_at': '2026-01-01T00:00:00+00:00',
        'last_discovered_at': '2026-01-02T00:00:00+00:00',
        'site_name': '站点一', 'internal_marker': 'drop-me',
    }
    row.update(overrides)
    return row


class PageParamTests(SimpleTestCase):
    def test_clamps_page_and_size(self):
        self.assertEqual(vlan_discovery_ops.page_params(0, 0), (1, 50))
        self.assertEqual(vlan_discovery_ops.page_params(-5, -5), (1, 1))
        self.assertEqual(vlan_discovery_ops.page_params('x', 'y'), (1, 50))
        self.assertEqual(vlan_discovery_ops.page_params(3, 1000), (3, 200))
        self.assertEqual(vlan_discovery_ops.page_params(10 ** 9, 20), (100000, 20))


class LoadVlanTests(SimpleTestCase):
    def test_load_vlan_whitelists_fields(self):
        conn = FakeConn(vlan_row=_vlan_row())
        payload = vlan_discovery_ops.load_vlan(conn, 'vlan-1')
        self.assertEqual(payload['vlan_id'], 100)
        self.assertEqual(payload['site_name'], '站点一')
        self.assertNotIn('internal_marker', payload)

    def test_load_vlan_rejects_blank_id(self):
        with self.assertRaisesMessage(ValueError, '不能为空'):
            vlan_discovery_ops.load_vlan(FakeConn(), '  ')

    def test_load_vlan_missing_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '不存在'):
            vlan_discovery_ops.load_vlan(FakeConn(vlan_row=None), 'vlan-x')


class EvidenceTests(SimpleTestCase):
    def _conn(self):
        return FakeConn(
            vlan_row=_vlan_row(),
            interface_rows=[
                {'device_id': 'dev-1', 'hostname': 'sw-1', 'interface_name': 'Gi0/1',
                 'access_vlan': '100', 'native_vlan': '', 'allowed_vlans': '10-20',
                 'last_seen': '2026-01-03T00:00:00+00:00', 'site_id': 'site-1'},
                {'device_id': 'dev-1', 'hostname': 'sw-1', 'interface_name': 'Vlan100',
                 'access_vlan': '', 'native_vlan': '', 'allowed_vlans': '',
                 'last_seen': '2026-01-04T00:00:00+00:00', 'site_id': 'site-1'},
            ],
            arp_rows=[{'device_id': 'dev-1', 'hostname': 'sw-1', 'interface_name': 'Gi0/1',
                       'last_updated': '2026-01-05T00:00:00+00:00'}],
            mac_rows=[{'device_id': 'dev-2', 'hostname': 'sw-2', 'interface_name': 'Gi0/2',
                       'last_updated': '2026-01-06T00:00:00+00:00'}],
            cli_rows=[{'device_id': 'dev-2', 'hostname': 'sw-2', 'vlan_name': '业务',
                       'observed_at': '2026-01-07T00:00:00+00:00'}],
        )

    def test_evidence_aggregates_sources_and_counts(self):
        conn = self._conn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.vlan_discovery_service.has_live_vlan_observations',
            return_value=True,
        ):
            payload = vlan_discovery_ops.vlan_evidence(conn, USER, 'vlan-1')
        self.assertTrue(payload['live'])
        self.assertEqual(payload['device_count'], 2)
        sources = {item['source']: item['count'] for item in payload['source_counts']}
        self.assertEqual(sources['interface_access'], 1)
        self.assertEqual(sources['interface_svi'], 1)
        self.assertEqual(sources['arp_table'], 1)
        self.assertEqual(sources['mac_table'], 1)
        self.assertEqual(sources['cli_vlan'], 1)
        self.assertNotIn('interface_trunk', sources)
        self.assertEqual(payload['total'], 5)
        self.assertEqual(payload['items'][0]['observed_at'], '2026-01-07T00:00:00+00:00')
        for item in payload['items']:
            self.assertEqual(
                set(item), {'device_id', 'hostname', 'source', 'interface_name', 'observed_at'},
            )

    def test_evidence_paginates(self):
        conn = self._conn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.vlan_discovery_service.has_live_vlan_observations',
            return_value=False,
        ):
            payload = vlan_discovery_ops.vlan_evidence(
                conn, USER, 'vlan-1', page=2, page_size=2,
            )
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 2)
        self.assertEqual(len(payload['items']), 2)
        self.assertEqual(payload['total'], 5)

    def test_evidence_denied_for_unlisted_site(self):
        conn = self._conn()
        with _patch_scope(_scope(site_ids=('site-9',))):
            with self.assertRaises(PermissionError):
                vlan_discovery_ops.vlan_evidence(conn, USER, 'vlan-1')

    def test_evidence_site_grant_filters_devices(self):
        conn = self._conn()
        with _patch_scope(_scope(site_ids=('site-1',))), mock.patch(
            'netops.engine.services.vlan_discovery_service.has_live_vlan_observations',
            return_value=True,
        ):
            payload = vlan_discovery_ops.vlan_evidence(conn, USER, 'vlan-1')
        self.assertEqual(payload['total'], 5)
        sqls = [sql for sql, _params in conn.executed]
        self.assertTrue(any('d.device_group_id' in sql or 'd.site_id' in sql for sql in sqls))

    def test_evidence_device_group_scope_uses_device_predicate(self):
        conn = self._conn()
        with _patch_scope(_scope(device_group_ids=('g1',))), mock.patch(
            'netops.engine.services.vlan_discovery_service.has_live_vlan_observations',
            return_value=True,
        ):
            payload = vlan_discovery_ops.vlan_evidence(conn, USER, 'vlan-1')
        self.assertEqual(payload['total'], 5)
        sqls = [sql for sql, _params in conn.executed]
        self.assertTrue(any('d.device_group_id IN' in sql for sql in sqls))

    def test_evidence_skips_out_of_range_vlan(self):
        conn = FakeConn(vlan_row=_vlan_row(vlan_id=5000))
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.vlan_discovery_service.has_live_vlan_observations',
            return_value=False,
        ):
            payload = vlan_discovery_ops.vlan_evidence(conn, USER, 'vlan-1')
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['items'], [])


class ReconcileTests(SimpleTestCase):
    def test_global_scope_reconciles_all_sites(self):
        conn = FakeConn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.vlan_discovery_service.sync_observed_vlans',
            return_value={'observed': 4, 'created': 1, 'updated': 2, 'deleted': 1,
                          'linked_prefixes': 3, 'internal_marker': 'drop-me'},
        ) as engine_call:
            payload = vlan_discovery_ops.reconcile(conn, USER)
        self.assertEqual(engine_call.call_args.kwargs['site_scope'], None)
        self.assertIs(engine_call.call_args.kwargs['conn'], conn)
        self.assertEqual(
            payload,
            {'site_id': '', 'observed': 4, 'created': 1, 'updated': 2,
             'deleted': 1, 'linked_prefixes': 3},
        )

    def test_global_scope_passes_requested_site(self):
        conn = FakeConn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.vlan_discovery_service.sync_observed_vlans',
            return_value={},
        ) as engine_call:
            payload = vlan_discovery_ops.reconcile(conn, USER, site_id='site-1')
        self.assertEqual(engine_call.call_args.kwargs['site_scope'], 'site-1')
        self.assertEqual(payload['site_id'], 'site-1')
        self.assertEqual(payload['created'], 0)

    def test_restricted_scope_requires_site(self):
        conn = FakeConn()
        with _patch_scope(_scope(site_ids=('site-1',))):
            with self.assertRaisesMessage(ValueError, '必须指定授权站点'):
                vlan_discovery_ops.reconcile(conn, USER)

    def test_restricted_scope_rejects_other_site(self):
        conn = FakeConn()
        with _patch_scope(_scope(site_ids=('site-1',))):
            with self.assertRaises(PermissionError):
                vlan_discovery_ops.reconcile(conn, USER, site_id='site-2')

    def test_restricted_scope_allows_granted_site(self):
        conn = FakeConn()
        with _patch_scope(_scope(site_ids=('site-1',))), mock.patch(
            'netops.engine.services.vlan_discovery_service.sync_observed_vlans',
            return_value={'observed': 1, 'created': 0, 'updated': 0, 'deleted': 0,
                          'linked_prefixes': 0},
        ) as engine_call:
            payload = vlan_discovery_ops.reconcile(conn, USER, site_id='site-1')
        self.assertEqual(engine_call.call_args.kwargs['site_scope'], 'site-1')
        self.assertEqual(payload['observed'], 1)

    def test_device_group_scope_rejected(self):
        conn = FakeConn()
        with _patch_scope(_scope(device_group_ids=('g1',))):
            with self.assertRaises(PermissionError):
                vlan_discovery_ops.reconcile(conn, USER, site_id='site-1')


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(
            reverse('netops-cmdb-vlan-evidence', args=['vlan-1']),
            '/api/netops/cmdb-vlans/vlan-1/evidence/',
        )
        self.assertEqual(
            reverse('netops-cmdb-vlan-reconcile'),
            '/api/netops/cmdb-vlans/reconcile/',
        )

    def test_permissions_registered(self):
        self.assertEqual(VlanViewSet.rbac_permissions['evidence'], 'netops.cmdb.view')
        self.assertEqual(VlanViewSet.rbac_permissions['reconcile'], 'netops.cmdb.manage')


class ViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def _patched_conn(self, conn):
        return mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        )

    def test_evidence_view_forwards_pagination(self):
        conn = FakeConn()
        view = VlanViewSet()
        view.request = self._request(params={'page': '2', 'page_size': '50'})
        with self._patched_conn(conn), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            vlan_discovery_ops, 'vlan_evidence', return_value={'total': 0},
        ) as evidence:
            response = view.evidence(view.request, pk='vlan-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(evidence.call_args.args[2], 'vlan-1')
        self.assertEqual(evidence.call_args.kwargs['page'], 2)
        self.assertEqual(evidence.call_args.kwargs['page_size'], 50)

    def test_reconcile_view_commits_and_mirrors(self):
        conn = FakeConn()
        view = VlanViewSet()
        view.request = self._request(data={'site_id': 'site-1'})
        with self._patched_conn(conn), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirror, mock.patch.object(
            vlan_discovery_ops, 'reconcile',
            return_value={'site_id': 'site-1', 'observed': 2, 'created': 1,
                          'updated': 0, 'deleted': 0, 'linked_prefixes': 0},
        ) as reconcile:
            response = view.reconcile(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(conn.committed)
        self.assertEqual(reconcile.call_args.kwargs['site_id'], 'site-1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.cmdb.vlan.reconcile')
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'site-1')

    def test_reconcile_view_translates_permission_error(self):
        conn = FakeConn()
        view = VlanViewSet()
        view.request = self._request(data={})
        with self._patched_conn(conn), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            vlan_discovery_ops, 'reconcile',
            side_effect=PermissionError('当前账号没有该站点的 VLAN 目录重算权限。'),
        ):
            with self.assertRaises(Exception) as ctx:
                view.reconcile(view.request)
        self.assertEqual(getattr(ctx.exception, 'status_code', None), 403)
        self.assertFalse(conn.committed)

    def test_reconcile_view_translates_validation_error(self):
        conn = FakeConn()
        view = VlanViewSet()
        view.request = self._request(data={})
        with self._patched_conn(conn), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            vlan_discovery_ops, 'reconcile',
            side_effect=ValueError('受限账号重算 VLAN 目录必须指定授权站点。'),
        ):
            with self.assertRaises(ValidationError):
                view.reconcile(view.request)
