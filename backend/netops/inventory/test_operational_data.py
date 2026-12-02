"""设备运营数据采集：参数校验、结果裁剪、路由与视图单元测试。"""
import os
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import operational_data_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet

DEVICE = SimpleNamespace(
    id='dev-1',
    hostname='edge-sw',
    ip_address='192.0.2.10',
    platform='cisco_ios',
)
DEVICE_ROW = {
    'id': 'dev-1',
    'hostname': 'edge-sw',
    'ip_address': '192.0.2.10',
    'platform': 'cisco_ios',
    'role': 'switch',
}


def _category(key, **overrides):
    payload = {
        'key': key,
        'success': True,
        'commands': [f'show {key}'],
        'count': 1,
        'records': [{'name': key}],
        'raw_outputs': [{'command': f'show {key}', 'output': 'sample'}],
        'parser': 'textfsm',
        'parse_status': 'matched',
    }
    payload.update(overrides)
    return payload


def _engine_payload(categories=None):
    return {
        'device': {
            'id': 'dev-1',
            'hostname': 'edge-sw',
            'ip_address': '192.0.2.10',
            'platform': 'cisco_ios',
        },
        'collected_at': '2026-12-02T00:00:00+00:00',
        'categories': categories if categories is not None else [
            _category('interfaces'),
            _category('version', success=False, parse_status='failed', error='命令超时'),
            _category('vlan', count=0, records=[]),
        ],
    }


class _FakeService:
    def __init__(self, result=None, error=None):
        self.result = result if result is not None else _engine_payload()
        self.error = error
        self.calls = []

    def collect_operational_data(self, device_info, **kwargs):
        self.calls.append((device_info, kwargs))
        if self.error:
            raise self.error
        return self.result


