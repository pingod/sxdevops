"""设备自定义只读查询：参数校验、执行编排、路由与视图单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import parsed_command_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import DeviceViewSet

DEVICE = SimpleNamespace(
    id='device-1',
    hostname='edge-sw',
    ip_address='192.0.2.10',
    platform='cisco_ios',
)


class _EngineError(ValueError):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


class _Registry:
    def __init__(self, mapping=None, results=None, preview_error=None, execute_error=None):
        self.mapping = mapping if mapping is not None else {'show version': 'show_version'}
        self.results = results or {}
        self.preview_error = preview_error
        self.execute_error = execute_error
        self.previewed = []
        self.executed = []

    def resolve_device_action_code(self, device_id, command):
        return self.mapping.get(command)

    def preview_platform_action(self, device_id, action_code, *, user):
        self.previewed.append((device_id, action_code, user))
        if self.preview_error:
            raise self.preview_error
        return {'action_code': action_code}

    def execute_platform_action(self, device_id, action_code, *, user, include_raw_output):
        self.executed.append((device_id, action_code, include_raw_output, user))
        if self.execute_error:
            raise self.execute_error
        return self.results.get(action_code, {
            'success': True, 'records': [], 'raw_output': '',
        })


def _request(data=None):
    return SimpleNamespace(
        data=data or {},
        query_params={},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


def _device_query(device=DEVICE):
    return SimpleNamespace(first=lambda: device)


USER = {'id': 'user-1', 'username': 'tester', 'role': 'Administrator'}


def _view(request):
    view = DeviceViewSet()
    view.request = request
    return view


class ParsedCommandRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-device-parsed-command', args=['device-1']),
            '/api/netops/devices/device-1/parsed-command/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['parsed_command'], 'netops.device.manage',
        )


class ParsedCommandValidationTests(SimpleTestCase):
    def test_command_is_required(self):
        for value in (None, '', '   \n  ', 123):
            with self.assertRaisesMessage(ValueError, '请填写需要执行的查询命令'):
                parsed_command_ops._commands(value)

    def test_commands_are_trimmed(self):
        self.assertEqual(
            parsed_command_ops._commands(' show version \n\n show ip route '),
            ['show version', 'show ip route'],
        )

    def test_command_count_is_limited(self):
        with self.assertRaisesMessage(ValueError, '最多执行 20 条命令'):
            parsed_command_ops._commands(
                '\n'.join(f'show item {index}' for index in range(21)),
            )

    def test_command_length_is_limited(self):
        with self.assertRaisesMessage(ValueError, '最多 200 个字符'):
            parsed_command_ops._commands('x' * 201)

    def test_auth_role_rejects_privileged_account(self):
        self.assertEqual(parsed_command_ops._auth_role(None), 'normal')
        self.assertEqual(parsed_command_ops._auth_role(' AUTO '), 'auto')
        with self.assertRaisesMessage(PermissionError, '普通设备账号'):
            parsed_command_ops._auth_role('admin')


class ParsedCommandRunTests(SimpleTestCase):
    def _run(self, registry, data):
        with mock.patch.object(parsed_command_ops, '_service', return_value=registry):
            return parsed_command_ops.run('device-1', data, {'username': 'tester'})

    def test_executes_published_actions_and_aggregates_records(self):
        registry = _Registry(
            mapping={'show version': 'show_version', 'show ip route': 'show_route'},
            results={
                'show_version': {
                    'success': True,
                    'records': [{'version': '17.9'}],
                    'raw_output': 'Cisco IOS XE 17.9',
                },
                'show_route': {
                    'success': True,
                    'records': [{'prefix': '192.0.2.0/24'}],
                    'raw_output': 'S 192.0.2.0/24 [1/0]',
                },
            },
        )
        payload = self._run(registry, {
            'command': 'show version\nshow ip route',
            'name': '巡检查询',
        })
        self.assertTrue(payload['success'])
        self.assertEqual(payload['name'], '巡检查询')
        self.assertEqual(payload['action_codes'], ['show_version', 'show_route'])
        self.assertEqual(payload['count'], 2)
        self.assertEqual(
            [item['prefix'] for item in payload['records'] if 'prefix' in item],
            ['192.0.2.0/24'],
        )
        self.assertEqual(payload['fields'], ['version', 'prefix'])
        self.assertEqual(
            [item['command'] for item in payload['categories'][0]['raw_outputs']],
            ['show version', 'show ip route'],
        )
        self.assertIn('# show version', payload['raw_output'])
        self.assertEqual(
            [call[1] for call in registry.previewed], ['show_version', 'show_route'],
        )
        self.assertEqual(
            [call[2] for call in registry.executed], [True, True],
        )
        self.assertEqual(payload['auth_role'], 'normal')

    def test_unbound_command_is_rejected_before_execution(self):
        registry = _Registry(mapping={})
        with self.assertRaisesMessage(PermissionError, '未绑定到当前已发布平台动作'):
            self._run(registry, {'command': 'reload'})
        self.assertEqual(registry.previewed, [])
        self.assertEqual(registry.executed, [])

    def test_preview_errors_are_translated(self):
        registry = _Registry(preview_error=_EngineError('设备不存在', status_code=404))
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            self._run(registry, {'command': 'show version'})

    def test_execution_errors_are_translated(self):
        registry = _Registry(execute_error=_EngineError('没有权限', status_code=403))
        with self.assertRaisesMessage(PermissionError, '没有权限'):
            self._run(registry, {'command': 'show version'})

    def test_failed_command_is_reported_without_hiding_records(self):
        registry = _Registry(results={
            'show_version': {
                'success': False,
                'records': [],
                'raw_output': '',
                'error': '命令超时',
            },
        })
        payload = self._run(registry, {'command': 'show version'})
        self.assertFalse(payload['success'])
        self.assertEqual(payload['error'], '命令超时')
        self.assertFalse(payload['categories'][0]['success'])

    def test_long_raw_output_is_truncated(self):
        registry = _Registry(results={
            'show_version': {
                'success': True,
                'records': [],
                'raw_output': 'x' * (parsed_command_ops.MAX_OUTPUT_CHARS + 10),
            },
        })
        payload = self._run(registry, {'command': 'show version'})
        raw = payload['categories'][0]['raw_outputs'][0]
        self.assertTrue(raw['truncated'])
        self.assertEqual(len(raw['output']), parsed_command_ops.MAX_OUTPUT_CHARS)
        self.assertTrue(payload['truncated'])

    def test_records_are_capped_across_commands(self):
        records = [{'index': index} for index in range(parsed_command_ops.MAX_RECORDS + 50)]
        registry = _Registry(
            mapping={'show version': 'show_version', 'show version 2': 'show_version_2'},
            results={
                'show_version': {'success': True, 'records': records, 'raw_output': ''},
                'show_version_2': {'success': True, 'records': records, 'raw_output': ''},
            },
        )
        payload = self._run(registry, {'command': 'show version\nshow version 2'})
        self.assertEqual(payload['count'], parsed_command_ops.MAX_RECORDS)


class ParsedCommandViewTests(SimpleTestCase):
    def test_view_returns_payload_and_mirrors_event(self):
        payload = {
            'success': True,
            'name': '自定义只读查询',
            'auth_role': 'normal',
            'commands': ['show version'],
            'action_codes': ['show_version'],
            'categories': [],
            'records': [],
            'fields': [],
            'count': 0,
            'raw_output': '',
            'truncated': False,
            'error': '',
        }
        request = _request({'command': 'show version'})
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=_device_query(),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            inventory_views.parsed_command_ops, 'run', return_value=payload,
        ) as run, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = _view(request).parsed_command(request, pk='device-1')
        self.assertEqual(response.data, payload)
        run.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.device.parsed_command')
        self.assertEqual(mirror.call_args.kwargs['severity'], 'info')
        self.assertEqual(mirror.call_args.kwargs['metadata']['command_count'], 1)
        self.assertEqual(
            mirror.call_args.kwargs['metadata']['action_codes'], ['show_version'],
        )

    def test_view_missing_device(self):
        request = _request({'command': 'show version'})
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=_device_query(None),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                _view(request).parsed_command(request, pk='device-1')

    def test_view_mirrors_failure_and_translates_error(self):
        request = _request({'command': 'show version', 'auth_role': 'admin'})
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=_device_query(),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            inventory_views.parsed_command_ops, 'run',
            side_effect=PermissionError('查询操作只能使用普通设备账号。'),
        ), mock.patch.object(inventory_views, 'mirror_failure') as failure:
            with self.assertRaises(PermissionDenied):
                _view(request).parsed_command(request, pk='device-1')
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.device.parsed_command',
        )

    def test_view_translates_validation_error(self):
        request = _request({})
        with mock.patch.object(
            inventory_views.Device.objects, 'filter',
            return_value=_device_query(),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            inventory_views.parsed_command_ops, 'run',
            side_effect=ValueError('请填写需要执行的查询命令。'),
        ), mock.patch.object(inventory_views, 'mirror_failure'):
            with self.assertRaisesMessage(ValidationError, '请填写需要执行的查询命令'):
                _view(request).parsed_command(request, pk='device-1')
