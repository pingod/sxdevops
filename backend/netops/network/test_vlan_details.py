"""VLAN 端口与终端明细、VLAN 清单导出的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import vlan_detail_ops
from netops.network import views as network_views
from netops.network.views import VlanViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeRow(dict):
    """支持下标与属性两种读取方式的行对象。"""

    def __getitem__(self, key):
        return dict.__getitem__(self, key)


class FakeConn:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)

    def commit(self):
        return None


@contextmanager
def _connection(conn):
    yield conn


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _scope(site_ids=None, device_group_ids=None, tenant_id=''):
    return SimpleNamespace(
        site_ids=site_ids, device_group_ids=device_group_ids, tenant_id=tenant_id,
    )


def _engine_details(**overrides):
    payload = {
        'cmdb_observed_only': False,
        'port_detail_rows': [
            {
                'device_id': 'device-1',
                'device_hostname': 'sw-1',
                'device_ip': '192.0.2.10',
                'interface_name': 'Gi1/0/1',
                'description': '接入',
                'port_mode': 'access',
                'tagging': 'untagged',
                'source': 'cmdb_cli_snapshot',
                'tenant_id': 'tenant-default',
                'secret_token': 'must-not-leak',
            },
        ],
        'endpoint_details': [
            {
                'source': 'arp',
                'ip_address': '192.0.2.20',
                'mac_address': 'aa:bb:cc:dd:ee:ff',
                'interface_name': 'Gi1/0/1',
                'device_hostname': 'sw-1',
                'device_ip': '192.0.2.10',
                'last_updated': '2026-12-01T08:00:00+00:00',
                'vrf_id': 'vrf-1',
            },
        ],
        'meta': {
            'port_count': 1,
            'undocumented_port_count': 0,
            'arp_count': 1,
            'mac_count': 2,
            'endpoint_last_seen_at': '2026-12-01T08:00:00+00:00',
            'interface_collected_at': '2026-12-01T07:00:00+00:00',
            'arp_collected_at': '2026-12-01T07:30:00+00:00',
            'mac_collected_at': '2026-12-01T07:40:00+00:00',
            'gateway': '192.0.2.1',
        },
    }
    payload.update(overrides)
    return payload


def _engine_export_row(**overrides):
    row = {column: '' for column in vlan_detail_ops.EXPORT_COLUMNS}
    row.update({
        '站点': 'site-1',
        '设备名称': 'sw-1',
        '设备IP': '192.0.2.10',
        'VLAN ID': 100,
        'VLAN描述': '业务',
        '接入接口': 'Gi1/0/1',
        '接口描述': '接入',
        'ARP/MAC信息': 'ARP: 192.0.2.20 / aa:bb:cc:dd:ee:ff',
        'tenant_id': 'tenant-default',
        'credential_ref': 'must-not-leak',
    })
    row.update(overrides)
    return row


class VlanDetailRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-vlan-details', kwargs={'pk': 'vlan-1'}),
            '/api/netops/cmdb-vlans/vlan-1/details/',
        )
        self.assertEqual(
            reverse('netops-cmdb-vlan-export'),
            '/api/netops/cmdb-vlans/export/',
        )

    def test_actions_are_read_only_and_require_view(self):
        self.assertEqual(set(VlanViewSet.details.mapping), {'get'})
        self.assertEqual(set(VlanViewSet.export.mapping), {'get'})
        self.assertEqual(VlanViewSet.rbac_permissions['details'], 'netops.cmdb.view')
        self.assertEqual(VlanViewSet.rbac_permissions['export'], 'netops.cmdb.view')

    def test_router_prefixes_unchanged(self):
        from netops.network.urls import router

        prefixes = {prefix for prefix, _view, _basename in router.registry}
        self.assertIn('cmdb-vlans', prefixes)
        self.assertNotIn('cmdb-vlan-details', prefixes)
        self.assertNotIn('cmdb-vlan-export', prefixes)


class NormalizeVlanPkTests(SimpleTestCase):
    def test_rejects_empty(self):
        with self.assertRaisesMessage(ValueError, 'VLAN ID 不能为空'):
            vlan_detail_ops.normalize_vlan_pk('   ')

    def test_trims_identifier(self):
        self.assertEqual(vlan_detail_ops.normalize_vlan_pk(' vlan-1 '), 'vlan-1')


class VlanSiteIdTests(SimpleTestCase):
    def test_reads_site_from_catalog_row(self):
        conn = FakeConn([FakeRow({'site_id': 'site-1'})])
        self.assertEqual(vlan_detail_ops.vlan_site_id(conn, 'vlan-1'), 'site-1')
        self.assertEqual(conn.calls[0][1], ('vlan-1',))

    def test_observed_row_decodes_site_token(self):
        conn = FakeConn()
        self.assertEqual(
            vlan_detail_ops.vlan_site_id(conn, 'cmdb-vlan-observed:site-1:100'),
            'site-1',
        )
        self.assertEqual(
            vlan_detail_ops.vlan_site_id(conn, 'cmdb-vlan-observed:unassigned:100'),
            '',
        )
        self.assertEqual(conn.calls, [])

    def test_missing_row_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, 'VLAN 不存在'):
            vlan_detail_ops.vlan_site_id(FakeConn(), 'vlan-404')


class AssertSiteVisibleTests(SimpleTestCase):
    def test_unrestricted_scope_allows_everything(self):
        vlan_detail_ops.assert_site_visible(_scope(), 'site-1')

    def test_site_grant_allows_member_site(self):
        vlan_detail_ops.assert_site_visible(_scope(site_ids=('site-1',)), 'site-1')

    def test_site_grant_denies_other_site(self):
        with self.assertRaisesMessage(PermissionError, '没有该站点 VLAN 的明细权限'):
            vlan_detail_ops.assert_site_visible(_scope(site_ids=('site-2',)), 'site-1')

    def test_device_group_only_scope_fails_closed(self):
        with self.assertRaisesMessage(PermissionError, '没有该站点 VLAN 的明细权限'):
            vlan_detail_ops.assert_site_visible(_scope(device_group_ids=('group-1',)), 'site-1')


class ProjectDetailsTests(SimpleTestCase):
    def test_whitelists_fields_and_drops_secrets(self):
        data = vlan_detail_ops.project_details(_engine_details())
        self.assertEqual(set(data), {
            'observed_only', 'port_detail_rows', 'endpoint_details', 'meta',
            'generated_at',
        })
        port = data['port_detail_rows'][0]
        self.assertEqual(set(port), set(vlan_detail_ops._PORT_TEXT_FIELDS))
        self.assertNotIn('tenant_id', port)
        self.assertNotIn('secret_token', port)
        endpoint = data['endpoint_details'][0]
        self.assertEqual(set(endpoint), set(vlan_detail_ops._ENDPOINT_TEXT_FIELDS))
        self.assertNotIn('vrf_id', endpoint)

    def test_meta_projects_counts_and_times_only(self):
        data = vlan_detail_ops.project_details(_engine_details())
        meta = data['meta']
        self.assertEqual(meta['port_count'], 1)
        self.assertEqual(meta['mac_count'], 2)
        self.assertEqual(meta['arp_collected_at'], '2026-12-01T07:30:00+00:00')
        self.assertNotIn('gateway', meta)

    def test_empty_payload_returns_zeros_and_empty_lists(self):
        data = vlan_detail_ops.project_details(None)
        self.assertFalse(data['observed_only'])
        self.assertEqual(data['port_detail_rows'], [])
        self.assertEqual(data['endpoint_details'], [])
        for field in vlan_detail_ops._META_INT_FIELDS:
            self.assertEqual(data['meta'][field], 0)
        self.assertEqual(data['meta']['interface_collected_at'], '')

    def test_observed_only_flag_is_preserved(self):
        data = vlan_detail_ops.project_details(_engine_details(cmdb_observed_only=True))
        self.assertTrue(data['observed_only'])


class LoadDetailsTests(SimpleTestCase):
    def _call(self, *, scope=None, engine=None, site_id='', device_id=''):
        conn = FakeConn([FakeRow({'site_id': 'site-1'})])
        with mock.patch.object(
            vlan_detail_ops, 'resource_scope', return_value=scope or _scope(),
        ), mock.patch.object(
            vlan_detail_ops, '_service',
            return_value=SimpleNamespace(get_vlan_details=engine or mock.Mock(
                return_value=_engine_details(),
            )),
        ):
            payload = vlan_detail_ops.load_details(
                conn, USER, 'vlan-1', site_id=site_id, device_id=device_id,
            )
        return payload, conn

    def test_passes_filters_to_engine(self):
        engine = mock.Mock(return_value=_engine_details())
        _payload, conn = self._call(
            engine=engine, site_id='site-1', device_id='device-1',
        )
        self.assertEqual(engine.call_args.args[1], 'vlan-1')
        self.assertEqual(
            engine.call_args.kwargs, {'site_id': 'site-1', 'device_id': 'device-1'},
        )
        self.assertEqual(conn.calls[0][1], ('vlan-1',))

    def test_engine_not_found_becomes_lookup_error(self):
        engine = mock.Mock(side_effect=ValueError('VLAN not found in the requested site'))
        with self.assertRaisesMessage(LookupError, 'VLAN 不存在或不在指定范围内'):
            self._call(engine=engine)

    def test_other_value_errors_propagate(self):
        engine = mock.Mock(side_effect=ValueError('bad vlan number'))
        with self.assertRaisesMessage(ValueError, 'bad vlan number'):
            self._call(engine=engine)

    def test_unauthorized_site_blocks_engine_call(self):
        engine = mock.Mock(return_value=_engine_details())
        with self.assertRaises(PermissionError):
            self._call(scope=_scope(site_ids=('site-2',)), engine=engine)
        self.assertFalse(engine.called)


class ExportScopeTests(SimpleTestCase):
    def test_unrestricted_scope_passes_site_and_empty_tenant(self):
        self.assertEqual(
            vlan_detail_ops._export_scope(_scope(), 'site-1'), ('site-1', ''),
        )

    def test_restricted_scope_requires_site(self):
        with self.assertRaisesMessage(ValueError, '必须指定授权站点'):
            vlan_detail_ops._export_scope(_scope(site_ids=('site-1',)), '')

    def test_restricted_scope_rejects_foreign_site(self):
        with self.assertRaisesMessage(PermissionError, '没有该站点的 VLAN 导出权限'):
            vlan_detail_ops._export_scope(_scope(site_ids=('site-1',)), 'site-2')

    def test_restricted_scope_passes_tenant(self):
        self.assertEqual(
            vlan_detail_ops._export_scope(
                _scope(site_ids=('site-1',), tenant_id='tenant-1'), 'site-1',
            ),
            ('site-1', 'tenant-1'),
        )

    def test_device_group_only_scope_cannot_export(self):
        with self.assertRaisesMessage(PermissionError, '设备组授权无法导出 VLAN 清单'):
            vlan_detail_ops._export_scope(_scope(device_group_ids=('group-1',)), 'site-1')


class ExportRowsTests(SimpleTestCase):
    def _call(self, rows=None, scope=None, site_id=''):
        conn = FakeConn()
        engine = mock.Mock(return_value=[_engine_export_row()] if rows is None else rows)
        with mock.patch.object(
            vlan_detail_ops, 'resource_scope', return_value=scope or _scope(),
        ), mock.patch.object(
            vlan_detail_ops, '_service',
            return_value=SimpleNamespace(export_vlans=engine),
        ):
            items, generated_at = vlan_detail_ops.export_rows(
                conn, USER, site_id=site_id,
            )
        return items, generated_at, engine

    def test_rows_are_projected_to_fixed_columns(self):
        items, generated_at, engine = self._call(site_id='site-1')
        self.assertEqual(
            engine.call_args.kwargs, {'site_id': 'site-1', 'tenant_id': ''},
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(set(items[0]), set(vlan_detail_ops.EXPORT_COLUMNS))
        self.assertEqual(items[0]['VLAN ID'], 100)
        self.assertNotIn('tenant_id', items[0])
        self.assertNotIn('credential_ref', items[0])
        self.assertTrue(generated_at)

    def test_csv_has_header_and_escaped_cells(self):
        csv_text = vlan_detail_ops.render_csv([
            _engine_export_row(**{'接口描述': 'a,b "c"'}),
        ])
        lines = csv_text.splitlines()
        self.assertEqual(lines[0], ','.join(vlan_detail_ops.EXPORT_COLUMNS))
        self.assertEqual(len(lines), 2)
        self.assertIn('"a,b ""c"""', lines[1])

    def test_unknown_columns_are_ignored(self):
        csv_text = vlan_detail_ops.render_csv([
            {**_engine_export_row(), 'extra': 'x'},
        ])
        self.assertNotIn('extra', csv_text.splitlines()[0])


