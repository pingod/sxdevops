"""AI 安全事件导出的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import security_service
from netops.knowledge import security_ops, security_views
from netops.knowledge.security_views import AiSecurityEventExportView

CSV_HEADER = (
    'id,request_id,policy_version,classification,data_region,decision,'
    'disposition,provider_id,model_id,finding_categories,payload_bytes,'
    'error_code,created_at\r\n'
)
CSV_ROW = (
    'evt_1,req_1,sec-v2.0,CONFIDENTIAL,cn,MINIMIZE,prepared,p1,m1,'
    '"[""secret""]",128,,2026-12-03T10:00:00+00:00\r\n'
)


def _request():
    return SimpleNamespace(
        method='GET',
        query_params={},
        data={},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-security-events-export'),
            '/api/netops/ai/security/events/export/',
        )

    def test_requires_audit_view(self):
        self.assertEqual(
            AiSecurityEventExportView.required_permissions, ('aiops.audit.view',),
        )


def _row():
    return {
        'id': 'evt_1',
        'request_id': 'req_1',
        'policy_version': 'sec-v2.0',
        'classification': 'CONFIDENTIAL',
        'data_region': 'cn',
        'decision': 'MINIMIZE',
        'disposition': 'prepared',
        'provider_id': 'p1',
        'model_id': 'm1',
        'finding_categories': ['secret'],
        'payload_bytes': 128,
        'error_code': '',
        'created_at': '2026-12-03T10:00:00+00:00',
    }


class ExportOpsTests(SimpleTestCase):
    def test_export_uses_actor_tenant_and_filters(self):
        with mock.patch.object(
            security_service, 'list_security_events', return_value=[_row()],
        ) as rows:
            content = security_ops.export_events(
                {'tenant_id': 'tenant-a'},
                {'decision': 'block', 'classification': 'secret', 'search': ' req '},
            )
        rows.assert_called_once_with(
            tenant_id='tenant-a', search='req', decision='BLOCK',
            classification='SECRET', limit=security_ops.EXPORT_LIMIT, offset=0,
        )
        self.assertEqual(content, CSV_HEADER + CSV_ROW)

    def test_export_defaults_to_default_tenant_and_empty_filters(self):
        with mock.patch.object(
            security_service, 'list_security_events', return_value=[],
        ) as rows:
            content = security_ops.export_events({})
        rows.assert_called_once_with(
            tenant_id=security_ops.DEFAULT_TENANT, search='', decision='',
            classification='', limit=security_ops.EXPORT_LIMIT, offset=0,
        )
        self.assertEqual(content, CSV_HEADER)

    def test_export_rejects_invalid_filters(self):
        with mock.patch.object(security_service, 'list_security_events') as rows:
            with self.assertRaisesMessage(ValueError, 'decision 仅支持'):
                security_ops.export_events({}, {'decision': 'bad'})
        rows.assert_not_called()


class ExportViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityEventExportView()
        view.request = request
        return view

    def test_export_returns_csv_with_bom_and_headers(self):
        request = _request()
        content = CSV_HEADER + CSV_ROW
        with mock.patch.object(
            AiSecurityEventExportView, 'netops_user', return_value={'tenant_id': 'tenant-a'},
        ):
            with mock.patch.object(
                security_ops, 'export_events', return_value=content,
            ) as export:
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(request).get(request)
        export.assert_called_once_with({'tenant_id': 'tenant-a'}, {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'], 'text/csv; charset=utf-8',
        )
        self.assertEqual(
            response['Content-Disposition'],
            'attachment; filename="ai-security-events.csv"',
        )
        self.assertEqual(response['X-Export-Limit'], str(security_ops.EXPORT_LIMIT))
        self.assertEqual(response['X-Export-Rows'], '1')
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(
            response.content.decode('utf-8-sig'), content,
        )
        mirror.assert_called_once()
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'aiops.security.events.export')
        self.assertEqual(kwargs['severity'], 'info')
        self.assertEqual(kwargs['metadata'], {'row_count': 1})

    def test_export_passes_query_filters(self):
        request = _request()
        request.query_params = {
            'decision': 'block', 'classification': 'secret', 'search': 'req',
        }
        with mock.patch.object(
            AiSecurityEventExportView, 'netops_user', return_value={'tenant_id': 'tenant-a'},
        ):
            with mock.patch.object(
                security_ops, 'export_events', return_value=CSV_HEADER,
            ) as export:
                with mock.patch.object(security_views, 'mirror_event'):
                    self._view(request).get(request)
        filters = dict(export.call_args.args[1])
        self.assertEqual(filters['decision'], 'block')
        self.assertEqual(filters['classification'], 'secret')
        self.assertEqual(filters['search'], 'req')

    def test_header_only_export_reports_zero_rows(self):
        request = _request()
        with mock.patch.object(
            AiSecurityEventExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_events', return_value=CSV_HEADER,
            ):
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(request).get(request)
        self.assertEqual(response['X-Export-Rows'], '0')
        self.assertEqual(mirror.call_args.kwargs['metadata'], {'row_count': 0})

    def test_export_view_maps_engine_error(self):
        request = _request()
        with mock.patch.object(
            AiSecurityEventExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_events', side_effect=LookupError('not found'),
            ):
                with self.assertRaisesMessage(NotFound, 'not found'):
                    self._view(request).get(request)

    def test_export_view_maps_validation_error(self):
        request = _request()
        with mock.patch.object(
            AiSecurityEventExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_events',
                side_effect=ValueError('没有可导出的 AI 安全事件。'),
            ):
                with self.assertRaisesMessage(ValidationError, '没有可导出的 AI 安全事件'):
                    self._view(request).get(request)
