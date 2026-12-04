"""知识库元数据厂商/平台选项的单元测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.knowledge import services
from netops.knowledge.views import KnowledgeOverviewViewSet


class _Engine:
    def __init__(self, payload):
        self.payload = payload

    def list_asset_vendor_platform_options(self):
        return self.payload


def _request():
    return SimpleNamespace(
        method='GET', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class AssetOptionServiceTests(SimpleTestCase):
    def test_normalizes_blank_duplicate_and_invalid_counts(self):
        payload = {
            'source': 'physical_assets',
            'asset_count': 999,
            'vendors': [
                {
                    'value': ' Huawei ',
                    'platforms': [
                        {'value': 'VRP', 'asset_count': '3'},
                        {'value': 'VRP', 'asset_count': 99},
                        {'value': '', 'asset_count': 4},
                        {'label': 'CloudEngine', 'asset_count': 'n/a'},
                    ],
                },
                {'value': '', 'platforms': [{'value': 'ignored'}]},
                'not-a-dict',
            ],
        }
        with mock.patch.object(services, '_service', return_value=_Engine(payload)):
            result = services.list_asset_options()
        self.assertEqual(result['source'], 'physical_assets')
        self.assertEqual(result['asset_count'], 3)
        self.assertEqual(
            result['vendors'],
            [
                {
                    'value': 'Huawei',
                    'label': 'Huawei',
                    'platforms': [
                        {'value': 'VRP', 'label': 'VRP', 'asset_count': 3},
                        {'value': 'CloudEngine', 'label': 'CloudEngine', 'asset_count': 0},
                    ],
                },
            ],
        )

    def test_caps_vendors_and_platforms(self):
        payload = {
            'vendors': [
                {
                    'value': f'v{index}',
                    'platforms': [
                        {'value': f'p{item}', 'asset_count': 1}
                        for item in range(services.MAX_OPTION_PLATFORMS + 5)
                    ],
                }
                for index in range(services.MAX_OPTION_VENDORS + 5)
            ],
        }
        with mock.patch.object(services, '_service', return_value=_Engine(payload)):
            result = services.list_asset_options()
        self.assertEqual(len(result['vendors']), services.MAX_OPTION_VENDORS)
        self.assertEqual(
            len(result['vendors'][0]['platforms']), services.MAX_OPTION_PLATFORMS,
        )

    def test_empty_payload_is_normalized(self):
        with mock.patch.object(services, '_service', return_value=_Engine(None)):
            result = services.list_asset_options()
        self.assertEqual(
            result,
            {'source': 'physical_assets', 'asset_count': 0, 'vendors': []},
        )

    def test_engine_error_propagates(self):
        with mock.patch.object(
            services, '_service',
            return_value=SimpleNamespace(
                list_asset_vendor_platform_options=mock.Mock(
                    side_effect=RuntimeError('boom'),
                ),
            ),
        ):
            with self.assertRaises(RuntimeError):
                services.list_asset_options()


class AssetOptionViewTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-knowledge-options'),
            '/api/netops/knowledge/options/',
        )

    def test_requires_knowledge_view(self):
        self.assertEqual(
            KnowledgeOverviewViewSet.rbac_permissions['options'],
            'netops.knowledge.view',
        )

    def test_returns_option_payload(self):
        payload = {
            'source': 'physical_assets',
            'asset_count': 2,
            'vendors': [
                {
                    'value': 'Huawei',
                    'label': 'Huawei',
                    'platforms': [
                        {'value': 'VRP', 'label': 'VRP', 'asset_count': 2},
                    ],
                },
            ],
        }
        request = _request()
        with mock.patch.object(
            services, 'list_asset_options', return_value=payload,
        ) as options:
            view = KnowledgeOverviewViewSet()
            view.request = request
            response = view.options(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        options.assert_called_once_with()

    def test_engine_failure_maps_to_502(self):
        request = _request()
        with mock.patch.object(
            services, 'list_asset_options', side_effect=RuntimeError('boom'),
        ):
            view = KnowledgeOverviewViewSet()
            view.request = request
            with self.assertRaises(NetopsEngineError):
                view.options(request)