class VlanDetailsViewTests(SimpleTestCase):
    def _call(self, params=None, *, payload=None, error=None):
        conn = FakeConn()
        target = mock.Mock(
            return_value=payload or vlan_detail_ops.project_details(_engine_details()),
            side_effect=error,
        )
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(VlanViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(
                    vlan_detail_ops, 'load_details', target,
                ) as load_call, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = VlanViewSet().details(_request(params), pk='vlan-1')
        return response, load_call, mirror

    def test_passes_filters_and_returns_projection(self):
        response, load_call, mirror = self._call(
            {'site_id': 'site-1', 'device_id': 'device-1'},
        )
        self.assertEqual(load_call.call_args.args[1], USER)
        self.assertEqual(load_call.call_args.args[2], 'vlan-1')
        self.assertEqual(
            load_call.call_args.kwargs,
            {'site_id': 'site-1', 'device_id': 'device-1'},
        )
        self.assertEqual(set(response.data), {
            'observed_only', 'port_detail_rows', 'endpoint_details', 'meta',
            'generated_at',
        })
        self.assertFalse(mirror.called)

    def test_lookup_error_becomes_404(self):
        with self.assertRaises(NotFound):
            self._call(error=LookupError('VLAN 不存在。'))

    def test_permission_error_becomes_403(self):
        with self.assertRaises(PermissionDenied):
            self._call(error=PermissionError('当前账号没有该站点 VLAN 的明细权限。'))


class VlanExportViewTests(SimpleTestCase):
    def _call(self, params=None, *, rows=None, error=None):
        conn = FakeConn()
        target = mock.Mock(
            return_value=(rows if rows is not None else [_engine_export_row()],
                          '2026-12-02T08:00:00+00:00'),
            side_effect=error,
        )
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(VlanViewSet, 'netops_user', lambda self: USER), \
                mock.patch.object(
                    vlan_detail_ops, 'export_rows', target,
                ) as export_call, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = VlanViewSet().export(_request(params))
        return response, export_call, mirror

    def test_returns_csv_with_bom_and_headers(self):
        response, export_call, mirror = self._call({'site_id': 'site-1'})
        self.assertEqual(export_call.call_args.kwargs, {'site_id': 'site-1'})
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(
            response['Content-Disposition'], 'attachment; filename="vlan_inventory.csv"',
        )
        self.assertEqual(response['X-Total-Count'], '1')
        body = response.content.decode('utf-8')
        self.assertTrue(body.startswith('﻿'))
        self.assertIn('站点', body.splitlines()[0])
        self.assertFalse(mirror.called)

    def test_validation_error_becomes_400(self):
        with self.assertRaises(ValidationError):
            self._call(error=ValueError('受限账号导出 VLAN 清单必须指定授权站点。'))

    def test_permission_error_becomes_403(self):
        with self.assertRaises(PermissionDenied):
            self._call(error=PermissionError('设备组授权无法导出 VLAN 清单。'))

    def test_empty_export_still_has_header(self):
        response, _call, _mirror = self._call(rows=[])
        self.assertEqual(response['X-Total-Count'], '0')
        lines = response.content.decode('utf-8').lstrip('﻿').splitlines()
        self.assertEqual(lines, [','.join(vlan_detail_ops.EXPORT_COLUMNS)])
