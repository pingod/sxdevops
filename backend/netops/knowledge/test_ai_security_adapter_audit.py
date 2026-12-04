"""AI 适配器边界审计的单元测试（只扫描临时目录，不访问真实网络）。"""
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import security_ops
from netops.knowledge.security_views import AiSecurityAdapterAuditView

MARKER = 'httpx.AsyncClient(timeout=5)'


def _write(base: Path, relative: str, text: str = "VALUE = 1\n") -> None:
    target = base / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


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
            reverse('netops-ai-security-adapter-audit'),
            '/api/netops/ai/security/adapter-audit/',
        )

    def test_requires_audit_view(self):
        self.assertEqual(
            AiSecurityAdapterAuditView.required_permissions, ('aiops.audit.view',),
        )


class AdapterAuditTests(SimpleTestCase):
    def test_default_root_points_to_engine_ai(self):
        self.assertTrue(security_ops._ADAPTER_AUDIT_ROOT.is_dir())
        self.assertEqual(security_ops._ADAPTER_AUDIT_ROOT.name, 'ai')
        self.assertEqual(security_ops._ADAPTER_AUDIT_ROOT.parent.name, 'engine')

    def test_passes_when_only_declared_boundaries_call_out(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            for allowed in security_ops.ADAPTER_AUDIT_BOUNDARIES:
                _write(base, allowed, MARKER)
            _write(base, 'tests/test_gateway.py', MARKER)
            _write(base, 'services/runtime.py')
            payload = security_ops.adapter_audit(base)
        self.assertEqual(payload['audit_version'], 'sec-adapter-audit.v1')
        self.assertEqual(payload['checked_root'], 'engine/ai')
        self.assertEqual(payload['decision'], 'PASS')
        self.assertEqual(payload['bypass_count'], 0)
        self.assertEqual(payload['bypass_paths'], [])
        self.assertEqual(
            payload['gateway_boundaries'],
            list(security_ops.ADAPTER_AUDIT_BOUNDARIES),
        )
        self.assertTrue(payload['generated_at'])

    def test_flags_direct_calls_outside_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            _write(base, 'gateway/llm_gateway.py', MARKER)
            _write(base, 'services/bad_adapter.py', MARKER)
            _write(base, 'providers/plain.py', 'requests.get("http://example")\n')
            _write(base, 'services/clean.py')
            _write(base, 'tests/test_bad.py', MARKER)
            payload = security_ops.adapter_audit(base)
        self.assertEqual(payload['decision'], 'REVIEW')
        self.assertEqual(payload['bypass_count'], 2)
        self.assertEqual(
            payload['bypass_paths'],
            ['providers/plain.py', 'services/bad_adapter.py'],
        )

    def test_paths_are_bounded_but_count_is_complete(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            for index in range(3):
                _write(base, f'services/adapter_{index}.py', MARKER)
            with mock.patch.object(security_ops, 'ADAPTER_AUDIT_MAX_PATHS', 2):
                payload = security_ops.adapter_audit(base)
        self.assertEqual(payload['bypass_count'], 3)
        self.assertEqual(len(payload['bypass_paths']), 2)

    def test_response_contains_no_source_text(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            _write(base, 'services/bad_adapter.py', f'SECRET_URL = "internal"\n{MARKER}\n')
            payload = security_ops.adapter_audit(base)
        serialized = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn('SECRET_URL', serialized)
        self.assertNotIn('internal', serialized)
        self.assertNotIn(MARKER, serialized)

    def test_missing_root_raises_lookup_error(self):
        with self.assertRaisesMessage(LookupError, 'AI 适配器目录不存在'):
            security_ops.adapter_audit('/nonexistent-adapter-root')


class AdapterAuditViewTests(SimpleTestCase):
    def _view(self, request):
        view = AiSecurityAdapterAuditView()
        view.request = request
        return view

    def test_returns_audit_payload(self):
        request = _request()
        payload = {'audit_version': 'sec-adapter-audit.v1', 'decision': 'PASS'}
        with mock.patch.object(
            security_ops, 'adapter_audit', return_value=payload,
        ) as audit:
            response = self._view(request).get(request)
        audit.assert_called_once_with()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)

    def test_maps_missing_root_to_404(self):
        request = _request()
        with mock.patch.object(
            security_ops, 'adapter_audit',
            side_effect=LookupError('AI 适配器目录不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, 'AI 适配器目录不存在'):
                self._view(request).get(request)
