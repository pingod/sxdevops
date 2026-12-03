"""机架视觉资产目录与解析接口的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import rack_asset_ops
from netops.network.views import RackAssetCatalogView, RackAssetResolveView


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _registry_entry(**overrides):
    entry = {
        'asset_key': 'h3c_s6800_family',
        'vendor': 'h3c',
        'family': 'S6800',
        'exact_models': ['S6800-54QF', 'S6800-32Q'],
        'device_type': 'switch',
        'deployment_domain': '数据中心',
        'height_u': 1,
        'width_mm': 440.0,
        'depth_mm': 460.0,
        'height_mm': 43.6,
        'dimension_status': 'verified_official',
        'status': 'approved',
        'render_strategy': 'glb',
        'glb_path': 'assets/build/glb/h3c_s6800_family.glb',
        'public_path': '/assets/3d/h3c_s6800_family.glb',
        'source_blend': 'assets/source/blender/h3c_s6800_family.blend',
        'source_refs': ['https://example.invalid/catalog'],
        'available': False,
    }
    entry.update(overrides)
    return entry


def _resolve_payload(**overrides):
    payload = {
        'asset_key': 'h3c_s6800_family',
        'vendor': 'h3c',
        'family': 'S6800',
        'device_type': 'switch',
        'height_u': 1,
        'glb_path': 'assets/build/glb/h3c_s6800_family.glb',
        'asset_url': '/assets/3d/h3c_s6800_family.glb',
        'thumbnail_path': None,
        'status': 'approved',
        'available': False,
        'render_strategy': 'procedural',
        'resolution_level': 'family',
        'fidelity': 'family',
        'fallback_reason': '',
        'requested_vendor': 'h3c',
        'requested_model': 's6800-54qf',
    }
    payload.update(overrides)
    return payload


class RackAssetRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-rack-asset-catalog'),
            '/api/netops/rack-assets/catalog/',
        )
        self.assertEqual(
            reverse('netops-rack-asset-resolve'),
            '/api/netops/rack-assets/resolve/',
        )

    def test_views_declare_module_and_read_permission(self):
        for view in (RackAssetCatalogView, RackAssetResolveView):
            self.assertEqual(view.netops_module, 'cmdb')
            self.assertEqual(view.required_permissions, ('netops.cmdb.view',))
            self.assertFalse(hasattr(view, 'post'))
            self.assertFalse(hasattr(view, 'patch'))
            self.assertFalse(hasattr(view, 'delete'))


class RackAssetCatalogTests(SimpleTestCase):
    def test_default_filters_are_empty(self):
        self.assertEqual(
            rack_asset_ops.normalize_catalog_params({}),
            {'vendor': '', 'device_type': '', 'status': ''},
        )

    def test_status_is_whitelisted(self):
        with self.assertRaises(ValidationError):
            rack_asset_ops.normalize_catalog_params({'status': 'published'})

    def test_overlong_vendor_is_rejected(self):
        with self.assertRaises(ValidationError):
            rack_asset_ops.normalize_catalog_params({'vendor': 'v' * 65})

    def test_catalog_projects_whitelist_and_summary(self):
        entries = [
            _registry_entry(),
            _registry_entry(
                asset_key='generic_switch_1u',
                vendor='generic',
                family='switch_1u',
                exact_models=[],
                status='draft',
            ),
        ]
        with mock.patch(
            'netops.engine.services.rack_asset_resolver.list_catalog',
            return_value=entries,
        ) as engine_call:
            payload = rack_asset_ops.list_catalog(
                {'vendor': 'h3c', 'device_type': 'switch', 'status': 'approved'},
            )
        engine_call.assert_called_once_with(
            vendor='h3c', device_type='switch', status='approved',
        )
        self.assertEqual(payload['total'], 2)
        self.assertTrue(payload['read_only'])
        self.assertEqual(payload['catalog_source'], 'assets/catalog/asset_registry.json')
        first = payload['items'][0]
        self.assertEqual(first['asset_key'], 'h3c_s6800_family')
        self.assertEqual(first['model_count'], 2)
        self.assertFalse(first['models_truncated'])
        self.assertEqual(first['status_label'], '已发布')
        self.assertNotIn('glb_path', first)
        self.assertNotIn('source_blend', first)
        self.assertNotIn('source_refs', first)
        self.assertNotIn('public_path', first)
        summary = payload['summary']
        self.assertEqual(summary['total'], 2)
        self.assertEqual(summary['available'], 0)
        self.assertEqual(summary['by_status'], {'approved': 1, 'draft': 1})
        self.assertEqual(summary['vendors'], ['generic', 'h3c'])

    def test_catalog_truncates_exact_models(self):
        entry = _registry_entry(
            exact_models=[f'MODEL-{index}' for index in range(40)],
        )
        with mock.patch(
            'netops.engine.services.rack_asset_resolver.list_catalog',
            return_value=[entry],
        ):
            payload = rack_asset_ops.list_catalog({})
        item = payload['items'][0]
        self.assertEqual(len(item['exact_models']), rack_asset_ops.MAX_EXACT_MODELS)
        self.assertEqual(item['model_count'], 40)
        self.assertTrue(item['models_truncated'])

    def test_catalog_view_returns_payload(self):
        payload = {'items': [], 'total': 0}
        with mock.patch.object(
            rack_asset_ops, 'list_catalog', return_value=payload,
        ) as helper:
            response = RackAssetCatalogView().get(_request({'vendor': 'h3c'}))
        self.assertEqual(response.data, payload)
        helper.assert_called_once()


class RackAssetResolveTests(SimpleTestCase):
    def test_device_type_defaults_to_other(self):
        self.assertEqual(
            rack_asset_ops.normalize_resolve_params({}),
            {
                'vendor': '',
                'model': '',
                'device_type': 'other',
                'height_u': None,
                'model_key': '',
            },
        )

    def test_height_u_must_be_integer_in_range(self):
        for value in ('abc', '0', '61', '1.5'):
            with self.assertRaises(ValidationError):
                rack_asset_ops.normalize_resolve_params({'height_u': value})

    def test_overlong_model_is_rejected(self):
        with self.assertRaises(ValidationError):
            rack_asset_ops.normalize_resolve_params({'model': 'm' * 129})

    def test_resolve_projects_whitelist(self):
        with mock.patch(
            'netops.engine.services.rack_asset_resolver.resolve_asset',
            return_value=_resolve_payload(),
        ) as engine_call:
            payload = rack_asset_ops.resolve_asset({
                'vendor': 'h3c',
                'model': 'S6800-54QF',
                'device_type': 'switch',
                'height_u': '1',
            })
        engine_call.assert_called_once_with(
            vendor='h3c',
            model='S6800-54QF',
            device_type='switch',
            height_u=1,
            model_key='',
        )
        self.assertEqual(payload['asset_key'], 'h3c_s6800_family')
        self.assertEqual(payload['fidelity_label'], '同系列')
        self.assertEqual(payload['status_label'], '已发布')
        self.assertTrue(payload['read_only'])
        self.assertEqual(payload['request']['height_u'], 1)
        for forbidden in ('glb_path', 'thumbnail_path'):
            self.assertNotIn(forbidden, payload)

    def test_resolve_view_returns_payload(self):
        payload = {'asset_key': 'generic_device_unknown'}
        with mock.patch.object(
            rack_asset_ops, 'resolve_asset', return_value=payload,
        ) as helper:
            response = RackAssetResolveView().get(_request({'vendor': 'h3c'}))
        self.assertEqual(response.data, payload)
        helper.assert_called_once()

    def test_resolve_view_rejects_bad_height(self):
        with self.assertRaises(ValidationError):
            RackAssetResolveView().get(_request({'height_u': '99'}))
