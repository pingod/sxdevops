"""配置模板按设备渲染、渲染历史与跨模板对比单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_render_ops, template_service
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'vendor': 'cisco',
    'platform_family': 'cisco_ios',
    'content': 'vlan {{ vlan_id }}',
    'rollback': '',
    'software_version': '',
    'current_version': '1.2',
    'variable_schema': [{'name': 'vlan_id', 'type': 'integer'}],
}

DEVICE_A = {
    'id': 'device-1',
    'hostname': 'edge-1',
    'ip_address': '192.0.2.11',
    'platform': 'cisco_ios',
    'model': 'C9300',
    'version': '17.9',
    'role': 'switch',
    'site': 'site-1',
    'password': 'placeholder-should-not-leak',
}

DEVICE_B = {
    'id': 'device-2',
    'hostname': 'edge-2',
    'ip_address': '192.0.2.12',
    'platform': 'cisco_ios',
    'model': 'C9300',
    'version': '17.9',
    'role': 'switch',
    'site': 'site-1',
}

HISTORY_ROW = {
    'id': 'history-1',
    'template_version': '1.2',
    'parameter_profile_id': 'profile-1',
    'render_status': 'ok',
    'validation_result_json': (
        '{"warnings": [{"code": "w", "message": "注意"}], '
        '"errors": [], "risk_level": "low"}'
    ),
    'created_by': 'sx-demo',
    'created_at': '2026-12-02T00:00:00+00:00',
}

RENDER_RESULT = {
    'success': True,
    'render_status': 'ok',
    'rendered_output': 'vlan 100\n name 核心',
    'warnings': [],
    'errors': [],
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
    """按 SQL 关键字返回预设结果并记录语句。"""

    def __init__(self, *, count=1, devices=None, history=None):
        self.count = count
        self.devices = list(devices or [])
        self.history = list(history or [])
        self.statements = []
        self.committed = 0

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        if 'COUNT(*)' in sql:
            return _Cursor(row={'count': self.count})
        if 'config_template_render_history' in sql:
            return _Cursor(rows=self.history)
        return _Cursor(rows=self.devices)

    def commit(self):
        self.committed += 1


class _Scope:
    def __init__(self, tenant_id='tenant-default', site_ids=None, device_group_ids=None):
        self.tenant_id = tenant_id
        self.site_ids = site_ids
        self.device_group_ids = device_group_ids


def _scope_patches(scope=None):
    return (
        mock.patch.object(
            template_render_ops, '_scope', return_value=scope or _Scope(),
        ),
        mock.patch.object(
            template_render_ops, '_scope_predicate', return_value=('', ()),
        ),
    )


class RenderPerDeviceTests(SimpleTestCase):
    def _call(self, payload, *, conn=None, devices=None, scope=None):
        conn = conn or _Conn(devices=devices if devices is not None else [DEVICE_A])
        scope_patch, predicate_patch = _scope_patches(scope)
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, '_schema_for', return_value=TEMPLATE['variable_schema'],
        ), mock.patch.object(
            template_render_ops, '_render', return_value=dict(RENDER_RESULT),
        ), scope_patch, predicate_patch:
            return template_render_ops.render_per_device(
                conn, 'template-1', payload, {'username': 'sx-demo'}, actor='sx-demo',
            )

    def test_requires_at_least_one_device(self):
        with self.assertRaisesRegex(ValueError, '至少选择一台设备'):
            self._call({'device_ids': []})

    def test_rejects_too_many_devices(self):
        with self.assertRaisesRegex(ValueError, '最多渲染'):
            self._call({'device_ids': [f'device-{i}' for i in range(101)]})

    def test_deduplicates_and_strips_device_ids(self):
        result = self._call({'device_ids': [' device-1 ', 'device-1']})
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['device_id'], 'device-1')

    def test_merges_device_context_into_parameters(self):
        captured = {}

        def fake_render(template, schema, values, options):
            captured.update(values)
            return dict(RENDER_RESULT)

        conn = _Conn(devices=[DEVICE_A])
        scope_patch, predicate_patch = _scope_patches()
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, '_schema_for', return_value=[],
        ), mock.patch.object(
            template_render_ops, '_render', side_effect=fake_render,
        ), scope_patch, predicate_patch:
            template_render_ops.render_per_device(
                conn, 'template-1',
                {'device_ids': ['device-1'], 'parameters': {'vlan_id': 100}},
                {'username': 'sx-demo'},
            )
        self.assertEqual(captured['vlan_id'], 100)
        self.assertEqual(captured['device.hostname'], 'edge-1')
        self.assertEqual(captured['device.ip_address'], '192.0.2.11')
        self.assertEqual(captured['device']['model'], 'C9300')

    def test_items_project_whitelisted_fields_only(self):
        result = self._call({'device_ids': ['device-1']})
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'device_id', 'hostname', 'ip_address', 'platform', 'success',
                'render_status', 'rendered_output', 'warnings', 'errors',
                'risk_level', 'template_version',
            },
        )
        self.assertNotIn('password', item)
        self.assertEqual(result['success_count'], 1)
        self.assertEqual(result['failed_count'], 0)

    def test_missing_device_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '设备不存在'):
            self._call({'device_ids': ['device-404']}, conn=_Conn(count=0, devices=[]))

    def test_partial_ids_map_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '部分设备不存在'):
            self._call(
                {'device_ids': ['device-1', 'device-404']},
                conn=_Conn(count=1, devices=[DEVICE_A]),
            )

    def test_out_of_scope_devices_map_to_permission_error(self):
        with self.assertRaisesRegex(PermissionError, '授权范围'):
            self._call(
                {'device_ids': ['device-1', 'device-2']},
                conn=_Conn(count=2, devices=[DEVICE_A]),
            )

    def test_failed_render_is_counted(self):
        conn = _Conn(devices=[DEVICE_A])
        scope_patch, predicate_patch = _scope_patches()
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, '_schema_for', return_value=[],
        ), mock.patch.object(
            template_render_ops, '_render',
            return_value={**RENDER_RESULT, 'success': False, 'render_status': 'error'},
        ), scope_patch, predicate_patch:
            result = template_render_ops.render_per_device(
                conn, 'template-1', {'device_ids': ['device-1']}, {'username': 'sx-demo'},
            )
        self.assertEqual(result['success_count'], 0)
        self.assertEqual(result['failed_count'], 1)

    def test_render_does_not_write(self):
        conn = _Conn(devices=[DEVICE_A])
        self._call({'device_ids': ['device-1']}, conn=conn)
        self.assertEqual(conn.committed, 0)
        self.assertFalse(
            any('INSERT' in sql.upper() for sql, _params in conn.statements)
        )


class RenderHistoryTests(SimpleTestCase):
    def _call(self, *, params=None, history=None, can_view_all=False):
        conn = _Conn(history=history if history is not None else [HISTORY_ROW])
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ):
            result = template_render_ops.list_render_history(
                conn, 'template-1', params or {},
                {'username': 'sx-demo'}, can_view_all=can_view_all,
            )
        return result, conn

    def test_history_item_projects_whitelisted_fields(self):
        result, _conn = self._call()
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'template_version', 'parameter_profile_id', 'render_status',
                'risk_level', 'warnings', 'errors', 'created_by', 'created_at',
            },
        )
        self.assertEqual(item['risk_level'], 'low')
        self.assertEqual(item['warnings'][0]['code'], 'w')

    def test_history_limits_to_current_user(self):
        _result, conn = self._call()
        history_sql, history_params = next(
            (sql, params) for sql, params in conn.statements
            if 'config_template_render_history' in sql
        )
        self.assertIn('created_by = ?', history_sql)
        self.assertIn('sx-demo', history_params)
        self.assertEqual(history_params[-1], 20)

    def test_manage_account_sees_all_records(self):
        _result, conn = self._call(can_view_all=True)
        history_sql, _params = next(
            (sql, params) for sql, params in conn.statements
            if 'config_template_render_history' in sql
        )
        self.assertNotIn('created_by = ?', history_sql)

    def test_limit_is_validated(self):
        for bad in ('0', '101', 'abc'):
            with self.assertRaisesRegex(ValueError, '1–100'):
                self._call(params={'limit': bad})

    def test_missing_template_maps_to_lookup_error(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesRegex(LookupError, '配置模板不存在'):
                template_render_ops.list_render_history(
                    _Conn(), 'missing', {}, {'username': 'sx-demo'},
                )

    def test_invalid_validation_json_falls_back(self):
        result, _conn = self._call(history=[{**HISTORY_ROW, 'validation_result_json': 'not-json'}])
        self.assertEqual(result['items'][0]['risk_level'], 'none')
        self.assertEqual(result['items'][0]['warnings'], [])


class RenderComparisonTests(SimpleTestCase):
    def _call(self, payload):
        conn = _Conn()
        with mock.patch.object(
            template_service, 'get_template', return_value=dict(TEMPLATE),
        ), mock.patch.object(
            template_service, '_schema_for', return_value=[],
        ), mock.patch.object(
            template_render_ops, '_render', return_value=dict(RENDER_RESULT),
        ):
            return template_render_ops.compare_templates(conn, payload)

    def test_requires_two_templates(self):
        with self.assertRaisesRegex(ValueError, '至少选择 2 个模板'):
            self._call({'template_ids': ['template-1']})

    def test_limits_to_five_templates(self):
        with self.assertRaisesRegex(ValueError, '最多对比 5 个模板'):
            self._call({'template_ids': [f'tpl-{i}' for i in range(6)]})

    def test_items_project_whitelisted_fields(self):
        result = self._call({'template_ids': ['template-1', 'template-2']})
        self.assertEqual(result['total'], 2)
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'template_id', 'name', 'vendor', 'platform', 'version', 'success',
                'render_status', 'rendered_output', 'warnings', 'errors', 'risk_level',
            },
        )

    def test_duplicate_ids_are_deduplicated(self):
        result = self._call({'template_ids': ['template-1', 'template-1', 'template-2']})
        self.assertEqual([item['template_id'] for item in result['items']], [
            'template-1', 'template-2',
        ])


class RenderViewTests(SimpleTestCase):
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

    def test_render_per_device_returns_payload(self):
        view = self._view()
        view.request.data = {'device_ids': ['device-1']}
        with mock.patch(
            'netops.config.wave2_views.engine_connection',
            _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch.object(
            template_render_ops, 'render_per_device',
            return_value={'items': [], 'total': 0},
        ):
            response = view.render_per_device(view.request, pk='template-1')
        self.assertEqual(response.data, {'items': [], 'total': 0})

    def test_render_per_device_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection',
            _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_render_ops, 'render_per_device',
            side_effect=LookupError('设备不存在或不在授权范围内。'),
        ):
            with self.assertRaises(NotFound):
                view.render_per_device(view.request, pk='template-1')

    def test_render_per_device_maps_permission_error_to_403(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection',
            _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            template_render_ops, 'render_per_device',
            side_effect=PermissionError('部分设备不在当前账号授权范围内。'),
        ):
            with self.assertRaises(PermissionDenied):
                view.render_per_device(view.request, pk='template-1')

    def test_render_comparison_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection',
            _fake_connection,
        ), mock.patch.object(
            template_render_ops, 'compare_templates',
            side_effect=ValueError('至少选择 2 个模板进行对比。'),
        ):
            with self.assertRaises(ValidationError):
                view.render_comparison(view.request)

    def test_render_history_passes_manage_flag(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection',
            _fake_connection,
        ), mock.patch.object(
            ConfigTemplateViewSet, 'netops_user', return_value={'username': 'sx-demo'},
        ), mock.patch(
            'netops.config.wave2_views._permissions_map',
            return_value={'view': True, 'manage': True},
        ), mock.patch.object(
            template_render_ops, 'list_render_history',
            return_value={'items': []},
        ) as patched:
            response = view.render_history(view.request, pk='template-1')
        self.assertTrue(patched.call_args.kwargs['can_view_all'])
        self.assertEqual(response.data, {'items': []})


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()