def _request(data=None):
    return SimpleNamespace(
        data=data or {},
        query_params={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class CategoryOptionTests(SimpleTestCase):
    def test_supported_categories_are_unique_and_complete(self):
        self.assertEqual(len(operational_data_ops.SUPPORTED_CATEGORIES), 26)
        self.assertEqual(
            len(set(operational_data_ops.SUPPORTED_CATEGORIES)),
            len(operational_data_ops.SUPPORTED_CATEGORIES),
        )
        for key in operational_data_ops.SUPPORTED_CATEGORIES:
            self.assertIn(key, operational_data_ops.CATEGORY_LABELS)
            self.assertTrue(operational_data_ops.CATEGORY_GROUP_MAP.get(key))

    def test_default_categories_are_supported(self):
        for key in operational_data_ops.DEFAULT_CATEGORIES:
            self.assertIn(key, operational_data_ops.SUPPORTED_CATEGORIES)

    def test_clean_categories_dedupes_and_preserves_order(self):
        self.assertEqual(
            operational_data_ops._clean_categories('interfaces, VLAN ,interfaces'),
            ['interfaces', 'vlan'],
        )
        self.assertEqual(
            operational_data_ops._clean_categories(['vlan', 'interfaces']),
            ['vlan', 'interfaces'],
        )

    def test_clean_categories_rejects_empty(self):
        for value in (None, '', [], ['  ']):
            with self.assertRaisesMessage(ValueError, '至少一个'):
                operational_data_ops._clean_categories(value)

    def test_clean_categories_rejects_unknown(self):
        with self.assertRaisesMessage(ValueError, '不支持的分类'):
            operational_data_ops._clean_categories(['interfaces', 'unknown'])

    def test_clean_categories_caps_count(self):
        too_many = list(operational_data_ops.SUPPORTED_CATEGORIES[:13])
        with self.assertRaisesMessage(ValueError, '最多采集 12 个'):
            operational_data_ops._clean_categories(too_many)

    def test_clean_auth_role(self):
        self.assertEqual(operational_data_ops._clean_auth_role(None), 'auto')
        self.assertEqual(operational_data_ops._clean_auth_role(' ADMIN '), 'admin')
        with self.assertRaisesMessage(ValueError, 'auto、admin 或 normal'):
            operational_data_ops._clean_auth_role('root')

    def test_clean_bool(self):
        for value in (True, '1', 'true', 'YES', 'on'):
            self.assertTrue(operational_data_ops._clean_bool(value))
        for value in (False, None, '', '0', 'no'):
            self.assertFalse(operational_data_ops._clean_bool(value))


class JsonSafeTests(SimpleTestCase):
    def test_converts_non_json_values(self):
        value = operational_data_ops._json_safe({
            'when': datetime(2026, 12, 2, tzinfo=timezone.utc),
            'raw': b'abc',
            'ratio': float('nan'),
            'items': ('a', 'b'),
        })
        self.assertEqual(value['when'], '2026-12-02T00:00:00+00:00')
        self.assertEqual(value['raw'], 'abc')
        self.assertEqual(value['ratio'], 'nan')
        self.assertEqual(value['items'], ['a', 'b'])


class CollectTests(SimpleTestCase):
    def _collect(self, fake, data):
        with mock.patch.object(
            operational_data_ops, '_device_row', return_value=DEVICE_ROW,
        ), mock.patch.object(operational_data_ops, '_service', return_value=fake):
            return operational_data_ops.collect(DEVICE, data)

    def test_collect_passes_categories_and_orders_result(self):
        fake = _FakeService()
        payload = self._collect(
            fake, {'categories': ['vlan', 'version', 'interfaces'], 'auth_role': 'normal'},
        )
        info, kwargs = fake.calls[0]
        self.assertEqual(info['role'], 'switch')
        self.assertEqual(kwargs['categories'], ['vlan', 'version', 'interfaces'])
        self.assertEqual(kwargs['auth_role'], 'normal')
        self.assertEqual(
            [item['key'] for item in payload['categories']],
            ['vlan', 'version', 'interfaces'],
        )
        self.assertEqual(payload['device']['hostname'], DEVICE.hostname)
        self.assertEqual(payload['auth_role'], 'normal')
        self.assertFalse(payload['include_raw'])

    def test_collect_summary_counts_failures(self):
        payload = self._collect(
            _FakeService(),
            {'categories': ['interfaces', 'version', 'vlan']},
        )
        summary = payload['summary']
        self.assertEqual(summary['category_count'], 3)
        self.assertEqual(summary['successful_categories'], 2)
        self.assertEqual(summary['failed_categories'], 1)
        self.assertEqual(summary['total_records'], 2)
        self.assertEqual(summary['requested_categories'], ['interfaces', 'version', 'vlan'])
        failed = [item for item in payload['categories'] if item['key'] == 'version'][0]
        self.assertEqual(failed['label'], '版本信息')
        self.assertEqual(failed['error'], '命令超时')

    def test_collect_filters_unrequested_categories(self):
        fake = _FakeService(_engine_payload([
            _category('interfaces'),
            _category('arp'),
            _category('vlan'),
        ]))
        payload = self._collect(fake, {'categories': ['interfaces', 'vlan']})
        self.assertEqual(
            [item['key'] for item in payload['categories']],
            ['interfaces', 'vlan'],
        )

    def test_collect_omits_raw_outputs_by_default(self):
        payload = self._collect(_FakeService(), {'categories': ['interfaces']})
        self.assertNotIn('raw_outputs', payload['categories'][0])
        self.assertIn('fields', payload['categories'][0])

    def test_collect_caps_raw_outputs(self):
        raw_outputs = [
            {'command': f'show interfaces {index}', 'output': 'x' * 3000}
            for index in range(5)
        ]
        fake = _FakeService(_engine_payload([
            _category('interfaces', raw_outputs=raw_outputs),
        ]))
        payload = self._collect(
            fake,
            {'categories': ['interfaces'], 'include_raw': 'true'},
        )
        category = payload['categories'][0]
        self.assertTrue(payload['include_raw'])
        self.assertEqual(len(category['raw_outputs']), operational_data_ops.MAX_RAW_OUTPUTS)
        self.assertEqual(
            len(category['raw_outputs'][0]['output']),
            operational_data_ops.MAX_RAW_CHARS,
        )
        self.assertTrue(category['raw_outputs'][0]['truncated'])

    def test_collect_truncates_records(self):
        records = [{'interface': f'Gi0/{index}'} for index in range(600)]
        fake = _FakeService(_engine_payload([
            _category('interfaces', count=600, records=records),
        ]))
        payload = self._collect(fake, {'categories': ['interfaces']})
        category = payload['categories'][0]
        self.assertEqual(category['count'], 600)
        self.assertEqual(category['record_total'], 600)
        self.assertTrue(category['truncated'])
        self.assertEqual(len(category['records']), operational_data_ops.MAX_RECORDS)
        self.assertEqual(
            payload['summary']['truncated_categories'], ['interfaces'],
        )
        self.assertEqual(payload['summary']['returned_records'], 500)

    def test_collect_coerces_string_count(self):
        fake = _FakeService(_engine_payload([
            _category('vlan', count='7', records=[]),
        ]))
        payload = self._collect(fake, {'categories': ['vlan']})
        self.assertEqual(payload['categories'][0]['count'], 7)

    def test_collect_missing_device_row(self):
        with mock.patch.object(
            operational_data_ops, '_device_row', return_value={},
        ), mock.patch.object(operational_data_ops, '_service') as service:
            with self.assertRaisesMessage(LookupError, '不存在'):
                operational_data_ops.collect(DEVICE, {'categories': ['interfaces']})
        service.assert_not_called()

    def test_collect_prefixes_engine_validation_error(self):
        fake = _FakeService(error=ValueError('Unsupported categories: x'))
        with mock.patch.object(
            operational_data_ops, '_device_row', return_value=DEVICE_ROW,
        ), mock.patch.object(operational_data_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, '运营数据采集失败：'):
                operational_data_ops.collect(DEVICE, {'categories': ['interfaces']})

    def test_collect_translates_connection_errors(self):
        fake = _FakeService(error=OSError('connection reset'))
        with mock.patch.object(
            operational_data_ops, '_device_row', return_value=DEVICE_ROW,
        ), mock.patch.object(operational_data_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(TimeoutError, '连接失败或超时'):
                operational_data_ops.collect(DEVICE, {'categories': ['interfaces']})

    def test_collect_hides_unexpected_engine_errors(self):
        fake = _FakeService(error=KeyError('secret-field'))
        with mock.patch.object(
            operational_data_ops, '_device_row', return_value=DEVICE_ROW,
        ), mock.patch.object(operational_data_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(RuntimeError, '运营数据采集失败'):
                operational_data_ops.collect(DEVICE, {'categories': ['interfaces']})


class OperationalDataRouteTests(SimpleTestCase):
    def test_route_is_registered(self):
        self.assertEqual(
            reverse('netops-device-operational-data', args=['dev-1']),
            '/api/netops/devices/dev-1/operational-data/',
        )
        match = resolve('/api/netops/devices/dev-1/operational-data/')
        self.assertIs(match.func.cls, DeviceViewSet)

    def test_permission_uses_device_view(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['operational_data'],
            'netops.device.view',
        )


class OperationalDataViewTests(SimpleTestCase):
    def _device_query(self, device=DEVICE):
        return SimpleNamespace(first=lambda: device)

    def test_view_returns_payload_and_mirrors_event(self):
        payload = {
            'device': {'id': 'dev-1'},
            'collected_at': '2026-12-02T00:00:00+00:00',
            'categories': [],
            'summary': {
                'category_count': 2,
                'successful_categories': 1,
                'failed_categories': 1,
                'total_records': 5,
                'requested_categories': ['interfaces', 'version'],
            },
            'auth_role': 'auto',
            'include_raw': False,
        }
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=self._device_query(),
        ), mock.patch.object(
            inventory_views.operational_data_ops, 'collect', return_value=payload,
        ) as collect, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = DeviceViewSet().operational_data(
                _request({'categories': ['interfaces', 'version']}), pk='dev-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(collect.call_args.args[1]['categories'], ['interfaces', 'version'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.operational_data')
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['categories'],
            ['interfaces', 'version'],
        )

    def test_view_missing_device(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=self._device_query(None),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().operational_data(_request({}), pk='dev-1')

    def test_view_mirrors_failure_and_translates_error(self):
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=self._device_query(),
        ), mock.patch.object(
            inventory_views.operational_data_ops, 'collect',
            side_effect=ValueError('请选择至少一个运营数据分类。'),
        ), mock.patch.object(inventory_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '至少一个'):
                DeviceViewSet().operational_data(_request({}), pk='dev-1')
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.device.operational_data')
        self.assertIn('检查设备凭据', failure.call_args.kwargs['error'])