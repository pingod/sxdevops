"""监控报表预览：分页、字段裁剪、路由与视图测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import report_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import MonitoringReportDataView


def _device(index):
    return {
        'id': f'd{index}',
        'hostname': f'sw{index}',
        'ip_address': f'192.0.2.{index}',
        'vendor': 'VendorA',
        'platform': 'PlatformA',
        'role': 'core',
        'site_name': 'SiteA',
        'status': 'ONLINE',
        'cpu_usage': 12.5,
        'memory_usage': 33.0,
        'temperature': 41.0,
        'temperature_str': '41.0 °C',
        'risk_level': 'NORMAL',
        'advice': '运行平稳',
        'sample_quality': 'current',
        'sample_time': '2026-12-02T00:00:00Z',
        'metric_sources': {'cpu_usage': 'victoriametrics'},
        'internal_secret': 'hidden',
    }


def _outbound(index):
    return {
        'id': f'p{index}',
        'name': f'Probe-{index}',
        'target_type': 'ICMP',
        'target': f'198.51.100.{index}',
        'isp': 'ISP-A',
        'is_active': True,
        'active_str': '启用',
        'latency_ms': 12.5,
        'packet_loss': 0.5,
        'health_grade': '采样成功',
        'status': 'NORMAL',
        'sample_quality': 'current',
        'sample_time': '2026-12-02T00:00:00Z',
        'error_type': None,
        'recent_sample_count': 60,
        'internal_secret': 'hidden',
    }


def _interface(index):
    return {
        'id': f'i{index}',
        'device_id': f'd{index}',
        'hostname': f'sw{index}',
        'ip_address': f'192.0.2.{index}',
        'vendor': 'VendorA',
        'role': 'core',
        'site_name': 'SiteA',
        'interface_name': 'ge-0/0/1',
        'description': 'uplink',
        'admin_status': 'UP',
        'oper_status': 'UP',
        'speed': 1000000000,
        'speed_str': '1.0G',
        'in_bps': 1000000.0,
        'out_bps': 2000000.0,
        'in_bps_str': '1.0 Mbps',
        'out_bps_str': '2.0 Mbps',
        'in_util': 0.1,
        'out_util': 0.2,
        'max_util': 0.2,
        'in_errors': 0.0,
        'out_errors': 0.0,
        'in_discards': 0.0,
        'out_discards': 0.0,
        'total_errors': 0.0,
        'health_status': '健康正常',
        'alert_level': 'NORMAL',
        'advice': '负荷正常',
        'sample_quality': 'current',
        'sample_time': '2026-12-02T00:00:00Z',
        'platform': 'not-in-interface-contract',
    }


class _FakeService:
    def __init__(self, items=None):
        self.items = items if items is not None else []
        self.calls = []

    def _options(self):
        if not self.items:
            return {'vendors': [], 'sites': [], 'roles': []}
        return {'vendors': ['VendorA'], 'sites': ['SiteA'], 'roles': ['core']}

    def fetch_devices_report_data(self, *, conn=None, filters=None):
        self.calls.append(('devices', conn, filters))
        return {
            'report_type': 'devices',
            'summary': {'total_devices': len(self.items), 'online_devices': 1},
            'options': self._options(),
            'items': self.items,
            'total': len(self.items),
            'generated_at': '2026-12-02 00:00:00 UTC',
        }

    def fetch_interfaces_report_data(self, *, conn=None, filters=None):
        self.calls.append(('interfaces', conn, filters))
        return {
            'report_type': 'interfaces',
            'summary': {'total_interfaces': len(self.items)},
            'options': self._options(),
            'items': self.items,
            'total': len(self.items),
            'generated_at': '2026-12-02 00:00:00 UTC',
        }

    def fetch_outbound_report_data(self, *, conn=None, filters=None):
        self.calls.append(('outbound', conn, filters))
        return {
            'report_type': 'outbound',
            'summary': {'total_probes': len(self.items)},
            'options': {
                'isps': ['ISP-A'] if self.items else [],
                'target_types': ['ICMP', 'HTTP', 'TCP'],
            },
            'items': self.items,
            'total': len(self.items),
            'generated_at': '2026-12-02 00:00:00 UTC',
        }


def _preview(fake, report_type='devices', params=None):
    with mock.patch.object(report_ops, '_service', return_value=fake):
        return report_ops.preview(report_type, params or {})


def _request(params=None):
    return SimpleNamespace(query_params=params or {}, user=SimpleNamespace())


class PageParamTests(SimpleTestCase):
    def test_defaults(self):
        self.assertEqual(report_ops._page_params({}), (1, 50))

    def test_accepts_values(self):
        self.assertEqual(report_ops._page_params({'page': '2', 'page_size': '20'}), (2, 20))
        self.assertEqual(report_ops._page_params({'page_size': 200}), (1, 200))

    def test_rejects_invalid_page(self):
        for value in (0, -1, 'x'):
            with self.assertRaisesMessage(ValueError, 'page 必须是正整数'):
                report_ops._page_params({'page': value})

    def test_rejects_invalid_page_size(self):
        for value in (0, 201, 'x'):
            with self.assertRaisesMessage(ValueError, 'page_size 必须是 1 到 200 的整数'):
                report_ops._page_params({'page_size': value})


class PreviewTests(SimpleTestCase):
    def test_rejects_unknown_report_type(self):
        with mock.patch.object(report_ops, '_service', return_value=_FakeService()):
            with self.assertRaisesMessage(ValueError, 'devices、interfaces 或 outbound'):
                report_ops.preview('unknown', {})

    def test_outbound_preview_fields_and_options(self):
        fake = _FakeService([_outbound(1), _outbound(2)])
        payload = _preview(fake, 'outbound', {
            'keyword': 'Probe', 'isp': 'ISP-A', 'target_type': 'icmp',
        })
        self.assertEqual(fake.calls[0][0], 'outbound')
        self.assertEqual(fake.calls[0][2], {
            'keyword': 'Probe', 'isp': 'ISP-A', 'target_type': 'ICMP',
        })
        self.assertEqual(payload['report_type'], 'outbound')
        self.assertEqual(payload['options'], {
            'isps': ['ISP-A'], 'target_types': ['ICMP', 'HTTP', 'TCP'],
        })
        self.assertEqual(payload['items'][0]['name'], 'Probe-1')
        self.assertNotIn('internal_secret', payload['items'][0])
        self.assertEqual(payload['items'][0]['latency_ms'], 12.5)

    def test_outbound_empty_options(self):
        payload = _preview(_FakeService([]), 'outbound')
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['options'], {'isps': [], 'target_types': ['ICMP', 'HTTP', 'TCP']})

    def test_devices_pagination_and_field_whitelist(self):
        items = [_device(index) for index in range(1, 61)]
        fake = _FakeService(items)
        conn = object()
        with mock.patch.object(report_ops, '_service', return_value=fake):
            payload = report_ops.preview(
                'devices', {'page': 2, 'page_size': 20, 'vendor': 'VendorA'}, conn,
            )
        self.assertEqual(fake.calls[0][0], 'devices')
        self.assertIs(fake.calls[0][1], conn)
        self.assertEqual(fake.calls[0][2], {'vendor': 'VendorA'})
        self.assertEqual(payload['total'], 60)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 20)
        self.assertEqual(len(payload['items']), 20)
        self.assertEqual(payload['items'][0]['id'], 'd21')
        self.assertNotIn('internal_secret', payload['items'][0])
        self.assertEqual(payload['items'][0]['metric_sources'], {'cpu_usage': 'victoriametrics'})
        self.assertEqual(payload['filters'], {'vendor': 'VendorA'})
        self.assertEqual(payload['summary']['total_devices'], 60)
        self.assertEqual(payload['options']['vendors'], ['VendorA'])
        self.assertEqual(payload['generated_at'], '2026-12-02 00:00:00 UTC')

    def test_devices_last_page_is_partial(self):
        items = [_device(index) for index in range(1, 31)]
        payload = _preview(_FakeService(items), 'devices', {'page': 2, 'page_size': 20})
        self.assertEqual(len(payload['items']), 10)

    def test_devices_page_beyond_total_is_empty(self):
        payload = _preview(_FakeService([_device(1)]), 'devices', {'page': 5, 'page_size': 20})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'], [])

    def test_interfaces_field_whitelist(self):
        payload = _preview(
            _FakeService([_interface(1)]), 'interfaces', {'page_size': 20},
        )
        item = payload['items'][0]
        self.assertEqual(item['interface_name'], 'ge-0/0/1')
        self.assertNotIn('platform', item)
        self.assertEqual(payload['report_type'], 'interfaces')

    def test_empty_result_defaults(self):
        payload = _preview(_FakeService([]), 'devices')
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['options'], {'vendors': [], 'sites': [], 'roles': []})

    def test_missing_options_and_summary_are_normalized(self):
        fake = _FakeService([])
        fake.fetch_devices_report_data = lambda *, conn=None, filters=None: {
            'items': None,
            'generated_at': None,
        }
        payload = _preview(fake, 'devices')
        self.assertEqual(payload['summary'], {})
        self.assertEqual(payload['options'], {'vendors': [], 'sites': [], 'roles': []})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['generated_at'], '')

    def test_options_are_stringified(self):
        fake = _FakeService([])
        fake.fetch_devices_report_data = lambda *, conn=None, filters=None: {
            'items': [],
            'options': {'vendors': [1, 'B'], 'sites': None, 'roles': ['core']},
        }
        payload = _preview(fake, 'devices')
        self.assertEqual(payload['options'], {'vendors': ['1', 'B'], 'sites': [], 'roles': ['core']})


class ReportDataRouteTests(SimpleTestCase):
    def test_route_is_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-report-data'),
            '/api/netops/monitoring/report-data/',
        )
        match = resolve('/api/netops/monitoring/report-data/')
        self.assertIs(match.func.cls, MonitoringReportDataView)

    def test_permission(self):
        self.assertEqual(
            MonitoringReportDataView.required_permissions,
            ('netops.monitoring.view',),
        )
        self.assertEqual(MonitoringReportDataView.netops_module, 'monitoring')


class ReportDataViewTests(SimpleTestCase):
    def test_missing_report_type_raises(self):
        with self.assertRaisesMessage(ValidationError, 'report_type 不能为空'):
            MonitoringReportDataView().get(_request({}))

    def test_unknown_report_type_raises(self):
        with mock.patch.object(
            monitoring_views.report_ops, 'preview',
            side_effect=ValueError('report_type 必须是 devices、interfaces 或 outbound。'),
        ), mock.patch.object(monitoring_views, 'engine_connection') as connection:
            connection.return_value.__enter__.return_value = object()
            with self.assertRaisesMessage(ValidationError, 'devices、interfaces 或 outbound'):
                MonitoringReportDataView().get(_request({'report_type': 'unknown'}))

    def test_get_returns_payload(self):
        payload = {
            'report_type': 'devices',
            'summary': {'total_devices': 1},
            'options': {'vendors': ['A'], 'sites': [], 'roles': []},
            'items': [{'id': 'd1'}],
            'total': 1,
            'page': 1,
            'page_size': 50,
            'generated_at': '2026-12-02 00:00:00 UTC',
            'filters': {},
        }
        conn = object()
        with mock.patch.object(
            monitoring_views.report_ops, 'preview', return_value=payload,
        ) as preview, mock.patch.object(
            monitoring_views, 'engine_connection',
        ) as connection:
            connection.return_value.__enter__.return_value = conn
            response = MonitoringReportDataView().get(_request({
                'report_type': 'devices', 'page': '1', 'page_size': '50',
            }))
        self.assertEqual(response.data, payload)
        self.assertEqual(preview.call_args.args[0], 'devices')
        self.assertIs(preview.call_args.args[2], conn)