"""配置模板版本对比与复制单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_service, template_version_ops
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'code': 'vlan-base',
    'type': 'Jinja2',
    'category': 'switch',
    'vendor': 'cisco',
    'platform_family': 'cisco_ios',
    'software_version': '17.9',
    'description': '基础 VLAN',
    'content': 'vlan {{ vlan_id }}\n name core',
    'rollback': 'no vlan {{ vlan_id }}',
    'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
    'example_values': {'vlan_id': 100},
    'tags': ['vlan'],
    'usage_notes': '按站点使用',
    'risk_notes': '',
    'current_version': '1.2',
}

VERSION_OLD = {
    'version': '1.1',
    'content': 'vlan {{ vlan_id }}\n name old',
    'source': 'vlan {{ vlan_id }}\n name old',
}

VERSION_NEW = {
    'version': '1.2',
    'content': 'vlan {{ vlan_id }}\n name core',
    'source': 'vlan {{ vlan_id }}\n name core',
}

COMPATIBILITY_ROW = {
    'vendor': 'cisco',
    'platform': 'cisco_ios',
    'model_pattern': 'C9*',
    'min_version': '17.6',
    'max_version': '',
    'required_capabilities_json': '[]',
    'excluded_versions_json': '[]',
}


class _Cursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _Conn:
    def __init__(self, compatibility=None):
        self.compatibility = list(compatibility or [])
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        if 'config_template_compatibility' in sql and sql.strip().upper().startswith('SELECT'):
            return _Cursor(self.compatibility)
        return _Cursor()

    def commit(self):
        self.commits += 1


class DiffTests(SimpleTestCase):
    def _call(self, params, *, versions=None, conn=None):
        versions = versions if versions is not None else [VERSION_OLD, VERSION_NEW]
        conn = conn or _Conn()

        def fake_get_version(_conn, _template_id, version):
            for item in versions:
                if item['version'] == version:
                    return dict(item)
            raise LookupError('模板版本不存在')

        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, 'get_version', side_effect=fake_get_version,
        ):
            return template_version_ops.diff_versions(conn, 'template-1', params)

    def test_diff_counts_added_and_removed(self):
        result = self._call({'from_version': '1.1', 'to_version': '1.2'})
        self.assertEqual(result['from_version'], '1.1')
        self.assertEqual(result['to_version'], '1.2')
        self.assertEqual(result['summary'], {'added': 1, 'removed': 1})
        self.assertTrue(any(line.startswith('--- ') for line in result['diff']))
        self.assertTrue(any('name core' in line for line in result['diff']))

    def test_same_version_returns_empty_diff(self):
        result = self._call({'from_version': '1.2', 'to_version': '1.2'})
        self.assertEqual(result['diff'], [])
        self.assertEqual(result['summary'], {'added': 0, 'removed': 0})

    def test_accepts_short_parameter_names(self):
        result = self._call({'from': '1.1', 'to': '1.2'})
        self.assertEqual(result['from_version'], '1.1')

    def test_missing_versions_are_rejected(self):
        for params in ({}, {'from_version': '1.1'}, {'to_version': '1.2'}):
            with self.assertRaisesRegex(ValueError, '不能为空'):
                self._call(params)

    def test_unknown_version_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '模板版本不存在'):
            self._call({'from_version': '9.9', 'to_version': '1.2'})

    def test_missing_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_version_ops.diff_versions(
                    _Conn(), 'missing',
                    {'from_version': '1.1', 'to_version': '1.2'},
                )

    def test_uses_source_when_content_missing(self):
        versions = [
            {'version': '1.1', 'source': 'a\nb'},
            {'version': '1.2', 'source': 'a\nc'},
        ]
        result = self._call(
            {'from_version': '1.1', 'to_version': '1.2'}, versions=versions,
        )
        self.assertEqual(result['summary'], {'added': 1, 'removed': 1})


class CopyTests(SimpleTestCase):
    def _call(self, payload=None, *, conn=None):
        conn = conn or _Conn(compatibility=[COMPATIBILITY_ROW])
        captured = {}

        def fake_create(_conn, data, actor=''):
            captured.update({'data': data, 'actor': actor})
            return {'id': 'new-template-1', 'version': '1.0'}

        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, 'create_template', side_effect=fake_create,
        ):
            result = template_version_ops.copy_template(
                conn, 'template-1', payload or {}, actor='sx-demo',
            )
        return result, captured, conn

    def test_copy_builds_new_template_from_source(self):
        result, captured, _conn = self._call()
        self.assertTrue(result['success'])
        self.assertEqual(result['id'], 'new-template-1')
        self.assertEqual(result['source_id'], 'template-1')
        self.assertEqual(result['name'], 'VLAN 模板 - 副本')
        self.assertEqual(captured['actor'], 'sx-demo')
        data = captured['data']
        self.assertEqual(data['content'], TEMPLATE['content'])
        self.assertEqual(data['vendor'], 'cisco')
        self.assertEqual(data['category'], 'custom')
        self.assertTrue(data['code'].startswith('vlan-base-copy-'))
        self.assertEqual(data['tags'], ['vlan'])

    def test_copy_accepts_explicit_name_and_code(self):
        result, captured, _conn = self._call({'name': '派生模板', 'code': 'vlan-derived'})
        self.assertEqual(result['name'], '派生模板')
        self.assertEqual(captured['data']['code'], 'vlan-derived')

    def test_copy_duplicates_compatibility_rows(self):
        result, _captured, conn = self._call()
        self.assertEqual(result['compatibility_count'], 1)
        insert_sql, insert_params = next(
            (sql, params) for sql, params in conn.statements
            if sql.strip().upper().startswith('INSERT')
        )
        self.assertIn('config_template_compatibility', insert_sql)
        self.assertEqual(insert_params[1], 'new-template-1')
        self.assertEqual(insert_params[2], 'cisco')
        self.assertEqual(conn.commits, 1)

    def test_copy_without_compatibility_does_not_commit_again(self):
        _result, _captured, conn = self._call(conn=_Conn(compatibility=[]))
        self.assertEqual(conn.commits, 0)

    def test_missing_source_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_version_ops.copy_template(_Conn(), 'missing', {})


class VersionViewTests(SimpleTestCase):
    def _view(self):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(username='sx-demo', get_username=lambda: 'sx-demo'),
            data={},
            query_params={},
        )
        return view

    def test_diff_returns_payload(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_version_ops, 'diff_versions',
            return_value={'diff': [], 'summary': {'added': 0, 'removed': 0}},
        ):
            response = view.version_diff(view.request, pk='template-1')
        self.assertEqual(response.data['summary'], {'added': 0, 'removed': 0})

    def test_diff_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_version_ops, 'diff_versions',
            side_effect=ValueError('起始版本不能为空。'),
        ):
            with self.assertRaises(ValidationError):
                view.version_diff(view.request, pk='template-1')

    def test_copy_returns_201(self):
        view = self._view()
        view.request.data = {}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch('netops.config.wave2_views.mirror_event'), mock.patch.object(
            template_version_ops, 'copy_template',
            return_value={'success': True, 'id': 'new-1', 'name': '副本'},
        ):
            response = view.copy(view.request, pk='template-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'new-1')

    def test_copy_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_version_ops, 'copy_template',
            side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaises(NotFound):
                view.copy(view.request, pk='missing')


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()
