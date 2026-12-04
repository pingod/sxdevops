"""AI 安全事件工单导出的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.ai.security import security_service
from netops.knowledge import security_ops, security_views
from netops.knowledge.security_views import AiSecurityIncidentExportView

CSV_HEADER = (
    'id,incident_type,severity,category,status,task_id,request_id,'
    'created_at,resolved_at\r\n'
)
CSV_ROW = (
    'inc_1,policy_violation,high,policy,open,task_1,req_1,'
    '2026-12-03T10:00:00+00:00,\r\n'
)


def _request():
    return SimpleNamespace(
        method='GET',
        query_params={},
        data={},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _row():
    return {
        'id': 'inc_1',
        'incident_type': 'policy_violation',
        'severity': 'high',
        'category': 'policy',
        'status': 'open',
        'task_id': 'task_1',
        'request_id': 'req_1',
        'created_at': '2026-12-03T10:00:00+00:00',
        'resolved_at': None,
    }


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-security-incidents-export'),
            '/api/netops/ai/security/incidents/export/',
        )

    def test_requires_audit_view(self):
        self.assertEqual(
            AiSecurityIncidentExportView.required_permissions, ('aiops.audit.view',),
        )


class IncidentExportOpsTests(SimpleTestCase):
    def test_export_uses_actor_tenant_and_filters(self):
        with mock.patch.object(
            security_service, 'list_security_incidents', return_value=[_row()],
        ) as rows:
            content = security_ops.export_incidents(
                {'tenant_id': 'tenant-a'},
                {'status': 'Resolved', 'severity': 'HIGH', 'search': ' req '},
            )
        rows.assert_called_once_with(
            tenant_id='tenant-a', status='resolved', severity='high',
            search='req', limit=security_ops.EXPORT_LIMIT, offset=0,
        )
        self.assertEqual(content, CSV_HEADER + CSV_ROW)

    def test_export_defaults_to_default_tenant_and_empty_filters(self):
        with mock.patch.object(
            security_service, 'list_security_incidents', return_value=[],
        ) as rows:
            content = security_ops.export_incidents({})
        rows.assert_called_once_with(
            tenant_id=security_ops.DEFAULT_TENANT, status=None, severity='',
            search='', limit=security_ops.EXPORT_LIMIT, offset=0,
        )
        self.assertEqual(content, CSV_HEADER)

    def test_export_rejects_invalid_status(self):
        with mock.patch.object(security_service, 'list_security_incidents') as rows:
            with self.assertRaisesMessage(ValueError, 'status 仅支持'):
                security_ops.export_incidents({}, {'status': 'closed'})
        rows.assert_not_called()


class IncidentExportViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityIncidentExportView()
        view.request = request
        return view

    def test_export_returns_csv_with_bom_and_headers(self):
        request = _request()
        content = CSV_HEADER + CSV_ROW
        with mock.patch.object(
            AiSecurityIncidentExportView, 'netops_user',
            return_value={'tenant_id': 'tenant-a'},
        ):
            with mock.patch.object(
                security_ops, 'export_incidents', return_value=content,
            ) as export:
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(request).get(request)
        export.assert_called_once_with({'tenant_id': 'tenant-a'}, {})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertEqual(
            response['Content-Disposition'],
            'attachment; filename="ai-security-incidents.csv"',
        )
        self.assertEqual(response['X-Export-Limit'], str(security_ops.EXPORT_LIMIT))
        self.assertEqual(response['X-Export-Rows'], '1')
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        self.assertEqual(response.content.decode('utf-8-sig'), content)
        mirror.assert_called_once()
        kwargs = mirror.call_args.kwargs
        self.assertEqual(kwargs['action'], 'aiops.security.incidents.export')
        self.assertEqual(kwargs['severity'], 'info')
        self.assertEqual(kwargs['metadata'], {'row_count': 1})

    def test_export_passes_query_filters(self):
        request = _request()
        request.query_params = {
            'status': 'resolved', 'severity': 'critical', 'search': 'inc',
        }
        with mock.patch.object(
            AiSecurityIncidentExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_incidents', return_value=CSV_HEADER,
            ) as export:
                with mock.patch.object(security_views, 'mirror_event'):
                    self._view(request).get(request)
        self.assertEqual(dict(export.call_args.args[1]), request.query_params)

    def test_header_only_export_reports_zero_rows(self):
        request = _request()
        with mock.patch.object(
            AiSecurityIncidentExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_incidents', return_value=CSV_HEADER,
            ):
                with mock.patch.object(security_views, 'mirror_event') as mirror:
                    response = self._view(request).get(request)
        self.assertEqual(response['X-Export-Rows'], '0')
        self.assertEqual(mirror.call_args.kwargs['metadata'], {'row_count': 0})

    def test_export_view_maps_engine_error(self):
        request = _request()
        with mock.patch.object(
            AiSecurityIncidentExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_incidents',
                side_effect=LookupError('not found'),
            ):
                with self.assertRaisesMessage(NotFound, 'not found'):
                    self._view(request).get(request)

    def test_export_view_maps_validation_error(self):
        request = _request()
        with mock.patch.object(
            AiSecurityIncidentExportView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                security_ops, 'export_incidents',
                side_effect=ValueError('status 仅支持 open/investigating/resolved。'),
            ):
                with self.assertRaisesMessage(ValidationError, 'status 仅支持'):
                    self._view(request).get(request)
