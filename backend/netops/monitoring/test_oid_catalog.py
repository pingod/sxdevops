"""SNMP 内置指标目录浏览的单元测试（不访问数据库与外部服务）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services import monitoring_oid_catalog
from netops.monitoring import oid_catalog_ops, telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, modules=None, variants=None):
        self.modules = list(modules or [])
        self.variants = list(variants or [])

    def execute(self, sql, params=()):
        text = str(sql)
        if 'snmp_module_variants' in text:
            return _Result(self.variants)
        if 'snmp_modules' in text:
            return _Result(self.modules)
        raise AssertionError(f'unexpected SQL: {text}')

    def commit(self):
        return None


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _module_keys(payload):
    return [item['module_key'] for item in payload['items']]


class OidCatalogListTests(SimpleTestCase):
    def test_lists_builtin_catalog_with_summary(self):
        payload = oid_catalog_ops.list_catalog(_Conn())
        self.assertEqual(payload['total'], len(monitoring_oid_catalog.BUILTIN_OID_CATALOG))
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], oid_catalog_ops.DEFAULT_PAGE_SIZE)
        self.assertEqual(
            payload['catalog_version'], monitoring_oid_catalog.OID_CATALOG_VERSION,
        )
        summary = payload['summary']
        self.assertEqual(summary['module_count'], len(monitoring_oid_catalog.BUILTIN_OID_CATALOG))
        self.assertGreater(summary['variant_count'], 0)
        self.assertGreater(summary['metric_count'], 0)
        self.assertGreaterEqual(summary['vendor_count'], 5)
        self.assertEqual(summary['imported_module_count'], 0)
        self.assertEqual(summary['imported_variant_count'], 0)
        self.assertIn('cisco', payload['vendors'])
        self.assertIn('hardware', payload['feature_domains'])
        first = payload['items'][0]
        self.assertIn('variant', first)
        self.assertIn('metric_count', first['variant'])
        self.assertFalse(first['local']['imported'])

    def test_search_matches_module_and_metric_names(self):
        by_vendor = oid_catalog_ops.list_catalog(_Conn(), search='CISCO')
        self.assertTrue(by_vendor['items'])
        self.assertTrue(all(item['vendor'] == 'cisco' for item in by_vendor['items']))

        by_metric = oid_catalog_ops.list_catalog(_Conn(), search='ifHCInOctets')
        self.assertIn('generic_ifmib_interface', _module_keys(by_metric))

        by_key = oid_catalog_ops.list_catalog(_Conn(), search='generic_system')
        self.assertEqual(_module_keys(by_key), ['generic_system'])

    def test_filters_by_vendor_and_feature_domain(self):
        payload = oid_catalog_ops.list_catalog(
            _Conn(), vendor='H3C', feature_domain='hardware',
        )
        self.assertTrue(payload['items'])
        for item in payload['items']:
            self.assertEqual(item['vendor'], 'h3c')
            self.assertEqual(item['feature_domain'], 'hardware')

    def test_marks_imported_modules_and_variants(self):
        conn = _Conn(
            modules=[{'module_key': 'cisco_common', 'enabled': 1}],
            variants=[{
                'variant_key': 'cisco_common_std', 'enabled': 1,
                'status': 'PUBLISHED',
            }],
        )
        payload = oid_catalog_ops.list_catalog(conn, search='cisco_common')
        self.assertEqual(len(payload['items']), 1)
        local = payload['items'][0]['local']
        self.assertTrue(local['module_exists'])
        self.assertTrue(local['module_enabled'])
        self.assertTrue(local['variant_exists'])
        self.assertTrue(local['variant_enabled'])
        self.assertEqual(local['variant_status'], 'PUBLISHED')
        self.assertEqual(payload['summary']['imported_module_count'], 1)
        self.assertEqual(payload['summary']['imported_variant_count'], 1)
        self.assertEqual(payload['summary']['local_module_count'], 1)
        self.assertEqual(payload['summary']['local_variant_count'], 1)

    def test_local_state_filter(self):
        conn = _Conn(
            modules=[{'module_key': 'h3c_common', 'enabled': 1}],
            variants=[{'variant_key': 'h3c_common_std', 'enabled': 0, 'status': 'DRAFT'}],
        )
        imported = oid_catalog_ops.list_catalog(conn, local_state='imported')
        self.assertEqual(_module_keys(imported), ['h3c_common'])
        self.assertFalse(imported['items'][0]['local']['variant_enabled'])

        missing = oid_catalog_ops.list_catalog(conn, local_state='missing')
        self.assertTrue(missing['items'])
        self.assertTrue(all('h3c_common' != item['module_key'] for item in missing['items']))

    def test_rejects_unknown_local_state(self):
        with self.assertRaisesMessage(ValueError, 'local_state 仅支持 imported 或 missing'):
            oid_catalog_ops.list_catalog(_Conn(), local_state='unknown')

    def test_pagination_and_page_parameter_fallbacks(self):
        total = len(monitoring_oid_catalog.BUILTIN_OID_CATALOG)
        payload = oid_catalog_ops.list_catalog(_Conn(), page=2, page_size=2)
        self.assertEqual(len(payload['items']), 2)
        self.assertEqual(payload['total'], total)
        self.assertEqual(payload['page'], 2)

        fallback = oid_catalog_ops.list_catalog(
            _Conn(), page='x', page_size=100000,
        )
        self.assertEqual(fallback['page'], 1)
        self.assertEqual(fallback['page_size'], oid_catalog_ops.MAX_PAGE_SIZE)

        negative = oid_catalog_ops.list_catalog(_Conn(), page=0, page_size=-5)
        self.assertEqual(negative['page'], 1)
        self.assertEqual(negative['page_size'], oid_catalog_ops.DEFAULT_PAGE_SIZE)

    def test_empty_page_beyond_total(self):
        payload = oid_catalog_ops.list_catalog(_Conn(), page=99, page_size=20)
        self.assertEqual(payload['items'], [])
        self.assertGreater(payload['total'], 0)


SYNTHETIC_CATALOG = [{
    'id': 'module-test',
    'module_key': 'test_module',
    'display_name': '测试模块',
    'vendor': 'test',
    'cli_platform': 'testos',
    'feature_domain': 'hardware',
    'metric_group': 'hardware',
    'description': '测试用模块',
    'walk_fingerprint': 'test:1.3.6.1.4.1.99999',
    'enabled': True,
    'variant': {
        'variant_key': 'test_variant',
        'display_name': '测试变体',
        'status': 'PUBLISHED',
        'enabled': True,
        'mib_bundle_id': 'test-mib',
        'supported_platforms': ['testos'],
        'supported_models': ['T1'],
        'supported_version_scope': ['v1'],
        'oid_config': {
            'schema_version': '1',
            'mib_sources': ['TEST-MIB'],
            'walk': ['1.3.6.1.4.1.99999.1'],
            'get': ['1.3.6.1.4.1.99999.2.0'],
            'metrics': [
                {
                    'name': 'testGauge',
                    'oid': '1.3.6.1.4.1.99999.3',
                    'type': 'gauge',
                    'help': '测试 gauge',
                    'unit': '%',
                    'indexes': [{'labelname': 'idx', 'type': 'gauge'}],
                    'enum_values': {1: 'up', 2: 'down'},
                },
                {
                    'name': 'testCounter',
                    'oid': '1.3.6.1.4.1.99999.4',
                    'type': 'counter',
                    'help': '测试 counter',
                },
                {
                    'name': 'testString',
                    'oid': '1.3.6.1.4.1.99999.5',
                    'type': 'DisplayString',
                    'help': '测试字符串',
                },
            ],
        },
    },
}]


class OidCatalogDetailTests(SimpleTestCase):
    def test_detail_returns_variant_config_and_metrics(self):
        payload = oid_catalog_ops.get_catalog_entry(_Conn(), 'generic_ifmib_interface')
        self.assertEqual(payload['module_key'], 'generic_ifmib_interface')
        self.assertIn('generic_ifmib_interface_std', payload['variant']['variant_key'])
        self.assertFalse(payload['local']['imported'])
        config = payload['oid_config']
        self.assertTrue(config['walk'])
        self.assertTrue(config['get'])
        self.assertTrue(config['mib_sources'])
        metric_names = [item['name'] for item in config['metrics']]
        self.assertIn('ifHCInOctets', metric_names)
        metric = next(item for item in config['metrics'] if item['name'] == 'ifHCInOctets')
        self.assertEqual(metric['oid'], '1.3.6.1.2.1.31.1.1.1.6')
        self.assertEqual(metric['type'], 'counter')
        self.assertFalse(config['metrics_truncated'])

    def test_detail_marks_local_import(self):
        conn = _Conn(
            modules=[{'module_key': 'cisco_common', 'enabled': 0}],
            variants=[{
                'variant_key': 'cisco_common_std', 'enabled': 0,
                'status': 'TESTED',
            }],
        )
        payload = oid_catalog_ops.get_catalog_entry(conn, 'cisco_common')
        self.assertTrue(payload['local']['module_exists'])
        self.assertFalse(payload['local']['module_enabled'])
        self.assertTrue(payload['local']['variant_exists'])
        self.assertEqual(payload['local']['variant_status'], 'TESTED')

    def test_detail_nests_metric_fields(self):
        with mock.patch.object(oid_catalog_ops, '_catalog', return_value=SYNTHETIC_CATALOG):
            payload = oid_catalog_ops.get_catalog_entry(_Conn(), 'test_module')
        metrics = payload['oid_config']['metrics']
        self.assertEqual(len(metrics), 3)
        gauge = metrics[0]
        self.assertEqual(gauge['unit'], '%')
        self.assertEqual(gauge['indexes'], ['idx'])
        self.assertEqual(gauge['enum_values'], {'1': 'up', '2': 'down'})
        self.assertNotIn('lookup_count', gauge)

    def test_detail_truncates_metrics(self):
        with mock.patch.object(
            oid_catalog_ops, '_catalog', return_value=SYNTHETIC_CATALOG,
        ), mock.patch.object(oid_catalog_ops, 'MAX_METRICS', 2):
            payload = oid_catalog_ops.get_catalog_entry(_Conn(), 'test_module')
        self.assertEqual(len(payload['oid_config']['metrics']), 2)
        self.assertTrue(payload['oid_config']['metrics_truncated'])

    def test_detail_unknown_module(self):
        with self.assertRaisesMessage(LookupError, '内置指标目录中不存在该模块'):
            oid_catalog_ops.get_catalog_entry(_Conn(), 'not-exists')

    def test_detail_requires_module_key(self):
        for value in (None, '', '   '):
            with self.subTest(value=value):
                with self.assertRaisesMessage(ValueError, 'module_key 不能为空'):
                    oid_catalog_ops.get_catalog_entry(_Conn(), value)


class OidCatalogActionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-telemetry-oid-catalog'),
            '/api/netops/telemetry/oid-catalog/',
        )
        self.assertEqual(
            reverse('netops-telemetry-oid-catalog-detail', kwargs={'module_key': 'generic_system'}),
            '/api/netops/telemetry/oid-catalog/generic_system/',
        )

    def test_permissions_use_monitoring_view(self):
        self.assertIn('netops.monitoring.view', TelemetryViewSet.required_permissions)
        self.assertNotIn('oid_catalog', TelemetryViewSet.rbac_permissions)
        self.assertNotIn('oid_catalog_detail', TelemetryViewSet.rbac_permissions)

    def test_list_view_passes_filters_and_pagination(self):
        conn = _Conn()
        request = SimpleNamespace(
            query_params={
                'search': 'cisco',
                'vendor': 'cisco',
                'feature_domain': 'hardware',
                'local_state': 'missing',
                'page': '2',
                'page_size': '5',
            },
            data={},
        )
        payload = {'items': [], 'total': 0}
        with mock.patch.object(
            oid_catalog_ops, 'list_catalog', return_value=payload,
        ) as list_catalog, mock.patch.object(
            telemetry_views, 'engine_connection', return_value=_Context(conn),
        ):
            response = TelemetryViewSet().oid_catalog(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        list_catalog.assert_called_once_with(
            conn,
            search='cisco',
            vendor='cisco',
            feature_domain='hardware',
            local_state='missing',
            page=2,
            page_size=5,
        )

    def test_list_view_tolerates_invalid_pagination(self):
        request = SimpleNamespace(
            query_params={'page': 'x', 'page_size': '999'},
            data={},
        )
        with mock.patch.object(
            oid_catalog_ops, 'list_catalog', return_value={'items': []},
        ) as list_catalog, mock.patch.object(
            telemetry_views, 'engine_connection', return_value=_Context(_Conn()),
        ):
            TelemetryViewSet().oid_catalog(request)
        self.assertEqual(list_catalog.call_args.kwargs['page'], 1)
        self.assertEqual(list_catalog.call_args.kwargs['page_size'], 100)

    def test_detail_view_maps_missing_module_to_404(self):
        request = SimpleNamespace(query_params={}, data={})
        with mock.patch.object(
            oid_catalog_ops, 'get_catalog_entry',
            side_effect=LookupError('内置指标目录中不存在该模块。'),
        ), mock.patch.object(
            telemetry_views, 'engine_connection', return_value=_Context(_Conn()),
        ):
            with self.assertRaises(NotFound):
                TelemetryViewSet().oid_catalog_detail(request, module_key='not-exists')

    def test_detail_view_rejects_empty_key(self):
        request = SimpleNamespace(query_params={}, data={})
        with mock.patch.object(
            telemetry_views, 'engine_connection', return_value=_Context(_Conn()),
        ):
            with self.assertRaises(ValidationError):
                TelemetryViewSet().oid_catalog_detail(request)
