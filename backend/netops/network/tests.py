"""Wave 4 网络 CMDB 与 IPAM 的单元测试（不访问 nexora 数据库）。"""
import os

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIRequestFactory

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.network import rack_ops_service, services
from netops.network.urls import router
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
            'cmdb-device-types', 'cmdb-rack-devices', 'cmdb-odf',
            'ipam-address-spaces', 'ipam-subnets', 'ipam-addresses',
            'ipam-interface-prefixes', 'ipam-inventory', 'reconciliation',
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


class RackOpsRouteTests(SimpleTestCase):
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