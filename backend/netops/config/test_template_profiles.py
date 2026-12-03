"""配置模板参数方案与渲染统计单元测试（不连接真实数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_profile_ops, template_service
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'vendor': 'cisco',
    'platform_family': 'cisco_ios',
    'content': 'vlan {{ vlan_id }}',
    'current_version': '1.2',
    'variable_schema': [
        {'name': 'vlan_id', 'type': 'integer'},
        {'name': 'password', 'type': 'password', 'is_secret': True},
    ],
}

PROFILE_ROW = {
    'id': 'profile-1',
    'template_id': 'template-1',
    'template_version': '1.2',
    'name': '核心 VLAN',
    'description': '总部核心',
    'values_json': json.dumps({'vlan_id': 100, 'password': '***'}),
    'value_sources_json': json.dumps({'vlan_id': 'user'}),
    'scope': 'private',
    'is_default': 1,
    'created_by': 'sx-demo',
    'created_at': '2026-12-02T00:00:00+00:00',
    'updated_at': '2026-12-02T00:00:00+00:00',
}

STATS_ROW = {
    'total': 4,
    'success_count': 3,
    'failure_count': 1,
    'last_rendered_at': '2026-12-02T01:00:00+00:00',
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
    def __init__(self, *, profiles=None, existing=None, stats=None):
        self.profiles = list(profiles or [])
        self.existing = existing
        self.stats = stats if stats is not None else dict(STATS_ROW)
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        upper = sql.upper()
        if 'COUNT(*) AS TOTAL' in upper:
            return _Cursor(row=self.stats)
        if 'SELECT ID FROM CONFIG_TEMPLATE_PARAMETER_PROFILES' in upper:
            return _Cursor(row=self.existing)
        if 'FROM CONFIG_TEMPLATE_PARAMETER_PROFILES' in upper:
            return _Cursor(rows=self.profiles)
        return _Cursor()

    def commit(self):
        self.commits += 1


def _center():
    return {
        'validate_parameters': lambda schema, values, **kwargs: {
            'valid': True,
            'errors': [],
            'normalized_values': values,
        },
        'redact_parameter_values': lambda schema, values: {
            **values,
            **({'password': '***'} if 'password' in values else {}),
        },
    }


class _Base(SimpleTestCase):
    def _patches(self, center=None):
        return (
            mock.patch.object(template_service, 'get_template', return_value=dict(TEMPLATE)),
            mock.patch.object(template_service, '_schema_for', return_value=TEMPLATE['variable_schema']),
            mock.patch.object(template_profile_ops, '_center', return_value=center or _center()),
        )


class ProfileListTests(_Base):
    def test_items_project_whitelisted_fields(self):
        conn = _Conn(profiles=[PROFILE_ROW])
        get_patch, schema_patch, center_patch = self._patches()
        with get_patch, schema_patch, center_patch:
            result = template_profile_ops.list_profiles(conn, 'template-1', {'username': 'sx-demo'})
        self.assertEqual(result['total'], 1)
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'template_id', 'template_version', 'name', 'description',
                'values', 'value_sources', 'scope', 'is_default', 'created_by',
                'created_at', 'updated_at',
            },
        )
        self.assertTrue(item['is_default'])
        self.assertEqual(item['values']['vlan_id'], 100)
        self.assertNotIn('values_json', item)

    def test_list_limits_to_shared_or_own(self):
        conn = _Conn(profiles=[])
        get_patch, schema_patch, center_patch = self._patches()
        with get_patch, schema_patch, center_patch:
            template_profile_ops.list_profiles(conn, 'template-1', {'username': 'sx-demo'})
        sql, params = conn.statements[0]
        self.assertIn("scope IN ('global', 'official_example')", sql)
        self.assertIn('sx-demo', params)

    def test_missing_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_profile_ops.list_profiles(_Conn(), 'missing', {'username': 'sx-demo'})


class ProfileSaveTests(_Base):
    def _call(self, payload, *, conn=None, user=None, center=None):
        conn = conn or _Conn()
        get_patch, schema_patch, center_patch = self._patches(center)
        with get_patch, schema_patch, center_patch:
            return template_profile_ops.save_profile(
                conn, 'template-1', payload, user or {'username': 'sx-demo'},
            ), conn

    def test_create_returns_id_and_commits(self):
        result, conn = self._call({'name': '核心 VLAN', 'values': {'vlan_id': 100}})
        self.assertTrue(result['created'])
        self.assertTrue(result['id'])
        self.assertEqual(conn.commits, 1)
        insert_sql, insert_params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        self.assertIn('config_template_parameter_profiles', insert_sql)
        self.assertIn('核心 VLAN', insert_params)

    def test_secret_values_are_redacted_before_storage(self):
        _result, conn = self._call(
            {'name': '含密码', 'values': {'vlan_id': 100, 'password': 'top-secret'}},
        )
        insert_sql, insert_params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        stored = json.loads(insert_params[5])
        self.assertEqual(stored['password'], '***')
        self.assertNotIn('top-secret', json.dumps(insert_params, ensure_ascii=False))

    def test_empty_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '名称不能为空'):
            self._call({'name': '  ', 'values': {'vlan_id': 1}})

    def test_invalid_values_map_to_value_error(self):
        center = {
            'validate_parameters': lambda schema, values, **kwargs: {
                'valid': False,
                'errors': [{'field': 'vlan_id', 'message': 'VLAN 必须在 1～4094 之间'}],
            },
            'redact_parameter_values': lambda schema, values: values,
        }
        with self.assertRaisesRegex(ValueError, '参数校验失败'):
            self._call({'name': '坏参数', 'values': {'vlan_id': 9999}}, center=center)

    def test_shared_scope_requires_admin(self):
        with self.assertRaisesRegex(PermissionError, '管理员'):
            self._call(
                {'name': '团队方案', 'scope': 'team', 'values': {'vlan_id': 1}},
                user={'username': 'sx-demo', 'role': 'Operator'},
            )

    def test_default_profile_clears_previous_default(self):
        _result, conn = self._call(
            {'name': '默认方案', 'is_default': True, 'values': {'vlan_id': 1}},
        )
        first_sql, _params = conn.statements[0]
        self.assertIn('SET is_default = 0', first_sql)

    def test_update_requires_own_profile(self):
        conn = _Conn(existing=None)
        with self.assertRaisesRegex(LookupError, '参数方案不存在或无权修改'):
            self._call({'id': 'profile-404', 'name': '新名字', 'values': {'vlan_id': 1}}, conn=conn)

    def test_update_existing_profile(self):
        conn = _Conn(existing={'id': 'profile-1'})
        result, _conn = self._call(
            {'id': 'profile-1', 'name': '改名', 'values': {'vlan_id': 2}}, conn=conn,
        )
        self.assertFalse(result['created'])
        self.assertEqual(result['id'], 'profile-1')
        self.assertTrue(any('UPDATE config_template_parameter_profiles' in sql for sql, _ in conn.statements))


class ProfileDeleteTests(_Base):
    def test_delete_own_profile(self):
        conn = _Conn(existing={'id': 'profile-1'})
        result = template_profile_ops.delete_profile(
            conn, 'template-1', 'profile-1', {'username': 'sx-demo'},
        )
        self.assertTrue(result['success'])
        self.assertEqual(conn.commits, 1)

    def test_delete_missing_profile_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '参数方案不存在或无权删除'):
            template_profile_ops.delete_profile(
                _Conn(existing=None), 'template-1', 'profile-404', {'username': 'sx-demo'},
            )


class TemplateStatisticsTests(_Base):
    def _call(self, *, conn=None, can_view_all=False):
        conn = conn or _Conn()
        with mock.patch.object(template_service, 'get_template', return_value=dict(TEMPLATE)):
            return template_profile_ops.template_statistics(
                conn, 'template-1', {'username': 'sx-demo'}, can_view_all=can_view_all,
            ), conn

    def test_statistics_shape_and_rate(self):
        result, _conn = self._call()
        self.assertEqual(result['total_renders'], 4)
        self.assertEqual(result['success_count'], 3)
        self.assertEqual(result['failure_count'], 1)
        self.assertEqual(result['success_rate'], 75.0)
        self.assertEqual(result['last_rendered_at'], '2026-12-02T01:00:00+00:00')

    def test_statistics_limits_to_current_user(self):
        _result, conn = self._call()
        sql, params = conn.statements[0]
        self.assertIn('created_by = ?', sql)
        self.assertIn('sx-demo', params)

    def test_manage_account_sees_all(self):
        _result, conn = self._call(can_view_all=True)
        sql, _params = conn.statements[0]
        self.assertNotIn('created_by = ?', sql)

    def test_empty_history_has_no_rate(self):
        result, _conn = self._call(
            conn=_Conn(stats={'total': 0, 'success_count': 0, 'failure_count': 0, 'last_rendered_at': ''}),
        )
        self.assertIsNone(result['success_rate'])
        self.assertEqual(result['total_renders'], 0)

    def test_missing_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_profile_ops.template_statistics(
                    _Conn(), 'missing', {'username': 'sx-demo'},
                )


class ProfileViewTests(SimpleTestCase):
    def _view(self):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(
                username='sx-demo',
                get_username=lambda: 'sx-demo',
            ),
            data={},
            query_params={},
        )
        return view

    def test_save_profile_returns_201_on_create(self):
        view = self._view()
        view.request.data = {'name': '核心 VLAN', 'values': {'vlan_id': 100}}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch(
            'netops.config.wave2_views.mirror_event',
        ), mock.patch.object(
            template_profile_ops, 'save_profile',
            return_value={'id': 'profile-1', 'success': True, 'created': True},
        ):
            response = view.save_parameter_profile(view.request, pk='template-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'profile-1')

    def test_save_profile_maps_value_error_to_400(self):
        view = self._view()
        view.request.data = {'name': '坏参数'}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'save_profile',
            side_effect=ValueError('参数校验失败：VLAN 必须在 1～4094 之间'),
        ):
            with self.assertRaises(ValidationError):
                view.save_parameter_profile(view.request, pk='template-1')

    def test_delete_profile_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'delete_profile',
            side_effect=LookupError('参数方案不存在或无权删除。'),
        ):
            with self.assertRaises(NotFound):
                view.delete_parameter_profile(view.request, pk='template-1', profile_id='profile-404')

    def test_shared_scope_maps_permission_error_to_403(self):
        view = self._view()
        view.request.data = {'name': '团队方案', 'scope': 'team'}
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'save_profile',
            side_effect=PermissionError('只有管理员可以创建共享参数方案。'),
        ):
            with self.assertRaises(PermissionDenied):
                view.save_parameter_profile(view.request, pk='template-1')

    def test_statistics_passes_manage_flag(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch(
            'netops.config.wave2_views._permissions_map',
            return_value={'view': True, 'manage': True},
        ), mock.patch.object(
            template_profile_ops, 'template_statistics',
            return_value={'total_renders': 0},
        ) as patched:
            response = view.template_statistics(view.request, pk='template-1')
        self.assertTrue(patched.call_args.kwargs['can_view_all'])
        self.assertEqual(response.data, {'total_renders': 0})


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()


class _TransferConn:
    """导出/导入用连接：按 SQL 前缀返回方案行与同名方案列表。"""

    def __init__(self, *, profile_row=None, names=None):
        self.profile_row = profile_row
        self.names = list(names or [])
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.statements.append((sql, tuple(params)))
        if text.startswith('SELECT NAME FROM CONFIG_TEMPLATE_PARAMETER_PROFILES'):
            return _Cursor(rows=[{'name': name} for name in self.names])
        if 'FROM CONFIG_TEMPLATE_PARAMETER_PROFILES' in text and text.startswith('SELECT ID, TEMPLATE_ID'):
            return _Cursor(row=self.profile_row)
        return _Cursor()

    def commit(self):
        self.commits += 1


class ProfileExportTests(SimpleTestCase):
    def test_document_has_format_and_whitelisted_profile(self):
        conn = _TransferConn(profile_row=dict(PROFILE_ROW))
        document = template_profile_ops.export_profile(
            conn, 'template-1', 'profile-1', {'username': 'sx-demo'},
        )
        self.assertEqual(document['format'], 'nexora-template-profile')
        self.assertEqual(document['format_version'], 1)
        self.assertTrue(document['exported_at'])
        profile = document['profile']
        self.assertEqual(
            set(profile),
            {'name', 'description', 'template_version', 'values', 'value_sources'},
        )
        self.assertEqual(profile['values']['vlan_id'], 100)
        self.assertNotIn('created_by', json.dumps(document, ensure_ascii=False))
        self.assertNotIn('profile-1', json.dumps(document, ensure_ascii=False))

    def test_visibility_filter_is_applied(self):
        conn = _TransferConn(profile_row=dict(PROFILE_ROW))
        template_profile_ops.export_profile(
            conn, 'template-1', 'profile-1', {'username': 'sx-demo'},
        )
        sql, params = conn.statements[0]
        self.assertIn("scope IN ('global', 'official_example')", sql)
        self.assertEqual(params, ('profile-1', 'template-1', 'sx-demo'))

    def test_inaccessible_profile_raises_lookup(self):
        with self.assertRaisesRegex(LookupError, '不存在或无权导出'):
            template_profile_ops.export_profile(
                _TransferConn(), 'template-1', 'profile-404', {'username': 'sx-demo'},
            )


class ProfileImportTests(_Base):
    def _call(self, document, *, conn=None, center=None):
        conn = conn or _TransferConn()
        get_patch, schema_patch, center_patch = self._patches(center)
        with get_patch, schema_patch, center_patch:
            return template_profile_ops.import_profile(
                conn, 'template-1', document, {'username': 'sx-demo'},
            ), conn

    def test_import_creates_private_non_default_profile(self):
        result, conn = self._call({
            'format': 'nexora-template-profile',
            'format_version': 1,
            'profile': {
                'name': '核心 VLAN',
                'description': '总部核心',
                'values': {'vlan_id': 100},
                'value_sources': {'vlan_id': 'user'},
                'scope': 'global',
                'is_default': True,
            },
        })
        self.assertTrue(result['created'])
        self.assertEqual(result['name'], '核心 VLAN')
        insert_sql, insert_params = next(
            (sql, params) for sql, params in conn.statements if 'INSERT INTO' in sql.upper()
        )
        self.assertEqual(insert_params[7], 'private')
        self.assertEqual(insert_params[8], 0)

    def test_missing_name_falls_back(self):
        result, _conn = self._call({'profile': {'values': {'vlan_id': 1}}})
        self.assertEqual(result['name'], '导入参数方案')

    def test_same_name_is_suffixed(self):
        conn = _TransferConn(names=['核心 VLAN', '核心 VLAN（导入）'])
        result, _conn = self._call(
            {'profile': {'name': '核心 VLAN', 'values': {'vlan_id': 1}}}, conn=conn,
        )
        self.assertEqual(result['name'], '核心 VLAN（导入 2）')

    def test_unsupported_format_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '不支持的参数方案文件格式'):
            self._call({'format': 'other-tool', 'profile': {'values': {'vlan_id': 1}}})

    def test_missing_content_and_values_are_rejected(self):
        with self.assertRaisesRegex(ValueError, '缺少内容'):
            self._call({})
        with self.assertRaisesRegex(ValueError, '缺少参数值'):
            self._call({'profile': {'name': '空方案'}})
        with self.assertRaisesRegex(ValueError, '格式不正确'):
            self._call({'profile': 'not-a-dict'})

    def test_invalid_values_do_not_write(self):
        center = {
            'validate_parameters': lambda schema, values, **kwargs: {
                'valid': False,
                'errors': [{'field': 'vlan_id', 'message': 'VLAN 必须在 1～4094 之间'}],
            },
            'redact_parameter_values': lambda schema, values: values,
        }
        with self.assertRaisesRegex(ValueError, '参数校验失败'):
            self._call({'profile': {'name': '坏参数', 'values': {'vlan_id': 9999}}}, center=center)

    def test_plain_profile_document_is_accepted(self):
        result, _conn = self._call({'name': '直接方案', 'values': {'vlan_id': 2}})
        self.assertEqual(result['name'], '直接方案')
        self.assertTrue(result['created'])


class ProfileTransferRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-config-template-export-parameter-profile', args=['t-1', 'p-1']),
            '/api/netops/config-templates/t-1/parameter-profiles/p-1/export/',
        )
        self.assertEqual(
            reverse('netops-config-template-import-parameter-profile', args=['t-1']),
            '/api/netops/config-templates/t-1/parameter-profiles/import/',
        )

    def test_permissions_split_view_and_manage(self):
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['export_parameter_profile'],
            'netops.config.view',
        )
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['import_parameter_profile'],
            'netops.config.manage',
        )

    def test_resolved_actions_stay_distinct(self):
        from django.urls import resolve

        self.assertEqual(
            resolve('/api/netops/config-templates/t-1/parameter-profiles/import/').func.actions,
            {'post': 'import_parameter_profile'},
        )
        self.assertEqual(
            resolve('/api/netops/config-templates/t-1/parameter-profiles/p-1/export/').func.actions,
            {'get': 'export_parameter_profile'},
        )
        self.assertEqual(
            set(resolve('/api/netops/config-templates/t-1/parameter-profiles/p-1/').func.actions),
            {'put', 'delete'},
        )


class ProfileTransferViewTests(SimpleTestCase):
    def _view(self):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            method='POST',
            user=SimpleNamespace(username='sx-demo', get_username=lambda: 'sx-demo'),
            data={},
            query_params={},
        )
        return view

    def test_export_returns_json_attachment(self):
        view = self._view()
        document = {
            'format': 'nexora-template-profile',
            'format_version': 1,
            'exported_at': '2026-12-03T00:00:00+00:00',
            'profile': {'name': '核心 VLAN', 'values': {'vlan_id': 100}},
        }
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch.object(
            template_profile_ops, 'export_profile', return_value=document,
        ):
            response = view.export_parameter_profile(
                view.request, pk='template-1', profile_id='profile-1',
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn('application/json', response['Content-Type'])
        self.assertIn(
            'template-profile-profile-1.json', response['Content-Disposition'],
        )
        self.assertIn('nexora-template-profile', response.content.decode('utf-8'))

    def test_export_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'export_profile',
            side_effect=LookupError('参数方案不存在或无权导出。'),
        ):
            with self.assertRaises(NotFound):
                view.export_parameter_profile(
                    view.request, pk='template-1', profile_id='profile-404',
                )

    def test_import_mirrors_event_and_returns_201(self):
        view = self._view()
        view.request.data = {
            'format': 'nexora-template-profile',
            'profile': {'name': '核心 VLAN', 'values': {'vlan_id': 100}},
        }
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch.object(
            template_profile_ops, 'import_profile',
            return_value={'id': 'profile-9', 'name': '核心 VLAN', 'success': True, 'created': True},
        ), mock.patch('netops.config.wave2_views.mirror_event') as event:
            response = view.import_parameter_profile(view.request, pk='template-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'profile-9')
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.template.profile.import',
        )

    def test_parameter_profile_delete_dispatches(self):
        view = self._view()
        view.request.method = 'DELETE'
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'delete_profile', return_value={'success': True},
        ), mock.patch('netops.config.wave2_views.mirror_event'):
            response = view.parameter_profile(
                view.request, pk='template-1', profile_id='profile-1',
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])

    def test_import_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_profile_ops, 'import_profile',
            side_effect=ValueError('参数方案文件缺少参数值。'),
        ):
            with self.assertRaises(ValidationError):
                view.import_parameter_profile(view.request, pk='template-1')
