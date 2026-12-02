"""AI Prompt 中心接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import prompt_ops, prompt_views
from netops.knowledge.prompt_views import PromptViewSet


@contextmanager
def _connection(conn):
    yield conn


class _Result:
    def __init__(self, rows=None, row=None):
        self._rows = list(rows or [])
        self._row = row

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._row


class _FakeConn:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        self.calls.append((normalized, list(params or [])))
        return self.handler(normalized, list(params or []))

    def commit(self):
        self.commits += 1


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _prompt_row(**overrides):
    values = {
        'id': 'prompt-1', 'code': 'COMMAND_EXPLAIN', 'name': '命令解释',
        'scene': 'command_explain', 'vendor': 'all', 'platform': 'all',
        'system_prompt': 'system', 'user_prompt_template': 'user',
        'output_schema': '{}', 'temperature': 0.2, 'max_tokens': 2048,
        'version': 1, 'enabled': 1, 'created_by': 'system',
        'created_at': '2026-12-02T00:00:00+00:00',
        'updated_at': '2026-12-02T00:00:00+00:00',
    }
    values.update(overrides)
    return values


class PromptRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-ai-prompt-list'), '/api/netops/ai/prompts/')
        self.assertEqual(
            reverse('netops-ai-prompt-detail', kwargs={'pk': 'p1'}),
            '/api/netops/ai/prompts/p1/',
        )
        self.assertEqual(
            reverse('netops-ai-prompt-versions', kwargs={'pk': 'p1'}),
            '/api/netops/ai/prompts/p1/versions/',
        )
        self.assertEqual(
            reverse('netops-ai-prompt-publish', kwargs={'pk': 'p1'}),
            '/api/netops/ai/prompts/p1/publish/',
        )
        self.assertEqual(
            reverse('netops-ai-prompt-audit', kwargs={'pk': 'p1'}),
            '/api/netops/ai/prompts/p1/audit/',
        )
        self.assertEqual(
            reverse('netops-ai-prompt-seed'), '/api/netops/ai/prompts/seed/',
        )

    def test_permissions_split_read_and_write(self):
        self.assertEqual(PromptViewSet.rbac_permissions['list'], 'netops.knowledge.view')
        self.assertEqual(
            PromptViewSet.rbac_permissions['create'], 'netops.knowledge.manage',
        )
        self.assertEqual(
            PromptViewSet.rbac_permissions['publish'], 'netops.knowledge.manage',
        )
        self.assertEqual(
            PromptViewSet.rbac_permissions['versions'], 'netops.knowledge.view',
        )


class PromptValidationTests(SimpleTestCase):
    def test_filters_default(self):
        filters = prompt_ops.normalize_filters({})
        self.assertEqual(filters['page'], 1)
        self.assertEqual(filters['page_size'], 20)
        self.assertIsNone(filters['enabled'])

    def test_filters_parse_enabled_and_cap_page_size(self):
        filters = prompt_ops.normalize_filters({'enabled': 'false', 'page_size': '999'})
        self.assertFalse(filters['enabled'])
        self.assertEqual(filters['page_size'], 200)

    def test_filters_reject_bad_page(self):
        with self.assertRaises(ValueError):
            prompt_ops.normalize_filters({'page': 'abc'})

    def test_payload_requires_code_and_prompts(self):
        with self.assertRaises(ValueError):
            prompt_ops.normalize_payload({'name': 'x'})
        with self.assertRaises(ValueError):
            prompt_ops.normalize_payload({
                'code': 'lower_case', 'name': 'x', 'scene': 's',
                'system_prompt': 'a', 'user_prompt_template': 'b',
            })
        with self.assertRaises(ValueError):
            prompt_ops.normalize_payload({
                'code': 'OK_CODE', 'name': 'x', 'scene': 's',
                'system_prompt': 'a', 'user_prompt_template': 'b',
                'output_schema': 'not-json',
            })

    def test_payload_normalizes_defaults(self):
        payload = prompt_ops.normalize_payload({
            'code': 'OK_CODE', 'name': '名字', 'scene': 'scene',
            'system_prompt': 'sys', 'user_prompt_template': 'user',
        })
        self.assertEqual(payload['vendor'], 'all')
        self.assertEqual(payload['platform'], 'all')
        self.assertEqual(payload['output_schema'], '{}')
        self.assertEqual(payload['temperature'], 0.2)
        self.assertEqual(payload['max_tokens'], 2048)
        self.assertTrue(payload['enabled'])

    def test_partial_payload_only_keeps_submitted_keys(self):
        payload = prompt_ops.normalize_payload({'name': '新名字'}, partial=True)
        self.assertEqual(payload, {'name': '新名字'})


class PromptQueryTests(SimpleTestCase):
    def test_list_filters_scene_and_keyword(self):
        calls = []

        def handler(sql, params):
            calls.append((sql, params))
            if sql.startswith('SELECT COUNT'):
                return _Result(row={'cnt': 1})
            return _Result(rows=[_prompt_row()])

        conn = _FakeConn(handler)
        payload = prompt_ops.list_prompts(
            conn, prompt_ops.normalize_filters({'scene': 'command_explain', 'keyword': 'cmd'}),
        )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['code'], 'COMMAND_EXPLAIN')
        self.assertTrue(payload['items'][0]['enabled'])
        count_sql, count_params = calls[0]
        self.assertIn('scene = ?', count_sql)
        self.assertIn('ILIKE ?', count_sql)
        self.assertEqual(count_params[0], 'command_explain')
        self.assertEqual(calls[1][1][-2:], [20, 0])

    def test_get_prompt_missing_returns_none(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        self.assertIsNone(prompt_ops.get_prompt(conn, 'missing'))

    def test_create_rejects_duplicate_code(self):
        conn = _FakeConn(lambda sql, params: _Result(row=_prompt_row()))
        with self.assertRaises(ValueError):
            prompt_ops.create_prompt(conn, {
                'code': 'COMMAND_EXPLAIN', 'name': 'x', 'scene': 's',
                'system_prompt': 'a', 'user_prompt_template': 'b',
            }, 'tester')

    def test_create_inserts_prompt_and_version(self):
        state = {'prompt': None}

        def handler(sql, params):
            if sql.startswith('SELECT') and 'FROM ai_prompt WHERE code' in sql:
                return _Result(row=state['prompt'])
            if sql.startswith('INSERT INTO ai_prompt_version'):
                return _Result()
            if sql.startswith('INSERT INTO ai_prompt ('):
                state['prompt'] = _prompt_row(id=params[0], code=params[1])
                return _Result()
            if sql.startswith('INSERT INTO ai_prompt_version'):
                return _Result()
            if sql.startswith('SELECT') and 'FROM ai_prompt WHERE id' in sql:
                return _Result(row=state['prompt'])
            return _Result()

        conn = _FakeConn(handler)
        item = prompt_ops.create_prompt(conn, {
            'code': 'NEW_SCENE', 'name': '新场景', 'scene': 'new_scene',
            'system_prompt': 'sys', 'user_prompt_template': 'user',
        }, 'tester')
        self.assertEqual(item['code'], 'NEW_SCENE')
        inserts = [sql for sql, _ in conn.calls if sql.startswith('INSERT')]
        self.assertEqual(len(inserts), 2)
        version_params = [
            params for sql, params in conn.calls
            if sql.startswith('INSERT INTO ai_prompt_version')
        ][0]
        self.assertEqual(version_params[2], 1)
        self.assertEqual(version_params[11], 'create')

    def test_update_bumps_version_and_rejects_code_change(self):
        current = _prompt_row()

        def handler(sql, params):
            if sql.startswith('SELECT') and 'FROM ai_prompt WHERE id' in sql:
                return _Result(row=current)
            if sql.startswith('SELECT MAX(version)'):
                return _Result(row={'max_version': 3})
            return _Result()

        conn = _FakeConn(handler)
        with self.assertRaises(ValueError):
            prompt_ops.update_prompt(conn, 'prompt-1', {'code': 'OTHER'}, 'tester')

        conn = _FakeConn(handler)
        item = prompt_ops.update_prompt(
            conn, 'prompt-1', {'name': '新名字'}, 'tester', change_reason='调整',
        )
        update_calls = [params for sql, params in conn.calls if sql.startswith('UPDATE ai_prompt SET')]
        self.assertEqual(update_calls[0][9], 4)
        version_params = [
            params for sql, params in conn.calls
            if sql.startswith('INSERT INTO ai_prompt_version')
        ][0]
        self.assertEqual(version_params[2], 4)
        self.assertEqual(version_params[10], '调整')
        self.assertEqual(version_params[11], 'update')

    def test_publish_restores_version(self):
        current = _prompt_row(version=5)
        version_row = {
            'id': 'pv-2', 'prompt_id': 'prompt-1', 'version': 2,
            'system_prompt': 'old sys', 'user_prompt_template': 'old user',
            'output_schema': '{}', 'temperature': 0.1, 'max_tokens': 1024,
            'created_by': 'tester', 'created_at': '2026-12-01T00:00:00+00:00',
            'change_reason': '', 'change_type': 'update', 'restored_from_version': None,
        }

        def handler(sql, params):
            if 'MAX(version)' in sql:
                return _Result(row={'max_version': 5})
            if sql.startswith('SELECT') and 'FROM ai_prompt WHERE id' in sql:
                return _Result(row=current)
            if sql.startswith('SELECT') and 'FROM ai_prompt_version' in sql:
                return _Result(row=version_row)
            return _Result()

        conn = _FakeConn(handler)
        item = prompt_ops.publish_version(conn, 'prompt-1', 2, 'tester')
        self.assertEqual(item['version'], 5)
        update_params = [
            params for sql, params in conn.calls if sql.startswith('UPDATE ai_prompt SET')
        ][0]
        self.assertEqual(update_params[5], 6)
        version_params = [
            params for sql, params in conn.calls
            if sql.startswith('INSERT INTO ai_prompt_version')
        ][0]
        self.assertEqual(version_params[11], 'publish')
        self.assertEqual(version_params[12], 2)
        self.assertEqual(version_params[3], 'old sys')

    def test_publish_missing_version_returns_none(self):
        current = _prompt_row()

        def handler(sql, params):
            if sql.startswith('SELECT') and 'FROM ai_prompt WHERE id' in sql:
                return _Result(row=current)
            return _Result(row=None)

        self.assertIsNone(prompt_ops.publish_version(_FakeConn(handler), 'prompt-1', 9, 'tester'))

    def test_seed_skips_existing_and_counts_new(self):
        from netops.engine.ai.prompts.manager import SEED_PROMPTS

        existing = {SEED_PROMPTS[0]['code']}

        def handler(sql, params):
            if 'FROM ai_prompt WHERE code' in sql:
                return _Result(row=_prompt_row() if params[0] in existing else None)
            return _Result()

        conn = _FakeConn(handler)
        inserted = prompt_ops.seed_prompts(conn)
        self.assertEqual(inserted, len(SEED_PROMPTS) - 1)

    def test_list_audit_clamps_limit(self):
        conn = _FakeConn(lambda sql, params: _Result(rows=[]))
        prompt_ops.list_audit(conn, 'prompt-1', 1000)
        self.assertEqual(conn.calls[0][1][-1], 100)


class PromptViewTests(SimpleTestCase):
    def test_list_returns_payload(self):
        conn = _FakeConn(
            lambda sql, params: (
                _Result(row={'cnt': 0}) if sql.startswith('SELECT COUNT') else _Result(rows=[])
            ),
        )
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)):
            response = PromptViewSet().list(_request(method='GET'))
        self.assertEqual(response.data['total'], 0)
        self.assertEqual(response.data['page'], 1)

    def test_retrieve_includes_versions(self):
        conn = _FakeConn(
            lambda sql, params: (
                _Result(row=_prompt_row())
                if 'FROM ai_prompt WHERE id' in sql
                else _Result(rows=[])
            ),
        )
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)):
            response = PromptViewSet().retrieve(_request(method='GET'), pk='prompt-1')
        self.assertEqual(response.data['code'], 'COMMAND_EXPLAIN')
        self.assertEqual(response.data['versions'], [])

    def test_retrieve_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        conn = _FakeConn(lambda sql, params: _Result(row=None))
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)):
            with self.assertRaises(NotFound):
                PromptViewSet().retrieve(_request(method='GET'), pk='missing')

    def test_create_commits_and_mirrors(self):
        state = {}

        def handler(sql, params):
            if 'FROM ai_prompt WHERE code' in sql:
                return _Result(row=state.get('prompt'))
            if sql.startswith('INSERT INTO ai_prompt_version'):
                return _Result()
            if sql.startswith('INSERT INTO ai_prompt ('):
                state['prompt'] = _prompt_row(id=params[0], code=params[1])
                return _Result()
            if 'FROM ai_prompt WHERE id' in sql:
                return _Result(row=state.get('prompt'))
            return _Result()

        conn = _FakeConn(handler)
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(prompt_views, 'mirror_event') as mirror:
            response = PromptViewSet().create(_request({
                'code': 'NEW_SCENE', 'name': '新场景', 'scene': 'new_scene',
                'system_prompt': 'sys', 'user_prompt_template': 'user',
            }))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.prompt.create')

    def test_publish_requires_integer_version(self):
        from rest_framework.exceptions import ValidationError

        with self.assertRaises(ValidationError):
            PromptViewSet().publish(_request({'version': 'x'}), pk='prompt-1')

    def test_publish_missing_returns_404(self):
        from rest_framework.exceptions import NotFound

        conn = _FakeConn(
            lambda sql, params: (
                _Result(row=_prompt_row()) if 'FROM ai_prompt WHERE id' in sql else _Result(row=None)
            ),
        )
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)):
            with self.assertRaises(NotFound):
                PromptViewSet().publish(_request({'version': 2}), pk='prompt-1')

    def test_seed_commits_and_mirrors(self):
        conn = _FakeConn(lambda sql, params: _Result())
        with mock.patch.object(prompt_views, 'engine_connection', return_value=_connection(conn)), \
                mock.patch.object(prompt_ops, 'seed_prompts', return_value=3), \
                mock.patch.object(prompt_views, 'mirror_event') as mirror:
            response = PromptViewSet().seed(_request({}))
        self.assertEqual(response.data['inserted'], 3)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.prompt.seed')
