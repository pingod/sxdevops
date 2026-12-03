"""配置模板导出、导入与收藏单元测试（不连接真实数据库）。"""
import hashlib
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_service, template_transfer_ops
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'type': 'Jinja2',
    'category': 'switch',
    'vendor': 'cisco',
    'platform_family': 'cisco_ios',
    'software_version': '17.9',
    'description': '基础 VLAN',
    'content': 'vlan {{ vlan_id }}',
    'rollback': 'no vlan {{ vlan_id }}',
    'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
    'example_values': {'vlan_id': 100},
    'tags': ['vlan'],
    'usage_notes': '按站点使用',
    'risk_notes': '',
    'code': 'vlan-base',
    'risk_level': 'low',
    'status': 'published',
    'current_version': '1.2',
    'is_official': False,
}

VERSION = {
    'version': '1.2',
    'source': 'vlan {{ vlan_id }}',
    'rollback_source': 'no vlan {{ vlan_id }}',
    'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
    'example_values': {'vlan_id': 100},
    'change_summary': '',
}


class _Cursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _Conn:
    def __init__(self, favorites=None):
        self.favorites = set(favorites or [])
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        norm = ' '.join(sql.split()).upper()
        if norm.startswith('SELECT 1 FROM CONFIG_TEMPLATE_FAVORITES'):
            key = (params[0], params[1])
            return _Cursor([{'present': 1}] if key in self.favorites else [])
        if norm.startswith('SELECT COUNT(*) AS COUNT FROM CONFIG_TEMPLATE_FAVORITES'):
            template_id = params[0]
            count = sum(1 for item in self.favorites if item[0] == template_id)
            return _Cursor([{'count': count}])
        if norm.startswith('INSERT INTO CONFIG_TEMPLATE_FAVORITES'):
            self.favorites.add((params[0], params[1]))
            return _Cursor()
        if norm.startswith('DELETE FROM CONFIG_TEMPLATE_FAVORITES'):
            self.favorites.discard((params[0], params[1]))
            return _Cursor()
        return _Cursor()

    def commit(self):
        self.commits += 1


class FavoriteTests(SimpleTestCase):
    def _call(self, favorite=True, *, conn=None, user=None, found=True):
        conn = conn or _Conn()
        user = user if user is not None else {'username': 'sx-demo'}
        patcher = mock.patch.object(
            template_service, 'get_template',
            return_value=dict(TEMPLATE) if found else None,
        )
        if not found:
            patcher = mock.patch.object(
                template_service, 'get_template',
                side_effect=LookupError('配置模板不存在'),
            )
        with patcher:
            return template_transfer_ops.toggle_favorite(
                conn, 'template-1', favorite, user=user,
            ), conn

    def test_adds_favorite_and_updates_count(self):
        result, conn = self._call(True)
        self.assertTrue(result['favorite'])
        self.assertTrue(result['changed'])
        self.assertEqual(result['favorite_count'], 1)
        self.assertEqual(conn.favorites, {('template-1', 'sx-demo')})
        self.assertEqual(conn.commits, 1)
        self.assertTrue(any(
            sql.strip().upper().startswith('UPDATE TEMPLATES')
            for sql, _ in conn.statements
        ))

    def test_repeated_favorite_is_idempotent(self):
        conn = _Conn(favorites={('template-1', 'sx-demo')})
        result, _conn = self._call(True, conn=conn)
        self.assertFalse(result['changed'])
        self.assertEqual(result['favorite_count'], 1)

    def test_removes_favorite(self):
        conn = _Conn(favorites={('template-1', 'sx-demo')})
        result, _conn = self._call(False, conn=conn)
        self.assertFalse(result['favorite'])
        self.assertTrue(result['changed'])
        self.assertEqual(result['favorite_count'], 0)
        self.assertEqual(conn.favorites, set())

    def test_unknown_template_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '配置模板不存在'):
            self._call(True, found=False)

    def test_missing_username_is_rejected(self):
        with self.assertRaisesRegex(PermissionError, '缺少当前账号'):
            self._call(True, user={})


