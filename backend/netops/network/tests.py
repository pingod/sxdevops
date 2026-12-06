"""Wave 4 网络 CMDB 与 IPAM 的单元测试（不访问 nexora 数据库）。"""
import os
from unittest.mock import patch

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIRequestFactory

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.network import (
    cmdb_mapping_service,
    locator_ops_service,
    rack_ops_service,
    reconciliation_ops_service,
    services,
)
from netops.network.urls import router
from netops.core.views import NetopsTimeout, translate_engine_exception
from netops.network.views import (
    SubnetViewSet,
    _id_list,
    _revision_value,
    _space_overrides,
)


class NetworkRouteTests(SimpleTestCase):
    def test_wave4_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {
            'cmdb-sites', 'cmdb-racks', 'cmdb-vrfs', 'cmdb-vlans',
            'cmdb-device-types', 'cmdb-rack-types', 'cmdb-rack-devices', 'cmdb-odf',
            'cmdb-vlan-business-bindings',
            'cmdb-mappings',
            'cmdb-resources',
            'rack-data-quality',
            'ipam-address-spaces', 'ipam-fhrp-groups', 'ipam-vips', 'ipam-subnets',
            'ipam-addresses', 'ipam-interface-prefixes', 'ipam-inventory',
            'ipam-routing-contexts',
            'ipam-pools', 'ipam-leases',
            'ipam-vlan-groups', 'ipam-route-targets', 'ipam-rirs',
            'ipam-aggregates', 'ipam-asns',
            'reconciliation',
            'ip-locator',
        })

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_network')
        self.assertEqual(config.name, 'netops.network')

    def test_subnet_address_route_is_reversible(self):
        url = reverse('netops-ipam-subnet-addresses', kwargs={'pk': 'prefix-1'})
        self.assertEqual(url, '/api/netops/ipam-subnets/prefix-1/addresses/')

    def test_address_space_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-subnet-address-space-preview', kwargs={'pk': 'p1'}),
            '/api/netops/ipam-subnets/p1/address-space/preview/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-address-space-apply', kwargs={'pk': 'p1'}),
            '/api/netops/ipam-subnets/p1/address-space/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-address-space-batch-preview'),
            '/api/netops/ipam-subnets/address-space/batch/preview/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-address-space-batch-apply'),
            '/api/netops/ipam-subnets/address-space/batch/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-gateway-candidates', kwargs={'pk': 'p1'}),
            '/api/netops/ipam-subnets/p1/gateway-candidates/',
        )

    def test_interface_prefix_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-interface-prefix-list'),
            '/api/netops/ipam-interface-prefixes/',
        )
        self.assertEqual(
            reverse('netops-ipam-interface-prefix-preview'),
            '/api/netops/ipam-interface-prefixes/preview/',
        )
        self.assertEqual(
            reverse('netops-ipam-interface-prefix-generate'),
            '/api/netops/ipam-interface-prefixes/generate/',
        )

    def test_reconciliation_finding_action_route_is_reversible(self):
        url = reverse(
            'netops-reconciliation-request-action',
            kwargs={'finding_id': 'finding-1'},
        )
        self.assertEqual(
            url, '/api/netops/reconciliation/findings/finding-1/actions/'
        )

    def test_reconciliation_ignore_rule_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-reconciliation-actions'),
            '/api/netops/reconciliation/actions/',
        )
        self.assertEqual(
            reverse('netops-reconciliation-ignore-rules'),
            '/api/netops/reconciliation/ignore-rules/',
        )
        self.assertEqual(
            reverse(
                'netops-reconciliation-ignore-rule-detail',
                kwargs={'rule_id': 'rule-1'},
            ),
            '/api/netops/reconciliation/ignore-rules/rule-1/',
        )

    def test_cmdb_mapping_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-mapping-list'),
            '/api/netops/cmdb-mappings/',
        )
        self.assertEqual(
            reverse('netops-cmdb-mapping-preview'),
            '/api/netops/cmdb-mappings/preview/',
        )
        self.assertEqual(
            reverse('netops-cmdb-mapping-report'),
            '/api/netops/cmdb-mappings/report/',
        )
        self.assertEqual(
            reverse('netops-cmdb-mapping-import-plan'),
            '/api/netops/cmdb-mappings/import/',
        )
        self.assertEqual(
            reverse('netops-cmdb-mapping-detail', kwargs={'pk': 'map-1'}),
            '/api/netops/cmdb-mappings/map-1/',
        )

    def test_locator_routing_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ip-locator-route-cache'),
            '/api/netops/ip-locator/route-cache/',
        )
        self.assertEqual(
            reverse('netops-ip-locator-bgp-routes'),
            '/api/netops/ip-locator/bgp-routes/',
        )
        self.assertEqual(
            reverse('netops-ip-locator-routing-neighbors'),
            '/api/netops/ip-locator/routing-neighbors/',
        )


class NetworkFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'cmdb', 'ipam'])
    def test_wave4_permissions_follow_module_switches(self):
        self.assertTrue(features.permission_enabled('netops.cmdb.view'))
        self.assertTrue(features.permission_enabled('netops.ipam.manage'))
        self.assertTrue(features.permission_enabled('netops.reconcile.operate'))
        self.assertTrue(features.permission_enabled('netops.locate.view'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave4_permissions_hidden_without_modules(self):
        self.assertFalse(features.permission_enabled('netops.cmdb.view'))
        self.assertFalse(features.permission_enabled('netops.ipam.view'))
        self.assertFalse(features.permission_enabled('netops.reconcile.view'))
        self.assertFalse(features.permission_enabled('netops.locate.view'))
        self.assertTrue(features.permission_enabled('netops.view'))


class SubnetPermissionTests(SimpleTestCase):
    def _permission_codes(self, method):
        view = SubnetViewSet()
        view.action = 'addresses'
        view.request = APIRequestFactory().generic(method, '/api/netops/ipam-subnets/p1/addresses/')
        permissions = view.get_permissions()
        return permissions[-1].required_permissions

    def test_get_addresses_requires_only_view(self):
        self.assertEqual(self._permission_codes('GET'), ('netops.ipam.view',))

    def test_post_addresses_requires_manage(self):
        self.assertEqual(self._permission_codes('POST'), ('netops.ipam.manage',))


class PayloadHelperTests(SimpleTestCase):
    def test_payload_fields_drops_unlisted_keys(self):
        payload = services.payload_fields(
            {'site_name': '上海机房', 'id': 'site-1', 'status': 'active'},
            services.SITE_FIELDS,
        )
        self.assertEqual(payload, {'site_name': '上海机房', 'status': 'active'})

    def test_int_param_clamps_and_falls_back(self):
        self.assertEqual(services.int_param('0', 20), 1)
        self.assertEqual(services.int_param('500', 20, maximum=200), 200)
        self.assertEqual(services.int_param('abc', 20), 20)
        self.assertEqual(services.int_param('0', 0, minimum=0), 0)

    def test_as_bool_accepts_common_truthy_values(self):
        self.assertTrue(services.as_bool('true'))
        self.assertTrue(services.as_bool('1'))
        self.assertFalse(services.as_bool('0'))
        self.assertFalse(services.as_bool(None))
        self.assertTrue(services.as_bool(None, default=True))


class AddressSpacePayloadTests(SimpleTestCase):
    def test_id_list_rejects_duplicates(self):
        with self.assertRaisesRegex(Exception, '重复'):
            _id_list({'prefix_ids': ['p1', 'p1']}, 'prefix_ids')

    def test_id_list_requires_values_when_requested(self):
        with self.assertRaisesRegex(Exception, '不能为空'):
            _id_list({'candidate_ids': []}, 'candidate_ids', required=True)

    def test_space_overrides_rejects_incomplete_pairs(self):
        with self.assertRaisesRegex(Exception, '覆盖'):
            _space_overrides({'address_space_overrides': {'c1': ''}})

    def test_revision_value_rejects_non_positive(self):
        with self.assertRaisesRegex(Exception, '大于等于 1'):
            _revision_value(0)
        self.assertEqual(_revision_value('3'), 3)


class ReconciliationRuleTests(SimpleTestCase):
    def _finding(self, **overrides):
        finding = {
            'finding_type': 'undocumented_endpoint',
            'target_type': 'ip_address',
            'target_id': '10.0.0.10',
            'site_id': 'site-1',
            'tenant_id': 'tenant-default',
        }
        finding.update(overrides)
        return finding

    def test_rule_matches_exact_signature(self):
        rule = {
            'status': 'active', 'finding_type': 'undocumented_endpoint',
            'target_type': 'ip_address', 'target_id': '10.0.0.10',
            'site_id': 'site-1', 'tenant_id': 'tenant-default',
        }
        self.assertTrue(reconciliation_ops_service._rule_matches(self._finding(), rule))

    def test_rule_rejects_disabled_or_other_target(self):
        rule = {
            'status': 'disabled', 'finding_type': 'undocumented_endpoint',
            'target_type': 'ip_address', 'target_id': '10.0.0.10',
        }
        self.assertFalse(reconciliation_ops_service._rule_matches(self._finding(), rule))
        rule['status'] = 'active'
        self.assertFalse(reconciliation_ops_service._rule_matches(
            self._finding(target_id='10.0.0.11'), rule,
        ))

    def test_rule_wildcards_empty_scope_fields(self):
        rule = {'status': 'active', 'finding_type': 'stale_ip_address'}
        self.assertTrue(reconciliation_ops_service._rule_matches(
            self._finding(finding_type='stale_ip_address'), rule,
        ))

    def test_page_size_is_capped(self):
        self.assertEqual(
            reconciliation_ops_service._page_params(1, 9999)[1],
            reconciliation_ops_service.MAX_PAGE_SIZE,
        )
        self.assertEqual(
            locator_ops_service._page_params(0, 0),
            (1, 1),
        )


class TimeoutTranslationTests(SimpleTestCase):
    def test_timeout_error_maps_to_504(self):
        translated = translate_engine_exception(TimeoutError('查询超时'))
        self.assertIsInstance(translated, NetopsTimeout)
        self.assertEqual(translated.status_code, 504)
        self.assertIn('查询超时', str(translated.detail))


class CmdbMappingTests(SimpleTestCase):
    class CIType:
        code = 'SWITCH'
        name = '交换机'

    def _ci(self, pk=1, name='core-sw01', **attributes):
        from types import SimpleNamespace

        return SimpleNamespace(
            pk=pk, name=name, attributes=attributes,
            status='active', ci_type=self.CIType(),
        )

    def _identity(self, ci_id, hostname='', ip='', serial=''):
        return {
            'cmdb_ci_id': str(ci_id),
            'cmdb_ci_name': f'ci-{ci_id}',
            'cmdb_ci_type': 'SWITCH',
            'hostname': hostname,
            'ip_address': ip,
            'serial_number': serial,
        }

    def test_extract_identity_reads_attributes(self):
        identity = cmdb_mapping_service.extract_identity(self._ci(
            name='核心交换机', host_name='core-sw01', private_ip='10.0.0.1',
            serial_number='SN1234', vendor='H3C', model='S5560',
            idc='上海机房',
        ))
        self.assertEqual(identity['cmdb_ci_id'], '1')
        self.assertEqual(identity['cmdb_ci_type'], 'SWITCH')
        self.assertEqual(identity['hostname'], 'core-sw01')
        self.assertEqual(identity['ip_address'], '10.0.0.1')
        self.assertEqual(identity['serial_number'], 'SN1234')
        self.assertEqual(identity['vendor'], 'H3C')
        self.assertEqual(identity['site'], '上海机房')

    def test_normalize_ip_accepts_url_and_host_port(self):
        self.assertEqual(
            cmdb_mapping_service.normalize_ip('https://10.0.0.5:8443/mgmt'),
            '10.0.0.5',
        )
        self.assertEqual(cmdb_mapping_service.normalize_ip('10.0.0.6:22'), '10.0.0.6')
        self.assertEqual(cmdb_mapping_service.normalize_ip('not-an-ip'), '')

    def test_plan_links_creates_and_reports_orphans(self):
        devices = [
            {'id': 'dev-1', 'hostname': 'sw01', 'ip_address': '10.0.0.1',
             'sn': 'SN1234', 'serial_number': ''},
            {'id': 'dev-2', 'hostname': 'orphan-sw', 'ip_address': '10.0.0.9',
             'sn': '', 'serial_number': ''},
        ]
        identities = [
            self._identity(1, hostname='SW01'),
            self._identity(2, hostname='new-sw', ip='10.0.0.2'),
            self._identity(3, hostname='unknown-sw', ip='10.0.0.3'),
        ]
        plan = cmdb_mapping_service.build_plan(
            identities, devices, [], create_missing=True,
        )
        actions = [item['action'] for item in plan['items']]
        self.assertEqual(actions, ['link', 'create', 'create'])
        self.assertEqual(plan['items'][0]['device_id'], 'dev-1')
        self.assertEqual(plan['items'][0]['match_method'], 'hostname')
        self.assertEqual(plan['summary']['orphan_total'], 1)
        self.assertEqual(plan['orphans'][0]['id'], 'dev-2')

    def test_plan_marks_unmatched_without_create_flag(self):
        identities = [self._identity(1, hostname='new-sw', ip='10.0.0.2')]
        plan = cmdb_mapping_service.build_plan(
            identities, [], [], create_missing=False,
        )
        self.assertEqual(plan['items'][0]['action'], 'unmatched')

    def test_plan_conflicts_on_multiple_devices_and_claims(self):
        devices = [
            {'id': 'dev-1', 'hostname': 'sw01', 'ip_address': '10.0.0.1'},
            {'id': 'dev-2', 'hostname': 'sw01', 'ip_address': '10.0.0.2'},
            {'id': 'dev-3', 'hostname': 'edge01', 'ip_address': '10.0.0.3'},
        ]
        identities = [
            self._identity(1, hostname='sw01'),
            self._identity(2, ip='10.0.0.3'),
            self._identity(3, ip='10.0.0.3'),
        ]
        plan = cmdb_mapping_service.build_plan(
            identities, devices, [], create_missing=False,
        )
        self.assertEqual(plan['items'][0]['action'], 'conflict')
        self.assertEqual(
            sorted(plan['items'][0]['candidates']), ['dev-1', 'dev-2'],
        )
        self.assertEqual(plan['items'][1]['action'], 'link')
        self.assertEqual(plan['items'][1]['device_id'], 'dev-3')
        self.assertEqual(plan['items'][2]['action'], 'conflict')
        self.assertIn('多条台账', plan['items'][2]['reason'])

    def test_plan_skips_existing_mapping(self):
        devices = [{'id': 'dev-1', 'hostname': 'sw01', 'ip_address': '10.0.0.1'}]
        mappings = [{
            'cmdb_ci_id': '1', 'nexora_device_id': 'dev-1',
            'match_method': 'hostname',
        }]
        plan = cmdb_mapping_service.build_plan(
            [self._identity(1, hostname='renamed-sw')], devices, mappings,
            create_missing=False,
        )
        self.assertEqual(plan['items'][0]['action'], 'skip')
        self.assertEqual(plan['items'][0]['device_id'], 'dev-1')
        self.assertEqual(plan['summary']['skip'], 1)

    def test_plan_rejects_device_mapped_to_other_ledger(self):
        devices = [{'id': 'dev-1', 'hostname': 'sw01', 'ip_address': '10.0.0.1'}]
        mappings = [{
            'cmdb_ci_id': '99', 'nexora_device_id': 'dev-1',
            'match_method': 'hostname',
        }]
        plan = cmdb_mapping_service.build_plan(
            [self._identity(1, ip='10.0.0.1')], devices, mappings,
            create_missing=False,
        )
        self.assertEqual(plan['items'][0]['action'], 'conflict')
        self.assertIn('其他台账', plan['items'][0]['reason'])


class LocatorBoundedQueryTests(SimpleTestCase):
    class Conn:
        def __init__(self):
            self.calls = []

        def execute(self, sql, params=()):
            self.calls.append(sql)

    def test_bounded_query_sets_statement_timeout(self):
        conn = self.Conn()
        self.assertEqual(
            locator_ops_service._run_bounded(conn, lambda: 'ok'), 'ok',
        )
        self.assertEqual(
            conn.calls,
            [f'SET LOCAL statement_timeout = {locator_ops_service.STATEMENT_TIMEOUT_MS}'],
        )

    def test_statement_cancel_maps_to_timeout(self):
        class Cancelled(Exception):
            pgcode = '57014'

        def _raise():
            raise Cancelled('canceling statement due to statement timeout')

        with self.assertRaisesRegex(TimeoutError, '查询超时'):
            locator_ops_service._run_bounded(self.Conn(), _raise)

    def test_other_errors_are_not_swallowed(self):
        def _raise():
            raise RuntimeError('boom')

        with self.assertRaisesRegex(RuntimeError, 'boom'):
            locator_ops_service._run_bounded(self.Conn(), _raise)


class RackBatchTests(SimpleTestCase):
    def test_normalize_requires_items(self):
        with self.assertRaisesRegex(ValueError, '非空数组'):
            rack_ops_service.normalize_batch_items({'items': []})

    def test_normalize_rejects_unknown_action(self):
        with self.assertRaisesRegex(ValueError, '不支持'):
            rack_ops_service.normalize_batch_items({'items': [{'action': 'drop'}]})

    def test_normalize_keeps_whitelisted_fields(self):
        items = rack_ops_service.normalize_batch_items({
            'items': [{'action': 'install', 'name': 'sw1', 'rack_id': 'r1',
                       'device_type_id': 't1', 'start_u': 10, 'unknown': 'x'}],
        })
        self.assertEqual(items[0]['_index'], 1)
        self.assertEqual(items[0]['name'], 'sw1')
        self.assertNotIn('unknown', items[0])

    def test_same_placement_is_idempotent(self):
        existing = {'rack_id': 'r1', 'device_type_id': 't1', 'start_u': 10,
                    'position': 'front', 'mount_kind': 'u_mount', 'height_u': 2,
                    'name': 'sw1'}
        self.assertTrue(rack_ops_service._same_placement(
            existing, {'rack_id': 'r1', 'start_u': 10, 'position': 'front'},
        ))
        self.assertFalse(rack_ops_service._same_placement(
            existing, {'rack_id': 'r1', 'start_u': 12},
        ))


class RackHallLayoutTests(SimpleTestCase):
    def test_hall_requires_cmdb_view(self):
        from netops.network.views import RackViewSet

        self.assertEqual(RackViewSet.rbac_permissions['hall'], 'netops.cmdb.view')

    def test_parse_rack_ids_trims_and_dedupes(self):
        self.assertEqual(
            rack_ops_service.parse_rack_ids(' r1, r2 ,r1,'),
            ['r1', 'r2'],
        )
        self.assertEqual(rack_ops_service.parse_rack_ids(''), [])

    def test_parse_rack_ids_caps_hall_size(self):
        raw = ','.join(f'r{index}' for index in range(rack_ops_service.HALL_MAX_RACKS + 1))
        with self.assertRaisesRegex(ValueError, '最多加载'):
            rack_ops_service.parse_rack_ids(raw)

    def test_explicit_ids_skip_summary_query(self):
        racks = {'r1': {'id': 'r1', 'name': 'R1', 'total_u': 42},
                 'r2': {'id': 'r2', 'name': 'R2', 'total_u': 42}}
        layouts = []
        with patch.object(rack_ops_service.rack_service, 'get_rack', side_effect=lambda conn, rid: racks[rid]), \
                patch.object(rack_ops_service.rack_service, 'get_rack_layout',
                             side_effect=lambda conn, rid, **kwargs: layouts.append((rid, kwargs)) or {'id': rid}), \
                patch.object(rack_ops_service.rack_service, 'list_rack_summaries',
                             side_effect=AssertionError('must not query summaries')):
            payload = rack_ops_service.hall_layout(object(), rack_ids='r2,r1')
        self.assertEqual(payload['total'], 2)
        self.assertFalse(payload['truncated'])
        self.assertEqual([rid for rid, _ in layouts], ['r2', 'r1'])
        self.assertFalse(layouts[0][1]['include_ports'])
        self.assertEqual(layouts[0][1]['rack']['id'], 'r2')

    def test_missing_explicit_rack_returns_lookup_error(self):
        with patch.object(rack_ops_service.rack_service, 'get_rack',
                          side_effect=ValueError('Rack not found: missing')):
            with self.assertRaisesRegex(LookupError, 'missing'):
                rack_ops_service.hall_layout(object(), rack_ids='missing')

    def test_summary_query_honors_filters_and_truncation(self):
        captured = {}

        def summaries(conn, **kwargs):
            captured.update(kwargs)
            return {'items': [{'id': 'r1', 'total_u': 42}], 'total': 5}

        with patch.object(rack_ops_service.rack_service, 'list_rack_summaries',
                          side_effect=summaries), \
                patch.object(rack_ops_service.rack_service, 'get_rack_layout',
                             return_value={'id': 'r1', 'devices': []}):
            payload = rack_ops_service.hall_layout(
                object(), site_id='site-1', room='A', q='core',
            )
        self.assertEqual(captured['page_size'], rack_ops_service.HALL_MAX_RACKS)
        self.assertEqual(captured['site_id'], 'site-1')
        self.assertEqual(captured['room'], 'A')
        self.assertEqual(captured['keyword'], 'core')
        self.assertTrue(payload['truncated'])
        self.assertEqual(payload['total'], 5)


class RackOpsRouteTests(SimpleTestCase):
    def test_hall_route_is_reversible(self):
        url = reverse('netops-cmdb-rack-hall')
        self.assertEqual(url, '/api/netops/cmdb-racks/hall/')
    def test_batch_route_is_reversible(self):
        url = reverse('netops-cmdb-rack-device-batch')
        self.assertEqual(url, '/api/netops/cmdb-rack-devices/batch/')

    def test_ports_route_is_reversible(self):
        url = reverse('netops-cmdb-rack-device-ports', kwargs={'pk': 'rd-1'})
        self.assertEqual(url, '/api/netops/cmdb-rack-devices/rd-1/ports/')

    def test_odf_ports_route_is_reversible(self):
        url = reverse('netops-cmdb-odf-ports', kwargs={'pk': 'frame-1'})
        self.assertEqual(url, '/api/netops/cmdb-odf/frame-1/ports/')


class FakeCursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class PrefixDetailTests(SimpleTestCase):
    class Conn:
        def __init__(self, row):
            self.row = row
            self.sql = ''
            self.params = ()

        def execute(self, sql, params=()):
            self.sql = sql
            self.params = params
            return FakeCursor(self.row)

    def test_prefix_detail_returns_none_when_missing(self):
        self.assertIsNone(services.get_prefix_detail(self.Conn(None), 'prefix-1'))

    def test_prefix_detail_returns_row_dict(self):
        conn = self.Conn({'id': 'prefix-1', 'prefix': '10.0.0.0/24'})
        result = services.get_prefix_detail(conn, 'prefix-1')
        self.assertEqual(result['prefix'], '10.0.0.0/24')
        self.assertIn('FROM prefixes', conn.sql)
        self.assertEqual(conn.params, ('prefix-1',))


class AuditContextTests(SimpleTestCase):
    class User:
        username = 'tester001'

    def test_audit_context_carries_actor(self):
        context = services.audit_context(self.User())
        self.assertEqual(context['actor_id'], 'tester001')
        self.assertEqual(context['source'], 'sxdevops')

class _TrayCursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _TrayConn:
    def __init__(self, row=None):
        self.row = row
        self.sql = ''

    def execute(self, sql, params=()):
        self.sql = ' '.join(sql.split())
        return _TrayCursor(self.row)


class OdfTrayOpsTests(SimpleTestCase):
    def test_route_is_reversible(self):
        url = reverse(
            'netops-cmdb-odf-trays',
            kwargs={'pk': 'frame-1', 'tray_id': 'tray-1'},
        )
        self.assertEqual(url, '/api/netops/cmdb-odf/frame-1/trays/tray-1/')

    def test_action_requires_cmdb_manage(self):
        from netops.network.views import OdfViewSet

        self.assertEqual(
            OdfViewSet.rbac_permissions['trays'], 'netops.cmdb.manage',
        )

    def test_payload_filters_unknown_fields_and_trims(self):
        from netops.network import odf_ops

        payload = odf_ops._payload({
            'label': '  1 盘 ', 'status': 'active', 'ignored': 'x',
        })
        self.assertEqual(payload, {'label': '1 盘', 'status': 'active'})

    def test_payload_rejects_invalid_values(self):
        from netops.network import odf_ops

        with self.assertRaisesMessage(ValueError, '没有可更新'):
            odf_ops._payload({})
        with self.assertRaisesMessage(ValueError, 'fiber_mode'):
            odf_ops._payload({'fiber_mode': 'OS1'})
        with self.assertRaisesMessage(ValueError, 'connector_type'):
            odf_ops._payload({'connector_type': 'RJ45'})
        with self.assertRaisesMessage(ValueError, 'status'):
            odf_ops._payload({'status': 'unknown'})
        with self.assertRaisesMessage(ValueError, '80'):
            odf_ops._payload({'label': 'x' * 81})
        with self.assertRaisesMessage(ValueError, '500'):
            odf_ops._payload({'remarks': 'x' * 501})

    def test_tray_must_exist_and_belong_to_frame(self):
        from netops.network import odf_ops

        with self.assertRaises(LookupError):
            odf_ops.update_tray(_TrayConn(None), 'frame-1', 'tray-1', {'label': 'x'})
        with self.assertRaises(LookupError):
            odf_ops.update_tray(
                _TrayConn({'id': 'tray-1', 'frame_id': 'frame-2'}),
                'frame-1', 'tray-1', {'label': 'x'},
            )

    def test_update_delegates_to_engine_with_clean_payload(self):
        from unittest.mock import patch

        from netops.network import odf_ops

        conn = _TrayConn({'id': 'tray-1', 'frame_id': 'frame-1'})
        with patch(
            'netops.engine.services.odf_service.update_odf_tray',
            return_value={'id': 'tray-1', 'label': 'A 盘'},
        ) as update:
            result = odf_ops.update_tray(
                conn, 'frame-1', 'tray-1',
                {'label': ' A 盘 ', 'fiber_mode': 'OM4', 'remarks': ''},
            )
        update.assert_called_once_with(
            conn, 'tray-1', label='A 盘', fiber_mode='OM4', remarks='',
        )
        self.assertEqual(result['label'], 'A 盘')
        self.assertIn('FROM odf_trays WHERE id = ?', conn.sql)


class RouteTargetPermissionTests(SimpleTestCase):
    def test_vrf_targets_write_requires_manage(self):
        from netops.network.views import RouteTargetViewSet
        self.assertEqual(RouteTargetViewSet.required_permissions, ('netops.ipam.view',))
        self.assertEqual(RouteTargetViewSet.required_write_permissions, ('netops.ipam.manage',))
        self.assertNotIn('vrf_targets', RouteTargetViewSet.rbac_permissions)
