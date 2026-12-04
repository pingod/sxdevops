"""Prompt 复制与版本对比的单元测试（不访问真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.knowledge import prompt_ops, prompt_views
from netops.knowledge.prompt_views import PromptViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Conn:
    def __init__(self, prompt=None, code_prompt=None, versions=None, created_row=None):
        self.prompt = prompt
        self.code_prompt = code_prompt
        self.versions = list(versions or [])
        self.created_row = created_row
        self.last_insert_id = ''
        self.writes = []
        self.committed = False

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if 'FROM ai_prompt WHERE id = ?' in text:
            if self.created_row and params and params[0] == self.last_insert_id:
                return _Result([self.created_row])
            return _Result([self.prompt] if self.prompt else [])
        if 'FROM ai_prompt WHERE code = ?' in text:
            return _Result([self.code_prompt] if self.code_prompt else [])
        if text.startswith('INSERT INTO ai_prompt '):
            self.last_insert_id = params[0]
            self.writes.append(('prompt', tuple(params)))
            return _Result()
        if text.startswith('INSERT INTO ai_prompt_version'):
            self.writes.append(('version', tuple(params)))
            return _Result()
        if 'FROM ai_prompt_version WHERE prompt_id = ? AND version IN' in text:
            return _Result(self.versions)
        return _Result()

    def commit(self):
        self.committed = True


@contextmanager
def _connection(conn):
    yield conn


def _request(method='GET', data=None, query_params=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=query_params or {},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


def _prompt(**overrides):
    payload = {
        'id': 'prompt_src', 'code': 'SRC_PROMPT', 'name': '源 Prompt',
        'scene': 'command_explain', 'vendor': 'all', 'platform': 'all',
        'system_prompt': 'You are a network assistant.',
        'user_prompt_template': 'Explain {{command}}',
        'output_schema': '{}', 'temperature': 0.2, 'max_tokens': 2048,
        'version': 3, 'enabled': 1, 'created_by': 'alice',
        'created_at': '2026-12-01T00:00:00+00:00',
        'updated_at': '2026-12-04T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


def _version(version, **overrides):
    payload = {
        'id': f'pv_{version}', 'prompt_id': 'prompt_src', 'version': version,
        'system_prompt': 'You are a network assistant.',
        'user_prompt_template': 'Explain {{command}}', 'output_schema': '{}',
        'temperature': 0.2, 'max_tokens': 2048, 'created_by': 'alice',
        'created_at': '2026-12-04T00:00:00+00:00',
        'change_reason': '', 'change_type': 'update', 'restored_from_version': None,
    }
    payload.update(overrides)
    return payload


class RouteTests(SimpleTestCase):
    def test_route_reverse(self):
        self.assertEqual(
            reverse('netops-ai-prompt-copy', kwargs={'pk': 'prompt_1'}),
            '/api/netops/ai/prompts/prompt_1/copy/',
        )
        self.assertEqual(
            reverse('netops-ai-prompt-compare', kwargs={'pk': 'prompt_1'}),
            '/api/netops/ai/prompts/prompt_1/versions/compare/',
        )

    def test_permissions(self):
        self.assertEqual(PromptViewSet.rbac_permissions['copy'], 'netops.knowledge.manage')
        self.assertEqual(PromptViewSet.rbac_permissions['compare'], 'netops.knowledge.view')


class CopyTests(SimpleTestCase):
    def test_missing_source_returns_none(self):
        self.assertIsNone(prompt_ops.copy_prompt(_Conn(), 'missing', {'code': 'NEW'}, 'alice'))

    def test_invalid_code(self):
        with self.assertRaisesMessage(ValueError, '大写字母开头'):
            prompt_ops.copy_prompt(_Conn(prompt=_prompt()), 'prompt_src', {'code': 'bad'}, 'alice')

    def test_duplicate_code(self):
        conn = _Conn(prompt=_prompt(), code_prompt={'id': 'prompt_other'})
        with self.assertRaisesMessage(FileExistsError, '已存在'):
            prompt_ops.copy_prompt(conn, 'prompt_src', {'code': 'EXISTING'}, 'alice')
        self.assertEqual(conn.writes, [])

    def test_copy_creates_v1(self):
        created = _prompt(id='prompt_new', code='NEW_PROMPT', name='新 Prompt', version=1)
        conn = _Conn(prompt=_prompt(), created_row=created)
        result = prompt_ops.copy_prompt(
            conn, 'prompt_src', {'code': 'NEW_PROMPT', 'name': '新 Prompt'},
            'alice', change_reason='派生副本',
        )
        self.assertEqual(result['code'], 'NEW_PROMPT')
        kind, params = conn.writes[0]
        self.assertEqual(kind, 'prompt')
        self.assertEqual(params[1], 'NEW_PROMPT')
        self.assertEqual(params[2], '新 Prompt')
        self.assertEqual(params[3], 'command_explain')
        self.assertEqual(params[9], 0.2)
        self.assertEqual(params[10], 2048)
        kind, version_params = conn.writes[1]
        self.assertEqual(kind, 'version')
        self.assertEqual(version_params[2], 1)
        self.assertEqual(version_params[10], '派生副本')
        self.assertEqual(version_params[11], 'copy')

    def test_copy_default_name(self):
        created = _prompt(id='prompt_new', code='NEW_PROMPT', name='源 Prompt (Copy)')
        conn = _Conn(prompt=_prompt(), created_row=created)
        prompt_ops.copy_prompt(conn, 'prompt_src', {'code': 'NEW_PROMPT'}, 'alice')
        _, params = conn.writes[0]
        self.assertEqual(params[2], '源 Prompt (Copy)')


class CompareTests(SimpleTestCase):
    def test_invalid_numbers(self):
        for left, right in (('x', '2'), ('0', '2'), (None, '2')):
            with self.assertRaisesMessage(ValueError, 'left_version'):
                prompt_ops.compare_versions(_Conn(), 'prompt_src', left, right)

    def test_missing_version(self):
        conn = _Conn(versions=[_version(1)])
        with self.assertRaisesMessage(LookupError, '版本不存在'):
            prompt_ops.compare_versions(conn, 'prompt_src', 1, 2)

    def test_compare_reports_diff(self):
        conn = _Conn(versions=[
            _version(1),
            _version(
                2,
                system_prompt='You are a strict network assistant.',
                temperature=0.5,
            ),
        ])
        payload = prompt_ops.compare_versions(conn, 'prompt_src', 1, 2)
        self.assertEqual(payload['left']['version'], 1)
        self.assertEqual(payload['right']['version'], 2)
        self.assertEqual(
            payload['changed_fields'], ['system_prompt', 'temperature'],
        )
        diff = payload['diff']['system_prompt']
        self.assertTrue(diff[0].startswith('--- v1'))
        self.assertTrue(diff[1].startswith('+++ v2'))
        self.assertIn('-You are a network assistant.', diff)
        self.assertIn('+You are a strict network assistant.', diff)
        self.assertNotIn('user_prompt_template', payload['diff'])

    def test_same_version_has_no_changes(self):
        conn = _Conn(versions=[_version(2), _version(2)])
        payload = prompt_ops.compare_versions(conn, 'prompt_src', 2, 2)
        self.assertEqual(payload['changed_fields'], [])
        self.assertEqual(payload['diff'], {})


class ViewTests(SimpleTestCase):
    def _view(self):
        view = PromptViewSet()
        view.request = _request()
        return view

    def _actor(self):
        return mock.patch.object(PromptViewSet, 'netops_user', return_value={'username': 'alice'})

    def test_copy_view(self):
        request = _request('POST', {'code': 'NEW_PROMPT'})
        conn = _Conn(prompt=_prompt(), created_row=_prompt(id='prompt_new', code='NEW_PROMPT'))
        with mock.patch.object(prompt_views, 'engine_connection', lambda: _connection(conn)), \
                mock.patch.object(prompt_views, 'mirror_event') as mirror, self._actor():
            response = self._view().copy(request, pk='prompt_src')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(conn.committed)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.prompt.copy')

    def test_copy_missing_maps_404(self):
        request = _request('POST', {'code': 'NEW_PROMPT'})
        with mock.patch.object(prompt_views, 'engine_connection', lambda: _connection(_Conn())), \
                self._actor():
            with self.assertRaises(NotFound):
                self._view().copy(request, pk='missing')

    def test_copy_duplicate_maps_409(self):
        request = _request('POST', {'code': 'EXISTING'})
        conn = _Conn(prompt=_prompt(), code_prompt={'id': 'prompt_other'})
        with mock.patch.object(prompt_views, 'engine_connection', lambda: _connection(conn)), \
                self._actor():
            with self.assertRaises(NetopsConflict):
                self._view().copy(request, pk='prompt_src')

    def test_compare_view_validation(self):
        request = _request(query_params={})
        conn = _Conn(prompt=_prompt())
        with mock.patch.object(prompt_views, 'engine_connection', lambda: _connection(conn)), \
                self._actor():
            with self.assertRaisesMessage(ValidationError, 'left_version'):
                self._view().compare(request, pk='prompt_src')

    def test_compare_view_success(self):
        request = _request(query_params={'left_version': '1', 'right_version': '2'})
        conn = _Conn(prompt=_prompt(), versions=[_version(1), _version(2)])
        with mock.patch.object(prompt_views, 'engine_connection', lambda: _connection(conn)), \
                self._actor():
            response = self._view().compare(request, pk='prompt_src')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['left']['version'], 1)
