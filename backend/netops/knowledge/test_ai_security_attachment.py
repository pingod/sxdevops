"""AI 附件安全预检的单元测试（不访问 nexora 数据库、模型或外部服务）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services import document_security_scan
from netops.knowledge import security_ops
from netops.knowledge.security_views import AiSecurityAttachmentCheckView


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='auditor', get_username=lambda: 'auditor'),
    )


def _scan_result(*, quarantined=False, reasons=()):
    return SimpleNamespace(quarantined=quarantined, reason_codes=tuple(reasons))


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ai-security-attachment-check'),
            '/api/netops/ai/security/attachment-check/',
        )

    def test_requires_chat_analyze(self):
        self.assertEqual(
            AiSecurityAttachmentCheckView.required_permissions,
            ('aiops.chat.analyze',),
        )


class AttachmentScanTests(SimpleTestCase):
    def test_clean_text_is_allowed(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=_scan_result(),
        ) as scan:
            payload = security_ops.scan_attachment({'text': 'hello', 'format': 'txt'})
        self.assertEqual(scan.call_count, 1)
        document = scan.call_args.args[0]
        self.assertEqual(document.format, 'txt')
        self.assertEqual(document.text, 'hello')
        self.assertEqual(payload['decision'], 'ALLOW')
        self.assertEqual(payload['classification'], 'INTERNAL')
        self.assertEqual(payload['reason_codes'], [])
        self.assertIn('通过', payload['user_message'])
        self.assertNotIn('hello', str(payload))

    def test_quarantined_text_is_blocked(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=_scan_result(quarantined=True, reasons=['SECRET_KEY', 'PII']),
        ):
            payload = security_ops.scan_attachment({'text': 'secret'})
        self.assertEqual(payload['decision'], 'BLOCK')
        self.assertEqual(payload['classification'], 'SECRET')
        self.assertEqual(payload['reason_codes'], ['SECRET_KEY', 'PII'])

    def test_reason_codes_without_quarantine_are_minimized(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=_scan_result(reasons=['EMAIL']),
        ):
            payload = security_ops.scan_attachment({'text': 'mail'})
        self.assertEqual(payload['decision'], 'MINIMIZE')
        self.assertEqual(payload['classification'], 'INTERNAL')
        self.assertEqual(payload['reason_codes'], ['EMAIL'])

    def test_default_format_and_lowercasing(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=_scan_result(),
        ) as scan:
            security_ops.scan_attachment({'text': 'x'})
            self.assertEqual(scan.call_args.args[0].format, 'txt')
            security_ops.scan_attachment({'text': 'x', 'format': ' MARKDOWN '})
            self.assertEqual(scan.call_args.args[0].format, 'markdown')

    def test_oversized_attachment_is_blocked_without_scanning(self):
        text = 'a' * (security_ops.MAX_ATTACHMENT_BYTES + 1)
        with mock.patch.object(document_security_scan, 'scan_document_security') as scan:
            payload = security_ops.scan_attachment({'text': text})
        scan.assert_not_called()
        self.assertEqual(payload['decision'], 'BLOCK')
        self.assertEqual(payload['reason_code'], 'ATTACHMENT_TOO_LARGE')

    def test_scanner_failure_is_blocked(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            side_effect=RuntimeError('internal detail'),
        ):
            payload = security_ops.scan_attachment({'text': 'x'})
        self.assertEqual(payload['decision'], 'BLOCK')
        self.assertEqual(payload['classification'], 'SECRET')
        self.assertEqual(payload['reason_codes'], ['ATTACHMENT_SCAN_FAILED'])
        self.assertNotIn('internal detail', str(payload))

    def test_invalid_text_and_format_are_rejected(self):
        with mock.patch.object(document_security_scan, 'scan_document_security') as scan:
            with self.assertRaisesMessage(ValueError, 'text 必须是字符串'):
                security_ops.scan_attachment({'text': ['x']})
            with self.assertRaisesMessage(ValueError, 'format 必须为'):
                security_ops.scan_attachment({
                    'text': 'x', 'format': 'f' * (security_ops.MAX_ATTACHMENT_FORMAT + 1),
                })
        scan.assert_not_called()

    def test_reason_codes_are_bounded(self):
        reasons = [f'CODE_{index}' for index in range(40)]
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=_scan_result(reasons=reasons),
        ):
            payload = security_ops.scan_attachment({'text': 'x'})
        self.assertEqual(
            len(payload['reason_codes']), security_ops.MAX_ATTACHMENT_REASONS,
        )

    def test_empty_result_degrades_to_allow(self):
        with mock.patch.object(
            document_security_scan, 'scan_document_security',
            return_value=SimpleNamespace(),
        ):
            payload = security_ops.scan_attachment({'text': 'x'})
        self.assertEqual(payload['decision'], 'ALLOW')
        self.assertEqual(payload['reason_codes'], [])


class AttachmentViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityAttachmentCheckView()
        view.request = request
        return view

    def test_view_returns_payload(self):
        request = _request({'text': 'hello'})
        payload = {'decision': 'ALLOW', 'classification': 'INTERNAL', 'reason_codes': []}
        with mock.patch.object(
            security_ops, 'scan_attachment', return_value=payload,
        ) as scan:
            response = self._view(request).post(request)
        scan.assert_called_once_with({'text': 'hello'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)

    def test_view_maps_validation_error(self):
        request = _request({'text': ['x']})
        with mock.patch.object(
            security_ops, 'scan_attachment', side_effect=ValueError('text 必须是字符串。'),
        ):
            with self.assertRaisesMessage(ValidationError, 'text 必须是字符串'):
                self._view(request).post(request)