class ExportTests(SimpleTestCase):
    def _call(self, conn=None):
        conn = conn or _Conn()
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, 'get_version', return_value=dict(VERSION),
        ):
            return template_transfer_ops.export_template(conn, 'template-1')

    def test_export_contains_format_and_checksum(self):
        payload = self._call()
        self.assertEqual(payload['format'], 'nexora-config-template')
        self.assertEqual(payload['format_version'], 1)
        expected = hashlib.sha256(VERSION['source'].encode('utf-8')).hexdigest()
        self.assertEqual(payload['checksum'], expected)
        self.assertEqual(payload['version']['checksum'], expected)
        self.assertEqual(payload['version']['source'], VERSION['source'])
        self.assertEqual(payload['template']['id'], 'template-1')
        self.assertEqual(payload['template']['code'], 'vlan-base')
        self.assertFalse(payload['template']['is_official'])

    def test_export_falls_back_to_template_content(self):
        version = {'version': '1.2'}
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, 'get_version', return_value=version,
        ):
            payload = template_transfer_ops.export_template(_Conn(), 'template-1')
        self.assertEqual(payload['version']['source'], TEMPLATE['content'])

    def test_unknown_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template',
            side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_transfer_ops.export_template(_Conn(), 'missing')


class ImportTests(SimpleTestCase):
    def _payload(self, **overrides):
        payload = {
            'template': {
                'name': '导入的 VLAN 模板',
                'type': 'Jinja2',
                'vendor': 'cisco',
                'platform_family': 'cisco_ios',
                'software_version': '17.9',
                'description': '从文件导入',
                'rollback': 'no vlan {{ vlan_id }}',
                'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
                'example_values': {'vlan_id': 100},
                'tags': ['vlan'],
            },
            'version': {'source': 'vlan {{ vlan_id }}'},
        }
        template = payload['template']
        template.update({
            key: value for key, value in overrides.items()
            if key in {'name', 'vendor', 'platform_family', 'is_official'}
        })
        payload['expected_checksum'] = overrides.get(
            'expected_checksum', template_transfer_ops._checksum('vlan {{ vlan_id }}'),
        )
        if 'signature' in overrides:
            payload['signature'] = overrides['signature']
        return payload

    def _call(self, payload=None, *, user=None, conn=None):
        conn = conn or _Conn()
        captured = {}

        def fake_create(_conn, data, actor=''):
            captured.update({'data': data, 'actor': actor})
            return {'id': 'imported-1', 'version': '1.0'}

        with mock.patch.object(
            template_service, 'create_template', side_effect=fake_create,
        ):
            result = template_transfer_ops.import_template(
                conn, payload if payload is not None else self._payload(),
                user=user if user is not None else {'username': 'sx-demo', 'role': 'Operator'},
                actor='sx-demo',
            )
        return result, captured, conn

    def test_import_creates_custom_draft_and_audit(self):
        result, captured, conn = self._call()
        self.assertTrue(result['success'])
        self.assertEqual(result['id'], 'imported-1')
        self.assertEqual(result['name'], '导入的 VLAN 模板')
        self.assertEqual(result['signature_status'], 'unsigned')
        data = captured['data']
        self.assertEqual(data['category'], 'custom')
        self.assertEqual(data['content'], 'vlan {{ vlan_id }}')
        self.assertEqual(data['tags'], ['vlan'])
        self.assertTrue(data['code'].startswith('import-'))
        audit_sql, audit_params = next(
            (sql, params) for sql, params in conn.statements
            if 'config_template_import_audit' in sql
        )
        self.assertIn('INSERT', audit_sql.upper())
        self.assertEqual(audit_params[1], 'imported-1')
        self.assertEqual(audit_params[3], '导入的 VLAN 模板')
        self.assertEqual(audit_params[6], 'unsigned')
        self.assertEqual(conn.commits, 1)

    def test_import_accepts_raw_template_payload(self):
        payload = {
            'name': '裸模板',
            'content': 'hostname {{ hostname }}',
            'vendor': 'cisco',
            'platform_family': 'cisco_ios',
        }
        result, captured, _conn = self._call(payload)
        self.assertEqual(result['name'], '裸模板')
        self.assertEqual(captured['data']['content'], 'hostname {{ hostname }}')

    def test_import_keeps_explicit_name_and_code(self):
        payload = self._payload()
        payload['template']['code'] = 'imported-code'
        result, captured, _conn = self._call(payload)
        self.assertEqual(captured['data']['code'], 'imported-code')
        self.assertEqual(result['code'], 'imported-code')

    def test_missing_source_is_rejected(self):
        payload = self._payload()
        payload['version'] = {}
        payload['template'].pop('content', None)
        with self.assertRaisesRegex(ValueError, '缺少模板源码'):
            self._call(payload)

    def test_checksum_mismatch_is_rejected(self):
        payload = self._payload(expected_checksum='deadbeef')
        with self.assertRaisesRegex(ValueError, '校验和不匹配'):
            self._call(payload)

    def test_invalid_signature_is_rejected(self):
        payload = self._payload(signature='deadbeef')
        with self.assertRaisesRegex(ValueError, '签名校验失败'):
            self._call(payload)

    def test_valid_signature_is_marked_verified(self):
        checksum = template_transfer_ops._checksum('vlan {{ vlan_id }}')
        payload = self._payload(signature=checksum)
        result, _captured, _conn = self._call(payload)
        self.assertEqual(result['signature_status'], 'verified')

    def test_official_import_requires_administrator(self):
        payload = self._payload(is_official=True)
        with self.assertRaisesRegex(PermissionError, '只有管理员'):
            self._call(payload)

    def test_administrator_can_import_official(self):
        payload = self._payload(is_official=True)
        result, _captured, _conn = self._call(
            payload, user={'username': 'sx-demo', 'role': 'Administrator'},
        )
        self.assertTrue(result['success'])


