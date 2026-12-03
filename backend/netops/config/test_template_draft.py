"""配置模板转任务草稿的单元测试（不访问数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_draft_ops, template_service, wave2_views
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'tpl-1',
    'name': 'VLAN 下发',
    'content': 'vlan {{ vlan_id }}',
    'rollback': 'no vlan {{ vlan_id }}',
    'vendor': 'vendor-a',
    'platform_family': 'vendor-a',
    'software_version': '1.0',
    'current_version': '2.1',
    'variable_schema': [{'name': 'vlan_id', 'type': 'vlan_id'}],
}

FAKE_SECRET = 'fake-' + 'value'

RENDER_RESULT = {
    'success': True,
    'render_status': 'ok',
    'rendered_output': 'vlan 100\n description user',
    'line_count': 2,
    'command_count': 2,
    'used_variables': ['vlan_id'],
    'defaulted_variables': [],
    'risk_level': 'low',
    'warnings': [{'code': 'w1', 'message': '注意'}],
    'errors': [],
    'risk_items': [{'code': 'r1'}],
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self):
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('INSERT INTO CONFIG_TEMPLATE_TASK_DRAFTS'):
            return _Result()
        if text.startswith('SELECT'):
            return _Result()
        raise AssertionError(f'未预期的 SQL: {text}')

    def commit(self):
        self.commits += 1


class _Center:
    def __init__(self, result=None):
        self.result = result or RENDER_RESULT
        self.render_calls = []

    def render_template_center(self, **kwargs):
        self.render_calls.append(kwargs)
        return self.result

    def __getitem__(self, key):
        if key == 'render_template_center':
            return self.render_template_center
        if key == 'redact_parameter_values':
            return type(self).redact_parameter_values
        if key == 'redact_output':
            return type(self).redact_output
        raise KeyError(key)

    @staticmethod
    def redact_parameter_values(schema, values):
        return {key: ('***' if key == 'password' else value) for key, value in values.items()}

    @staticmethod
    def redact_output(value):
        return str(value).replace('secret-pass', '***')


def _user(username='tester'):
    return SimpleNamespace(username=username, get_username=lambda: username)


class CreateDraftTests(SimpleTestCase):
    def _create(self, payload=None, center=None, template=None, get_template=None):
        conn = _Conn()
        center = center or _Center()
        with mock.patch.object(
            template_service, 'get_template',
            side_effect=get_template or (lambda conn, template_id: template or TEMPLATE),
        ), mock.patch.object(
            template_service, '_schema_for', return_value=TEMPLATE['variable_schema'],
        ), mock.patch.object(
            template_service, '_center', return_value=center,
        ):
            result = template_draft_ops.create_draft(
                conn, payload if payload is not None else {
                    'template_id': 'tpl-1',
                    'parameters': {'vlan_id': 100, 'password': FAKE_SECRET},
                    'parameter_profile_id': 'profile-1',
                },
                _user(),
            )
        return result, conn, center

    def test_inserts_draft_and_commits(self):
        result, conn, center = self._create()
        self.assertEqual(result['status'], 'draft')
        self.assertTrue(result['success'])
        self.assertTrue(result['id'])
        self.assertEqual(
            result['redirect_path'],
            f"/automation/tasks?template_draft={result['id']}",
        )
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_TEMPLATE_TASK_DRAFTS', insert_sql)
        self.assertEqual(insert_args[1], 'tpl-1')
        self.assertEqual(insert_args[2], '2.1')
        self.assertEqual(insert_args[3], 'profile-1')
        self.assertEqual(
            json.loads(insert_args[4]), {'vlan_id': 100, 'password': '***'},
        )
        summary = json.loads(insert_args[6])
        self.assertEqual(summary['line_count'], 2)
        self.assertEqual(summary['command_count'], 2)
        self.assertEqual(insert_args[7], 'low')
        validation = json.loads(insert_args[8])
        self.assertEqual(validation['warnings'][0]['code'], 'w1')
        self.assertEqual(insert_args[9], 'tester')
        self.assertEqual(conn.commits, 1)

    def test_render_uses_template_content_and_options(self):
        _result, _conn, center = self._create({
            'template_id': 'tpl-1',
            'parameters': {'vlan_id': 200},
            'options': {'strip_empty_lines': True},
        })
        call = center.render_calls[0]
        self.assertEqual(call['content'], 'vlan {{ vlan_id }}')
        self.assertEqual(call['rollback'], 'no vlan {{ vlan_id }}')
        self.assertEqual(call['vendor'], 'vendor-a')
        self.assertEqual(call['options'], {'strip_empty_lines': True})

    def test_render_failure_writes_nothing(self):
        center = _Center({**RENDER_RESULT, 'success': False, 'errors': [
            {'code': 'missing', 'message': 'vlan_id 不能为空'},
        ]})
        conn = _Conn()
        with mock.patch.object(
            template_service, 'get_template', return_value=TEMPLATE,
        ), mock.patch.object(
            template_service, '_schema_for', return_value=TEMPLATE['variable_schema'],
        ), mock.patch.object(
            template_service, '_center', return_value=center,
        ):
            with self.assertRaisesMessage(ValueError, 'vlan_id 不能为空'):
                template_draft_ops.create_draft(
                    conn, {'template_id': 'tpl-1', 'parameters': {}}, _user(),
                )
        self.assertFalse(any('INSERT' in call[0] for call in conn.calls))
        self.assertEqual(conn.commits, 0)

    def test_template_id_is_required(self):
        with self.assertRaisesMessage(ValueError, 'template_id 不能为空'):
            template_draft_ops.create_draft(_Conn(), {}, _user())

    def test_parameters_and_options_must_be_objects(self):
        with mock.patch.object(
            template_service, 'get_template', return_value=TEMPLATE,
        ), mock.patch.object(
            template_service, '_schema_for', return_value=[],
        ), mock.patch.object(template_service, '_center', return_value=_Center()):
            with self.assertRaisesMessage(ValueError, 'parameters 必须是对象'):
                template_draft_ops.create_draft(
                    _Conn(), {'template_id': 'tpl-1', 'parameters': ['bad']}, _user(),
                )
            with self.assertRaisesMessage(ValueError, 'options 必须是对象'):
                template_draft_ops.create_draft(
                    _Conn(),
                    {'template_id': 'tpl-1', 'parameters': {}, 'options': ['bad']},
                    _user(),
                )

    def test_missing_template_raises_lookup(self):
        with mock.patch.object(
            template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaisesMessage(LookupError, '配置模板不存在'):
                template_draft_ops.create_draft(
                    _Conn(), {'template_id': 'tpl-x', 'parameters': {}}, _user(),
                )

    def test_output_is_redacted(self):
        conn = _Conn()
        center = _Center({**RENDER_RESULT, 'rendered_output': 'password secret-pass'})
        with mock.patch.object(
            template_service, 'get_template', return_value=TEMPLATE,
        ), mock.patch.object(
            template_service, '_schema_for', return_value=[],
        ), mock.patch.object(template_service, '_center', return_value=center):
            template_draft_ops.create_draft(
                conn, {'template_id': 'tpl-1', 'parameters': {}}, _user(),
            )
        self.assertEqual(conn.calls[-1][1][5], 'password ***')


class RouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-template-task-draft'),
            '/api/netops/config-templates/task-drafts/',
        )

    def test_task_draft_action_requires_job_view(self):
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['task_draft'],
            'netops.job.view',
        )

    def test_view_creates_draft_and_mirrors_event(self):
        request = SimpleNamespace(
            method='POST', query_params={},
            data={'template_id': 'tpl-1', 'parameters': {'vlan_id': 100}},
            user=_user(),
        )
        view = ConfigTemplateViewSet()
        view.request = request
        conn = _Conn()
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch.object(
            template_service, 'get_template', return_value=TEMPLATE,
        ), mock.patch.object(
            template_service, '_schema_for', return_value=TEMPLATE['variable_schema'],
        ), mock.patch.object(
            template_service, '_center', return_value=_Center(),
        ), mock.patch('rbac.services.user_has_permissions', return_value=True), \
                mock.patch.object(wave2_views, 'mirror_event') as event:
            response = view.task_draft(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.template.task_draft',
        )

    def test_view_maps_errors(self):
        request = SimpleNamespace(
            method='POST', query_params={}, data={}, user=_user(),
        )
        view = ConfigTemplateViewSet()
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch('rbac.services.user_has_permissions', return_value=True), \
                mock.patch.object(wave2_views, 'mirror_failure'):
            with self.assertRaisesMessage(ValidationError, 'template_id 不能为空'):
                view.task_draft(request)
            with mock.patch.object(
                template_service, 'get_template', side_effect=LookupError('配置模板不存在'),
            ):
                request.data = {'template_id': 'tpl-x'}
                with self.assertRaises(NotFound):
                    view.task_draft(request)


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False
