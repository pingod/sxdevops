"""设备与接口监控报表导出：参数校验、文件名清理、路由与视图测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import export_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import (
    DeviceMonitoringExportView,
    InterfaceMonitoringExportView,
    OutboundMonitoringExportView,
)


class _FakeService:
    def __init__(self, content=b'report-bytes', filename='nexora_devices_20260101.xlsx',
                 media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                 error=None):
        self.content = content
        self.filename = filename
        self.media_type = media_type
        self.error = error
        self.calls = []

    def generate_devices_report(self, *, conn=None, format_type='xlsx', filters=None):
        self.calls.append(('devices', conn, format_type, filters))
        if self.error:
            raise self.error
        return self.content, self.filename, self.media_type

    def generate_interfaces_report(self, *, conn=None, format_type='xlsx', filters=None):
        self.calls.append(('interfaces', conn, format_type, filters))
        if self.error:
            raise self.error
        return self.content, self.filename, self.media_type

    def generate_outbound_report(self, *, conn=None, format_type='xlsx', filters=None):
        self.calls.append(('outbound', conn, format_type, filters))
        if self.error:
            raise self.error
        return self.content, self.filename, self.media_type


def _request(params=None):
    return SimpleNamespace(query_params=params or {}, user=SimpleNamespace())


class FormatTests(SimpleTestCase):
    def test_defaults_to_xlsx(self):
        self.assertEqual(export_ops._format(None), 'xlsx')
        self.assertEqual(export_ops._format(''), 'xlsx')

    def test_accepts_supported_values(self):
        self.assertEqual(export_ops._format('XLSX'), 'xlsx')
        self.assertEqual(export_ops._format('Csv'), 'csv')

    def test_rejects_unknown_format(self):
        with self.assertRaisesMessage(ValueError, '仅支持 xlsx 或 csv'):
            export_ops._format('pdf')


class BoolTests(SimpleTestCase):
    def test_empty_values(self):
        self.assertIsNone(export_ops._bool(None, 'flag'))
        self.assertIsNone(export_ops._bool('', 'flag'))

    def test_true_values(self):
        for value in (True, 'true', '1', 'yes', 'on'):
            self.assertIs(export_ops._bool(value, 'flag'), True)

    def test_false_values(self):
        for value in (False, 'false', '0', 'no', 'off'):
            self.assertIs(export_ops._bool(value, 'flag'), False)

    def test_rejects_unknown_value(self):
        with self.assertRaisesMessage(ValueError, '必须是布尔值'):
            export_ops._bool('maybe', 'high_load_only')


class MinUtilTests(SimpleTestCase):
    def test_empty_values(self):
        self.assertIsNone(export_ops._min_util(None))
        self.assertIsNone(export_ops._min_util(''))

    def test_accepts_numbers_in_range(self):
        self.assertEqual(export_ops._min_util('50'), 50.0)
        self.assertEqual(export_ops._min_util(0), 0.0)
        self.assertEqual(export_ops._min_util('99.5'), 99.5)

    def test_rejects_non_number(self):
        with self.assertRaisesMessage(ValueError, '必须是数字'):
            export_ops._min_util('high')

    def test_rejects_out_of_range(self):
        with self.assertRaisesMessage(ValueError, '必须在 0 到 100 之间'):
            export_ops._min_util(-1)
        with self.assertRaisesMessage(ValueError, '必须在 0 到 100 之间'):
            export_ops._min_util(101)


class BuildFiltersTests(SimpleTestCase):
    def test_devices_filters_whitelist(self):
        filters = export_ops.build_filters('devices', {
            'keyword': '  core  ',
            'vendor': 'VendorA',
            'site': 'SiteA',
            'role': 'core',
            'status': 'online',
            'high_load_only': 'true',
            'min_util': '80',
            'has_errors': 'true',
        })
        self.assertEqual(filters, {
            'keyword': 'core',
            'vendor': 'VendorA',
            'site': 'SiteA',
            'role': 'core',
            'status': 'online',
            'high_load_only': True,
        })

    def test_interfaces_filters_whitelist(self):
        filters = export_ops.build_filters('interfaces', {
            'keyword': 'ge-0',
            'min_util': '75',
            'has_errors': 'false',
            'high_load_only': 'true',
        })
        self.assertEqual(filters, {
            'keyword': 'ge-0',
            'min_util': 75.0,
            'has_errors': False,
        })

    def test_empty_values_are_omitted(self):
        self.assertEqual(export_ops.build_filters('devices', {}), {})
        self.assertEqual(
            export_ops.build_filters('devices', {'keyword': '', 'high_load_only': ''}),
            {},
        )

    def test_keyword_length_limit(self):
        with self.assertRaisesMessage(ValueError, '关键词长度不能超过 128'):
            export_ops.build_filters('devices', {'keyword': 'x' * 129})

    def test_text_length_limit(self):
        with self.assertRaisesMessage(ValueError, 'vendor长度不能超过 64'):
            export_ops.build_filters('devices', {'vendor': 'v' * 65})

    def test_outbound_filters_whitelist(self):
        filters = export_ops.build_filters('outbound', {
            'keyword': ' probe ',
            'isp': 'ISP-A',
            'target_type': 'http',
            'vendor': 'ignored',
        })
        self.assertEqual(filters, {
            'keyword': 'probe',
            'isp': 'ISP-A',
            'target_type': 'HTTP',
        })

    def test_outbound_rejects_unknown_target_type(self):
        with self.assertRaisesMessage(ValueError, 'target_type 仅支持 ICMP、HTTP 或 TCP'):
            export_ops.build_filters('outbound', {'target_type': 'DNS'})

    def test_rejects_unknown_report_type(self):
        with self.assertRaisesMessage(ValueError, 'devices、interfaces 或 outbound'):
            export_ops.build_filters('unknown', {})


class SafeFilenameTests(SimpleTestCase):
    def test_strips_path_and_quotes(self):
        name = export_ops._safe_filename('../tmp/ne"xora.csv', 'devices', 'csv')
        self.assertEqual(name, 'nexora.csv')

    def test_falls_back_when_missing(self):
        self.assertEqual(
            export_ops._safe_filename('', 'interfaces', 'csv'),
            'nexora_interfaces.csv',
        )

    def test_truncates_long_name(self):
        name = export_ops._safe_filename('a' * 300 + '.xlsx', 'devices', 'xlsx')
        self.assertLessEqual(len(name), export_ops.MAX_FILENAME)
        self.assertTrue(name.endswith('.xlsx'))


class ExportTests(SimpleTestCase):
    def _export(self, fake, report_type='devices', params=None):
        with mock.patch.object(export_ops, '_service', return_value=fake):
            return export_ops.export(report_type, params or {})

    def test_devices_export_passes_filters_and_conn(self):
        fake = _FakeService()
        conn = object()
        with mock.patch.object(export_ops, '_service', return_value=fake):
            payload = export_ops.export('devices', {'format': 'csv', 'vendor': 'A'}, conn)
        self.assertEqual(fake.calls[0][0], 'devices')
        self.assertIs(fake.calls[0][1], conn)
        self.assertEqual(fake.calls[0][2], 'csv')
        self.assertEqual(fake.calls[0][3], {'vendor': 'A'})
        self.assertEqual(payload['content'], b'report-bytes')
        self.assertEqual(payload['format'], 'csv')
        self.assertEqual(payload['filters'], {'vendor': 'A'})

    def test_interfaces_export_uses_interface_generator(self):
        fake = _FakeService(filename='nexora_interfaces_20260101.csv',
                            media_type='text/csv; charset=utf-8')
        payload = self._export(fake, 'interfaces', {'format': 'csv', 'min_util': '60'})
        self.assertEqual(fake.calls[0][0], 'interfaces')
        self.assertEqual(fake.calls[0][3], {'min_util': 60.0})
        self.assertEqual(payload['media_type'], 'text/csv; charset=utf-8')
        self.assertEqual(payload['filename'], 'nexora_interfaces_20260101.csv')

    def test_outbound_export_uses_outbound_generator(self):
        fake = _FakeService(filename='nexora_outbound_20260101.xlsx')
        payload = self._export(fake, 'outbound', {'isp': 'ISP-A'})
        self.assertEqual(fake.calls[0][0], 'outbound')
        self.assertEqual(fake.calls[0][3], {'isp': 'ISP-A'})
        self.assertEqual(payload['filename'], 'nexora_outbound_20260101.xlsx')

    def test_rejects_unknown_report_type(self):
        with mock.patch.object(export_ops, '_service', return_value=_FakeService()):
            with self.assertRaisesMessage(ValueError, 'devices、interfaces 或 outbound'):
                export_ops.export('unknown', {})

    def test_empty_content_raises(self):
        fake = _FakeService(content=b'')
        with self.assertRaisesMessage(RuntimeError, '报表生成失败'):
            self._export(fake)

    def test_service_error_propagates(self):
        fake = _FakeService(error=RuntimeError('boom'))
        with self.assertRaisesMessage(RuntimeError, 'boom'):
            self._export(fake)


class MonitoringExportRouteTests(SimpleTestCase):
    def test_devices_route_is_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-export-devices'),
            '/api/netops/monitoring/export/devices/',
        )
        match = resolve('/api/netops/monitoring/export/devices/')
        self.assertIs(match.func.cls, DeviceMonitoringExportView)

    def test_interfaces_route_is_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-export-interfaces'),
            '/api/netops/monitoring/export/interfaces/',
        )
        match = resolve('/api/netops/monitoring/export/interfaces/')
        self.assertIs(match.func.cls, InterfaceMonitoringExportView)

    def test_outbound_route_is_registered(self):
        self.assertEqual(
            reverse('netops-monitoring-export-outbound'),
            '/api/netops/monitoring/export/outbound/',
        )
        match = resolve('/api/netops/monitoring/export/outbound/')
        self.assertIs(match.func.cls, OutboundMonitoringExportView)

    def test_permissions(self):
        for view in (
            DeviceMonitoringExportView,
            InterfaceMonitoringExportView,
            OutboundMonitoringExportView,
        ):
            self.assertEqual(view.required_permissions, ('netops.monitoring.view',))
            self.assertEqual(view.netops_module, 'monitoring')


class MonitoringExportViewTests(SimpleTestCase):
    def _get(self, view, payload=None, error=None):
        export = mock.MagicMock(return_value=payload, side_effect=error)
        conn = object()
        with mock.patch.object(
            monitoring_views, 'engine_connection',
        ) as connection, mock.patch.object(
            monitoring_views.export_ops, 'export', export,
        ) as export_mock, mock.patch.object(
            monitoring_views, 'mirror_event',
        ) as mirror, mock.patch.object(
            monitoring_views, 'mirror_failure',
        ) as failure:
            connection.return_value.__enter__.return_value = conn
            try:
                response = view().get(_request({'format': 'csv'}))
            except Exception:
                return None, export_mock, mirror, failure
        return response, export_mock, mirror, failure

    def test_get_returns_file_and_mirrors_event(self):
        payload = {
            'content': b'abc',
            'filename': 'nexora_devices_20260101.csv',
            'media_type': 'text/csv; charset=utf-8',
            'filters': {'vendor': 'A'},
            'format': 'csv',
        }
        response, export_mock, mirror, failure = self._get(
            DeviceMonitoringExportView, payload,
        )
        self.assertEqual(response.content, b'abc')
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(
            response['Content-Disposition'],
            'attachment; filename="nexora_devices_20260101.csv"',
        )
        self.assertEqual(response['X-Report-Format'], 'csv')
        self.assertEqual(export_mock.call_args.args[0], 'devices')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.monitoring.export',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['format'], 'csv')
        self.assertEqual(mirror.call_args.kwargs['metadata']['filters'], {'vendor': 'A'})
        failure.assert_not_called()

    def test_interface_view_uses_interface_report_type(self):
        payload = {
            'content': b'abc',
            'filename': 'nexora_interfaces_20260101.csv',
            'media_type': 'text/csv; charset=utf-8',
            'filters': {},
            'format': 'csv',
        }
        _, export_mock, mirror, _ = self._get(
            InterfaceMonitoringExportView, payload,
        )
        self.assertEqual(export_mock.call_args.args[0], 'interfaces')
        self.assertEqual(
            mirror.call_args.kwargs['title'], '导出接口监控报表',
        )

    def test_validation_error_mirrors_failure(self):
        response, export_mock, mirror, failure = self._get(
            DeviceMonitoringExportView, error=ValueError('format 仅支持 xlsx 或 csv。'),
        )
        self.assertIsNone(response)
        mirror.assert_not_called()
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.monitoring.export',
        )
        self.assertEqual(
            failure.call_args.kwargs['metadata']['report_type'], 'devices',
        )
        self.assertIn('导出监控报表失败', failure.call_args.kwargs['error'])