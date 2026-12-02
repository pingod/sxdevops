"""配置模板测试用例单元测试（不连接真实数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_render_ops, template_service, template_test_ops
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'vendor': 'cisco',
    'platform_family': 'cisco_ios',
    'content': 'vlan {{ vlan_id }}',
    'current_version': '1.2',
    'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
}

TEST_ROW = {
    'id': 'test-1',
    'template_id': 'template-1',
    'template_version': '1.2',
    'name': 'VLAN 100 渲染',
    'parameters_json': json.dumps({'vlan_id': 100}),
    'expected_contains_json': json.dumps(['vlan 100']),
    'expected_not_contains_json': json.dumps([]),
    'expected_risk_level': '',
    'enabled': 1,
    'last_status': 'passed',
    'last_result_json': json.dumps({'success': True, 'failures': []}),
    'last_run_at': '2026-12-02T00:00:00+00:00',
    'created_by': 'sx-demo',
    'created_at': '2026-12-02T00:00:00+00:00',
    'updated_at': '2026-12-02T00:00:00+00:00',
}

RENDER_OK = {
    'success': True,
    'render_status': 'success',
    'rendered_output': 'vlan 100\n name core',
    'risk_level': 'none',
}


class _Cursor:
    def __init__(self, rows=None, row=None):
        self._rows = list(rows or [])
        self._row = row

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, *, tests=None, test_row=None):
        self.tests = list(tests or [])
        self.test_row = test_row
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        if 'FROM CONFIG_TEMPLATE_TESTS' in sql.upper():
            if 'WHERE ID = ? AND TEMPLATE_ID = ?' in sql.upper():
                return _Cursor(row=self.test_row)
            return _Cursor(rows=self.tests)
        return _Cursor()

    def commit(self):
        self.commits += 1


def _patches(render_result=None):
    return (
        mock.patch.object(template_service, 'get_template', return_value=dict(TEMPLATE)),
        mock.patch.object(template_service, '_schema_for', return_value=TEMPLATE['variable_schema']),
        mock.patch.object(
            template_render_ops, '_render',
            return_value=dict(render_result or RENDER_OK),
        ),
    )


class ListTests(SimpleTestCase):
    def test_items_project_whitelisted_fields(self):
        conn = _Conn(tests=[TEST_ROW])
        with mock.patch.object(template_service, 'get_template', return_value=dict(TEMPLATE)):
            result = template_test_ops.list_tests(conn, 'template-1')
        self.assertEqual(result['total'], 1)
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'template_id', 'template_version', 'name', 'parameters',
                'expected_contains', 'expected_not_contains', 'expected_risk_level',
                'enabled', 'last_status', 'last_result', 'last_run_at',
                'created_by', 'created_at', 'updated_at',
            },
        )
        self.assertEqual(item['parameters'], {'vlan_id': 100})
        self.assertEqual(item['expected_contains'], ['vlan 100'])
        self.assertTrue(item['enabled'])
        self.assertNotIn('parameters_json', item)

    def test_missing_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_test_ops.list_tests(_Conn(), 'missing')


class CreateTests(SimpleTestCase):
    def _call(self, payload, conn=None):
        conn = conn or _Conn()
        with mock.patch.object(template_service, 'get_template', return_value=dict(TEMPLATE)):
            return template_test_ops.create_test(
                conn, 'template-1', payload, {'username': 'sx-demo'},
            ), conn

    def test_create_inserts_and_commits(self):
        result, conn = self._call(
            {'name': 'VLAN 100', 'parameters': {'vlan_id': 100}, 'expected_contains': 'vlan 100'},
        )
        self.assertTrue(result['success'])
        self.assertTrue(result['id'])
        self.assertEqual(conn.commits, 1)
        insert_sql, insert_params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        self.assertIn('config_template_tests', insert_sql)
        self.assertIn('VLAN 100', insert_params)
        self.assertIn('["vlan 100"]', insert_params)

    def test_default_version_falls_back_to_current(self):
        _result, conn = self._call({'name': '默认版本', 'parameters': {}})
        _sql, params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        self.assertEqual(params[2], '1.2')

    def test_empty_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '名称不能为空'):
            self._call({'name': '  '})

    def test_parameters_must_be_object(self):
        with self.assertRaisesRegex(ValueError, 'JSON 对象'):
            self._call({'name': '坏参数', 'parameters': [1, 2]})

    def test_invalid_risk_level_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '风险等级'):
            self._call({'name': '坏风险', 'expected_risk_level': 'urgent'})

    def test_too_many_patterns_are_rejected(self):
        with self.assertRaisesRegex(ValueError, '最多 20 条'):
            self._call({'name': '太多断言', 'expected_contains': [f'line-{i}' for i in range(21)]})

    def test_patterns_accept_semicolon_string_and_dedupe(self):
        _result, conn = self._call(
            {'name': '去重', 'expected_contains': 'a; b ；a'},
        )
        _sql, params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        self.assertEqual(json.loads(params[5]), ['a', 'b'])


_MISSING = object()


class RunTests(SimpleTestCase):
    def _call(self, *, test_row=_MISSING, render_result=None):
        conn = _Conn(test_row=dict(TEST_ROW) if test_row is _MISSING else test_row)
        get_patch, schema_patch, render_patch = _patches(render_result)
        with get_patch, schema_patch, render_patch:
            result = template_test_ops.run_test(conn, 'template-1', 'test-1')
        return result, conn

    def test_passing_test_updates_status(self):
        result, conn = self._call()
        self.assertTrue(result['success'])
        self.assertEqual(result['render_status'], 'success')
        self.assertEqual(conn.commits, 1)
        update_sql, update_params = next(
            (sql, params) for sql, params in conn.statements if sql.strip().upper().startswith('UPDATE')
        )
        self.assertIn('config_template_tests', update_sql)
        self.assertEqual(update_params[0], 'passed')

    def test_missing_expected_text_fails(self):
        row = {**TEST_ROW, 'expected_contains_json': json.dumps(['vlan 999'])}
        result, _conn = self._call(test_row=row)
        self.assertFalse(result['success'])
        self.assertTrue(any('缺少期望文本' in item for item in result['failures']))

    def test_unexpected_text_fails(self):
        row = {**TEST_ROW, 'expected_not_contains_json': json.dumps(['name core'])}
        result, _conn = self._call(test_row=row)
        self.assertFalse(result['success'])
        self.assertTrue(any('不应出现文本' in item for item in result['failures']))

    def test_risk_mismatch_fails(self):
        row = {**TEST_ROW, 'expected_risk_level': 'high'}
        result, _conn = self._call(test_row=row)
        self.assertFalse(result['success'])
        self.assertTrue(any('风险等级期望' in item for item in result['failures']))

    def test_render_failure_fails_without_assertions(self):
        result, _conn = self._call(
            render_result={**RENDER_OK, 'success': False, 'render_status': 'render_error'},
        )
        self.assertFalse(result['success'])
        self.assertEqual(result['render_status'], 'render_error')

    def test_does_not_write_render_history(self):
        _result, conn = self._call()
        self.assertFalse(
            any('config_template_render_history' in sql for sql, _params in conn.statements)
        )

    def test_missing_test_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '测试用例不存在'):
            self._call(test_row=None)


class TestViewTests(SimpleTestCase):
    def _view(self):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(username='sx-demo', get_username=lambda: 'sx-demo'),
            data={},
            query_params={},
        )
        return view

    def test_list_returns_payload(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_test_ops, 'list_tests', return_value={'items': [], 'total': 0},
        ):
            response = view.template_tests(view.request, pk='template-1')
        self.assertEqual(response.data, {'items': [], 'total': 0})

    def test_create_returns_201(self):
        view = self._view()
        view.request.data = {'name': 'VLAN 100'}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch('netops.config.wave2_views.mirror_event'), mock.patch.object(
            template_test_ops, 'create_test',
            return_value={'id': 'test-2', 'success': True},
        ):
            response = view.add_template_test(view.request, pk='template-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'test-2')

    def test_create_maps_value_error_to_400(self):
        view = self._view()
        view.request.data = {'name': ''}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_test_ops, 'create_test', side_effect=ValueError('测试用例名称不能为空。'),
        ):
            with self.assertRaises(ValidationError):
                view.add_template_test(view.request, pk='template-1')

    def test_run_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_test_ops, 'run_test', side_effect=LookupError('模板测试用例不存在。'),
        ):
            with self.assertRaises(NotFound):
                view.run_template_test(view.request, pk='template-1', test_id='test-404')


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()
