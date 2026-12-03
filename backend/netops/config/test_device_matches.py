"""单设备配置搜索命中明细的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import search_service, wave2_views
from netops.config.wave2_views import ConfigSearchViewSet

SEARCH_RESULT = {
    'total': 1,
    'results': [{
        'device_id': 'device-1',
        'hostname': 'edge-sw',
        'total_matches': 2,
        'matches': [{'line': 12, 'object_type': 'interface', 'match_reason': 'text'}],
    }],
}


class _Engine:
    def __init__(self):
        self.calls = []
        self.result = dict(SEARCH_RESULT)

    def search_configurations(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def _engine(engine):
    return {
        'SEARCH_TYPES': {'AUTO', 'TEXT', 'REGEX'},
        'SEARCH_SCOPES': {'LATEST_VALID_RUNNING', 'HISTORY'},
        'search_configurations': engine.search_configurations,
    }


class DeviceMatchesServiceTests(SimpleTestCase):
    def _call(self, params=None, device_id='device-1', actor='tester', is_admin=False):
        engine = _Engine()
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ):
            result = search_service.device_matches(
                device_id, params or {'query': 'vlan 100'}, actor=actor, is_admin=is_admin,
            )
        return result, engine

    def test_defaults_and_device_filter(self):
        result, engine = self._call()
        self.assertEqual(result['results'][0]['device_id'], 'device-1')
        call = engine.calls[0]
        self.assertEqual(call['query'], 'vlan 100')
        self.assertEqual(call['requested_type'], 'AUTO')
        self.assertEqual(call['scope'], 'HISTORY')
        self.assertEqual(call['filters'], {'device_ids': ['device-1']})
        self.assertEqual(call['page'], 1)
        self.assertEqual(call['page_size'], 20)
        self.assertEqual(call['context_lines'], 3)
        self.assertFalse(call['include_sensitive'])
        self.assertEqual(call['actor_username'], 'tester')

    def test_parameters_are_forwarded_and_clamped(self):
        _result, engine = self._call({
            'q': 'ospf',
            'search_type': 'text',
            'scope': 'history',
            'page': '3',
            'page_size': '999',
            'context_lines': '9',
        })
        call = engine.calls[0]
        self.assertEqual(call['query'], 'ospf')
        self.assertEqual(call['requested_type'], 'TEXT')
        self.assertEqual(call['scope'], 'HISTORY')
        self.assertEqual(call['page'], 3)
        self.assertEqual(call['page_size'], 100)
        self.assertEqual(call['context_lines'], 8)

    def test_requires_device_and_query(self):
        engine = _Engine()
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ):
            with self.assertRaisesMessage(ValueError, '设备 ID 不能为空'):
                search_service.device_matches('', {'query': 'x'})
            with self.assertRaisesMessage(ValueError, '查询条件不能为空'):
                search_service.device_matches('device-1', {})
            with self.assertRaisesMessage(ValueError, '不能超过 512 字符'):
                search_service.device_matches('device-1', {'query': 'x' * 513})
        self.assertEqual(engine.calls, [])

    def test_invalid_options_and_paging(self):
        with self.assertRaisesMessage(ValueError, '不支持的搜索类型'):
            self._call({'query': 'x', 'search_type': 'FUZZY'})
        with self.assertRaisesMessage(ValueError, '不支持的搜索作用域'):
            self._call({'query': 'x', 'scope': 'LATEST'})
        with self.assertRaisesMessage(ValueError, '分页参数必须是整数'):
            self._call({'query': 'x', 'page': 'abc'})

    def test_regex_requires_admin(self):
        with self.assertRaisesMessage(PermissionError, '正则配置搜索仅管理员可用'):
            self._call({'query': 'x', 'search_type': 'REGEX'})
        _result, engine = self._call({'query': 'x', 'search_type': 'REGEX'}, is_admin=True)
        self.assertEqual(engine.calls[0]['requested_type'], 'REGEX')


class DeviceMatchesRouteTests(SimpleTestCase):
    def _request(self, params=None):
        return SimpleNamespace(
            method='GET',
            query_params={'query': 'vlan 100'} if params is None else params,
            data={},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-search-device-matches', args=['device-1']),
            '/api/netops/config-search/devices/device-1/matches/',
        )

    def test_requires_view_permission(self):
        self.assertEqual(
            ConfigSearchViewSet.rbac_permissions['device_matches'],
            'netops.config.view',
        )

    def test_view_forwards_manage_flag_and_result(self):
        engine = _Engine()
        request = self._request()
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(engine),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': True},
        ):
            view = ConfigSearchViewSet()
            view.request = request
            response = view.device_matches(request, device_id='device-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['results'][0]['device_id'], 'device-1')
        self.assertEqual(engine.calls[0]['filters'], {'device_ids': ['device-1']})

    def test_view_maps_permission_and_validation_errors(self):
        request = self._request({'query': 'x', 'search_type': 'REGEX'})
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(_Engine()),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': False},
        ):
            view = ConfigSearchViewSet()
            view.request = request
            from rest_framework.exceptions import PermissionDenied

            with self.assertRaises(PermissionDenied):
                view.device_matches(request, device_id='device-1')

        request = self._request({})
        with mock.patch.object(
            search_service, '_search_engine', return_value=_engine(_Engine()),
        ), mock.patch.object(
            wave2_views, '_permissions_map', return_value={'view': True, 'manage': False},
        ):
            view = ConfigSearchViewSet()
            view.request = request
            with self.assertRaises(ValidationError):
                view.device_matches(request, device_id='device-1')