class ListFavoriteTests(SimpleTestCase):
    def test_list_marks_favorites_for_current_user(self):
        class _ListConn:
            def execute(self, sql, params=()):
                norm = ' '.join(sql.split()).upper()
                if norm.startswith('SELECT COUNT(*)'):
                    return _Cursor([{'count': 2}])
                if 'FROM TEMPLATES' in norm:
                    return _Cursor([
                        dict(
                            TEMPLATE, variable_schema_json='[]',
                            example_values_json='{}', tags_json='[]',
                            favorite_count=1, use_count=0, quality_score=80,
                        ),
                        dict(
                            TEMPLATE, id='template-2', variable_schema_json='[]',
                            example_values_json='{}', tags_json='[]',
                            favorite_count=0, use_count=0, quality_score=70,
                        ),
                    ])
                if 'CONFIG_TEMPLATE_FAVORITES' in norm:
                    return _Cursor([{'template_id': 'template-1'}])
                return _Cursor()

        items, total = template_service.list_templates(
            _ListConn(), {}, 1, 10, 'sx-demo',
        )
        self.assertEqual(total, 2)
        self.assertTrue(items[0]['is_favorite'])
        self.assertFalse(items[1]['is_favorite'])

    def test_list_without_username_marks_not_favorited(self):
        class _ListConn:
            def execute(self, sql, params=()):
                norm = ' '.join(sql.split()).upper()
                if norm.startswith('SELECT COUNT(*)'):
                    return _Cursor([{'count': 1}])
                if 'FROM TEMPLATES' in norm:
                    return _Cursor([dict(
                        TEMPLATE, variable_schema_json='[]',
                        example_values_json='{}', tags_json='[]',
                        favorite_count=0, use_count=0, quality_score=80,
                    )])
                raise AssertionError('unexpected favorites query')

        items, _total = template_service.list_templates(_ListConn(), {}, 1, 10)
        self.assertFalse(items[0]['is_favorite'])


class TransferViewTests(SimpleTestCase):
    def _view(self, data=None):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(username='sx-demo', get_username=lambda: 'sx-demo'),
            data=data or {},
            query_params={},
        )
        return view

    def test_favorite_returns_count(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch('netops.config.wave2_views.mirror_event'), mock.patch.object(
            template_transfer_ops, 'toggle_favorite',
            return_value={'success': True, 'favorite': True, 'favorite_count': 1},
        ):
            response = view.favorite(view.request, pk='template-1')
        self.assertEqual(response.data['favorite_count'], 1)

    def test_export_returns_json_attachment(self):
        view = self._view()
        payload = {
            'format': 'nexora-config-template',
            'template': {'id': 'template-1'},
            'version': {'source': 'a'},
        }
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_transfer_ops, 'export_template', return_value=payload,
        ):
            response = view.export(view.request, pk='template-1')
        self.assertIn('application/json', response['Content-Type'])
        self.assertEqual(
            response['Content-Disposition'], 'attachment; filename="template-template-1.json"',
        )
        self.assertEqual(json.loads(response.content)['format'], 'nexora-config-template')

    def test_import_returns_201_and_mirrors_event(self):
        view = self._view(data={'template': {'content': 'a'}})
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch('netops.config.wave2_views.mirror_event') as mirrored, mock.patch.object(
            template_transfer_ops, 'import_template',
            return_value={'success': True, 'id': 'new-1', 'name': '导入模板'},
        ):
            response = view.import_template(view.request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'new-1')
        self.assertEqual(mirrored.call_count, 1)

    def test_import_maps_value_error_to_400(self):
        view = self._view(data={})
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_transfer_ops, 'import_template',
            side_effect=ValueError('导入文件缺少模板源码。'),
        ):
            with self.assertRaises(ValidationError):
                view.import_template(view.request)

    def test_export_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_transfer_ops, 'export_template',
            side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaises(NotFound):
                view.export(view.request, pk='missing')


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()
