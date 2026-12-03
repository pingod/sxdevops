"""配置搜索结果导出的单元测试（不访问数据库）。"""
import io
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import search_service, wave2_views
from netops.config.wave2_views import ConfigSearchViewSet

SEARCH_PAYLOAD = {
    'interpretation': {'search_type': 'TEXT'},
    'scope': 'LATEST_VALID_RUNNING',
    'summary': {'devices': 1, 'matches': 2},
    'results': [{
        'device_id': 'device-1',
        'hostname': 'edge-sw',
        'ip_address': '192.0.2.10',
        'vendor': 'vendor-a',
        'platform': 'vendor-a',
        'site': 'site-1',
        'snapshot_time': '2026-12-03T00:00:00+00:00',
        'total_matches': 2,
        'matches': [
            {
                'line': 12, 'object_type': 'interface', 'object_key': 'Gi0/1',
                'match_reason': '文本命中', 'content': ' description uplink',
            },
            {
                'line': 13, 'object_type': 'line', 'object_key': '',
                'match_reason': '文本命中', 'content': ' ip address 192.0.2.10 255.255.255.0',
            },
        ],
    }],
}


class _Engine:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or SEARCH_PAYLOAD

    def search_configurations(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def _engine(engine):
    return {
        'SEARCH_TYPES': {'AUTO', 'TEXT', 'REGEX'},
        'SEARCH_SCOPES': {'LATEST_VALID_RUNNING', 'HISTORY'},
        'search_configurations': engine.search_configurations,
    }


class ExportServiceTests(SimpleTestCase):
    def _call(self, payload=None, fmt='csv', actor='tester', is_admin=False):
        engine = _Engine()
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ):
            result = search_service.export_search(
                payload if payload is not None else {'query': 'uplink'},
                fmt, actor=actor, is_admin=is_admin,
            )
        return result, engine

    def test_engine_call_is_fixed_to_single_page(self):
        _result, engine = self._call({
            'query': ' uplink ',
            'search_type': 'text',
            'scope': 'history',
            'filters': {'vendors': ['vendor-a']},
            'context_lines': 9,
        })
        call = engine.calls[0]
        self.assertEqual(call['query'], 'uplink')
        self.assertEqual(call['requested_type'], 'TEXT')
        self.assertEqual(call['scope'], 'HISTORY')
        self.assertEqual(call['filters'], {'vendors': ['vendor-a']})
        self.assertEqual(call['page'], 1)
        self.assertEqual(call['page_size'], 100)
        self.assertEqual(call['context_lines'], 8)
        self.assertFalse(call['include_sensitive'])
        self.assertEqual(call['actor_username'], 'tester')

    def test_csv_contains_bom_header_and_rows(self):
        result, _engine_ = self._call()
        self.assertEqual(result['format'], 'csv')
        self.assertTrue(result['content'].startswith('﻿'))
        self.assertIn('设备', result['content'])
        self.assertIn('edge-sw', result['content'])
        self.assertIn('description uplink', result['content'])
        self.assertTrue(result['filename'].startswith('config_search_'))
        self.assertTrue(result['filename'].endswith('.csv'))
        self.assertIn('text/csv', result['content_type'])

    def test_json_matches_engine_payload(self):
        result, _engine_ = self._call(fmt='json')
        parsed = json.loads(result['content'])
        self.assertEqual(parsed['summary']['devices'], 1)
        self.assertEqual(parsed['results'][0]['matches'][1]['line'], 13)
        self.assertTrue(result['filename'].endswith('.json'))
        self.assertIn('application/json', result['content_type'])

    def test_markdown_groups_results_by_device(self):
        result, _engine_ = self._call(fmt='markdown')
        self.assertIn('# 配置搜索结果', result['content'])
        self.assertIn('- 查询：`uplink`', result['content'])
        self.assertIn('## edge-sw (192.0.2.10)', result['content'])
        self.assertIn('    12   description uplink', result['content'])
        self.assertTrue(result['filename'].endswith('.md'))

    def test_xlsx_is_readable(self):
        from openpyxl import load_workbook

        result, _engine_ = self._call(fmt='xlsx')
        workbook = load_workbook(io.BytesIO(result['content']))
        sheet = workbook.active
        self.assertEqual(sheet.title, '配置搜索结果')
        self.assertEqual(sheet.cell(row=1, column=1).value, '设备')
        self.assertEqual(sheet.cell(row=2, column=1).value, 'edge-sw')
        self.assertEqual(sheet.cell(row=2, column=10).value, 12)
        self.assertIn('spreadsheetml.sheet', result['content_type'])
        self.assertTrue(result['filename'].endswith('.xlsx'))

    def test_invalid_format_and_empty_query(self):
        with self.assertRaisesMessage(ValueError, '导出格式只支持'):
            self._call(fmt='pdf')
        with self.assertRaisesMessage(ValueError, '查询条件不能为空'):
            self._call({'query': '   '})
        with self.assertRaisesMessage(ValueError, 'filters 必须是对象'):
            self._call({'query': 'x', 'filters': ['bad']})

    def test_regex_requires_admin(self):
        with self.assertRaisesMessage(PermissionError, '正则配置搜索仅管理员可用'):
            self._call({'query': 'x', 'search_type': 'REGEX'})
        result, engine = self._call(
            {'query': 'x', 'search_type': 'REGEX'}, is_admin=True,
        )
        self.assertEqual(engine.calls[0]['requested_type'], 'REGEX')
        self.assertTrue(result['content'])


class ExportRouteTests(SimpleTestCase):
    def _request(self, params=None, data=None):
        return SimpleNamespace(
            method='POST',
            query_params=params or {},
            data=data if data is not None else {'query': 'uplink'},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def _view(self, request):
        view = ConfigSearchViewSet()
        view.request = request
        return view

    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-search-export'),
            '/api/netops/config-search/export/',
        )

    def test_requires_view_permission(self):
        self.assertEqual(
            ConfigSearchViewSet.rbac_permissions['export'],
            'netops.config.view',
        )

    def test_view_returns_attachment(self):
        engine = _Engine()
        request = self._request({'format': 'csv'})
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': False},
        ):
            response = self._view(request).export(request)
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment; filename="config_search_', response['Content-Disposition'])
        self.assertIn('text/csv', response['Content-Type'])
        self.assertTrue(response.content.decode('utf-8').startswith('﻿'))

    def test_view_maps_value_error_and_permission_error(self):
        engine = _Engine()
        request = self._request({'format': 'pdf'})
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': False},
        ):
            with self.assertRaises(ValidationError):
                self._view(request).export(request)

        request = self._request({'format': 'csv'}, {'query': 'x', 'search_type': 'REGEX'})
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': False},
        ):
            with self.assertRaises(PermissionDenied):
                self._view(request).export(request)
