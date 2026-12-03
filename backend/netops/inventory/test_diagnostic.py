"""只读诊断编排的单元测试（不访问数据库、不连接设备、不调用模型）。"""
import asyncio
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import diagnostic_ops
from netops.inventory.diagnostic_views import (
    DiagnosticOptionsView,
    DiagnosticPasteView,
    DiagnosticPlanView,
    DiagnosticRunView,
)

CISCO_DEVICE = {
    'id': 'device-1',
    'hostname': 'edge-' + 'sw1',
    'ip_address': '192.0.2.10',
    'platform': 'cisco_ios',
    'vendor': 'Cisco',
    'management_port': 22,
    'platform_profile_id': None,
    'platform_code': None,
    'parser_platform': None,
    'profile_vendor': None,
}
HUAWEI_DEVICE = {
    'id': 'device-2',
    'hostname': 'edge-' + 'sw2',
    'ip_address': '192.0.2.11',
    'platform': 'huawei_vrp',
    'vendor': 'Huawei',
    'management_port': 22,
}


class _Result:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class _Conn:
    def __init__(self, device=CISCO_DEVICE):
        self.device = device

    def execute(self, sql, params=()):
        return _Result(self.device)

    def commit(self):
        return None


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request(data=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _call_view(view, request, *args):
    view.request = request
    with mock.patch.object(type(view), 'netops_user', return_value={'username': 'tester'}):
        return view.post(request, *args)


class DiagnosticRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-device-diagnostic-options'),
            '/api/netops/devices/diagnostic-options/',
        )
        self.assertEqual(
            reverse('netops-device-diagnostic-plan', kwargs={'device_id': 'device-1'}),
            '/api/netops/devices/device-1/diagnostic-plan/',
        )
        self.assertEqual(
            reverse('netops-device-diagnostic-run', kwargs={'device_id': 'device-1'}),
            '/api/netops/devices/device-1/diagnostic-run/',
        )
        self.assertEqual(
            reverse('netops-device-diagnostic-paste', kwargs={'device_id': 'device-1'}),
            '/api/netops/devices/device-1/diagnostic-paste/',
        )

    def test_permissions(self):
        self.assertEqual(DiagnosticOptionsView.required_permissions, ('netops.device.view',))
        self.assertEqual(DiagnosticPlanView.required_permissions, ('netops.device.view',))
        self.assertEqual(DiagnosticPasteView.required_permissions, ('netops.device.view',))
        self.assertEqual(DiagnosticRunView.required_permissions, ('netops.device.manage',))
        for view in (
            DiagnosticOptionsView, DiagnosticPlanView,
            DiagnosticRunView, DiagnosticPasteView,
        ):
            self.assertEqual(view.netops_module, 'inventory')


class DiagnosticIdentityTests(SimpleTestCase):
    def test_resolves_vendor_and_platform_from_platform_field(self):
        identity = diagnostic_ops.resolve_identity(CISCO_DEVICE)
        self.assertEqual(identity['vendor'], 'cisco')
        self.assertEqual(identity['platform'], 'ios')
        self.assertEqual(identity['source'], 'cmdb')

    def test_resolves_from_bound_profile(self):
        identity = diagnostic_ops.resolve_identity({
            'vendor': '',
            'platform': '',
            'platform_code': 'h3c_comware_v7',
            'parser_platform': 'h3c_comware',
        })
        self.assertEqual(identity['vendor'], 'h3c')
        self.assertEqual(identity['platform'], 'comware')

    def test_vendor_platform_mismatch_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '设备厂商与平台不一致'):
            diagnostic_ops.resolve_identity({
                'vendor': 'Huawei', 'platform': 'cisco_ios',
            })

    def test_unsupported_vendor_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '不在只读诊断支持范围内'):
            diagnostic_ops.resolve_identity({
                'vendor': 'Juniper', 'platform': 'juniper_junos',
            })

    def test_missing_identity_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '无法从设备台账确定厂商与平台'):
            diagnostic_ops.resolve_identity({'vendor': '', 'platform': ''})

    def test_missing_platform_for_supported_vendor_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '缺少可识别的平台'):
            diagnostic_ops.resolve_identity({'vendor': 'Cisco', 'platform': ''})


class DiagnosticOptionsTests(SimpleTestCase):
    def test_options_list_playbooks_and_read_only_flags(self):
        payload = diagnostic_ops.options()
        codes = [item['code'] for item in payload['playbooks']]
        self.assertIn('interface_down', codes)
        self.assertIn('ospf', codes)
        self.assertEqual(payload['read_only'], True)
        self.assertEqual(payload['write_operations_enabled'], False)
        self.assertIn('ping', payload['local_purposes'])
        self.assertIn('interface_status', payload['cli_purposes'])


class DiagnosticPlanTests(SimpleTestCase):
    def test_plan_is_read_only_and_uses_cmdb_identity(self):
        payload = diagnostic_ops.build_plan(
            _Conn(), 'device-1', {'symptom': '接口异常', 'playbook': 'interface_down'},
        )
        plan = payload['plan']
        self.assertTrue(plan['read_only'])
        self.assertFalse(plan['write_operations_enabled'])
        self.assertEqual(plan['vendor'], 'cisco')
        self.assertEqual(plan['platform'], 'ios')
        self.assertEqual(plan['device_id'], 'device-1')
        self.assertEqual(plan['identity']['source'], 'cmdb')
        self.assertEqual([step['purpose'] for step in plan['steps']], ['interface_status'])
        support = {item['code']: item['supported'] for item in plan['playbooks']}
        self.assertTrue(support['interface_down'])
        self.assertTrue(support['unreachable'])
        self.assertFalse(support['interface_flap'])
        self.assertEqual(payload['device']['id'], 'device-1')

    def test_plan_rejects_unknown_playbook(self):
        with self.assertRaisesMessage(ValueError, '不支持的诊断剧本'):
            diagnostic_ops.build_plan(
                _Conn(), 'device-1', {'symptom': '异常', 'playbook': 'not-a-playbook'},
            )

    def test_plan_requires_symptom(self):
        with self.assertRaisesMessage(ValueError, '请填写故障现象'):
            diagnostic_ops.build_plan(_Conn(), 'device-1', {'playbook': 'unreachable'})

    def test_plan_rejects_playbook_without_platform_commands(self):
        # H3C Comware 没有 interface_history 命令，interface_flap 剧本不可用。
        with self.assertRaisesMessage(ValueError, '缺少该诊断剧本所需的只读命令'):
            diagnostic_ops.build_plan(
                _Conn(HUAWEI_DEVICE), 'device-2',
                {'symptom': '接口抖动', 'playbook': 'interface_flap'},
            )

    def test_plan_marks_unsupported_playbooks(self):
        payload = diagnostic_ops.build_plan(
            _Conn(HUAWEI_DEVICE), 'device-2',
            {'symptom': '接口异常', 'playbook': 'interface_down'},
        )
        support = {item['code']: item for item in payload['plan']['playbooks']}
        self.assertTrue(support['interface_down']['supported'])
        self.assertFalse(support['interface_flap']['supported'])
        self.assertEqual(support['interface_flap']['unsupported_purposes'], ['interface_history'])

    def test_plan_rejects_unknown_device(self):
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            diagnostic_ops.build_plan(_Conn(None), 'missing', {'symptom': 'x'})

    def test_plan_ignores_client_supplied_commands(self):
        payload = diagnostic_ops.build_plan(
            _Conn(), 'device-1',
            {
                'symptom': '接口异常',
                'playbook': 'interface_down',
                'steps': [{'step_no': 1, 'command': 'reload'}],
                'vendor': 'huawei',
                'platform': 'vrp',
            },
        )
        plan = payload['plan']
        self.assertEqual(plan['vendor'], 'cisco')
        self.assertEqual(plan['steps'][0]['command'], 'show ip interface brief')


class DiagnosticRunTests(SimpleTestCase):
    def setUp(self):
        diagnostic_ops._limiter._active = 0
        diagnostic_ops._limiter._runs.clear()

    def _run(self, data, device=CISCO_DEVICE, probe=None):
        orchestrator = diagnostic_ops._engine().DiagnosticOrchestrator
        factory = mock.patch.object(
            diagnostic_ops, '_probe_factory', return_value=probe or (lambda spec, ctx: None),
        )
        with factory, mock.patch.object(
            diagnostic_ops, '_run_async', side_effect=lambda coro: asyncio.run(coro),
        ):
            return diagnostic_ops.run_plan(_Conn(device), 'device-1', data, {'username': 'tester'})

    def test_unauthorized_steps_are_skipped(self):
        payload = self._run({
            'symptom': '接口异常', 'playbook': 'interface_down', 'authorized_steps': [],
        })
        self.assertEqual(payload['state'], 'failed')
        self.assertEqual(payload['steps'][0]['status'], 'skipped')
        self.assertEqual(payload['steps'][0]['error_code'], 'DIA_NOT_AUTHORIZED')
        self.assertTrue(payload['read_only'])
        self.assertFalse(payload['write_operations_enabled'])
        self.assertNotIn('persisted', payload)

    def test_authorized_step_runs_local_probe(self):
        async def probe(spec, context):
            return {'check': 'tcp/22', 'ok': True, 'detail': '端口可建立连接。', 'latency_ms': 1.2}

        payload = self._run(
            {'symptom': '接口异常', 'playbook': 'interface_down', 'authorized_steps': [1]},
            probe=probe,
        )
        self.assertEqual(payload['state'], 'conclusion')
        self.assertEqual(payload['steps'][0]['status'], 'passed')
        self.assertEqual(payload['authorized_steps'], [1])
        self.assertEqual(payload['device']['id'], 'device-1')
        self.assertEqual(payload['playbook'], 'interface_down')

    def test_authorized_steps_validation(self):
        cases = [
            {'authorized_steps': 'all'},
            {'authorized_steps': [True]},
            {'authorized_steps': [0]},
            {'authorized_steps': [99]},
        ]
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self._run({
                        'symptom': '接口异常', 'playbook': 'interface_down', **data,
                    })

    def test_authorized_steps_are_deduplicated(self):
        payload = self._run({
            'symptom': '接口异常', 'playbook': 'interface_down',
            'authorized_steps': [1, 1, '1'],
        })
        self.assertEqual(payload['authorized_steps'], [1])

    def test_run_is_throttled_per_device(self):
        for _ in range(diagnostic_ops.MAX_RUNS_PER_MINUTE):
            self._run({'symptom': '接口异常', 'playbook': 'interface_down'})
        with self.assertRaisesMessage(
            diagnostic_ops.DiagnosticThrottled, '过于频繁',
        ):
            self._run({'symptom': '接口异常', 'playbook': 'interface_down'})

    def test_local_probe_requires_management_address(self):
        device = dict(CISCO_DEVICE, ip_address='')
        with self.assertRaisesMessage(ValueError, '设备未配置管理地址'):
            diagnostic_ops._local_probe(device, 'ping')

    def test_local_probe_uses_icmp_and_tcp(self):
        icmp = {'key': 'icmp', 'label': 'ICMP', 'ok': True, 'detail': 'ICMP 可达。', 'latency_ms': 1.0}
        tcp = {'key': 'tcp', 'label': 'TCP/22', 'ok': True, 'detail': '端口可建立连接。', 'latency_ms': 2.0}
        with mock.patch('netops.inventory.device_tools.icmp_probe', return_value=icmp), \
                mock.patch('netops.inventory.device_tools.tcp_probe', return_value=tcp) as tcp_probe:
            ping_stage = diagnostic_ops._local_probe(CISCO_DEVICE, 'ping')
            tcp_stage = diagnostic_ops._local_probe(CISCO_DEVICE, 'tcp')
        self.assertEqual(ping_stage['check'], 'icmp')
        self.assertTrue(ping_stage['ok'])
        self.assertEqual(tcp_stage['check'], 'tcp/22')
        self.assertTrue(tcp_stage['ok'])
        tcp_probe.assert_called_once_with('192.0.2.10', 22)

    def test_cli_probe_uses_published_read_action(self):
        device = CISCO_DEVICE
        captured = {}

        def fake_execute(device_id, action_code, **kwargs):
            captured['device_id'] = device_id
            captured['action_code'] = action_code
            return {'success': True, 'raw_output': 'GigabitEthernet0/0/1 192.0.2.10 up up'}

        probe = diagnostic_ops._probe_factory(device, {'username': 'tester'})
        spec = SimpleNamespace(purpose='interface_status', timeout_seconds=8)
        with mock.patch(
            'netops.engine.services.platform_registry_service.execute_platform_action',
            side_effect=fake_execute,
        ):
            output = asyncio.run(probe(spec, {}))
        self.assertIn('GigabitEthernet0/0/1', output)
        self.assertEqual(captured['device_id'], 'device-1')
        self.assertEqual(captured['action_code'], 'get_interface_brief')

    def test_cli_probe_maps_registry_failures_to_stable_codes(self):
        module = diagnostic_ops._engine()
        probe = diagnostic_ops._probe_factory(CISCO_DEVICE, {})
        spec = SimpleNamespace(purpose='interface_status', timeout_seconds=8)
        cases = [
            ({'success': False, 'error_code': 'NO_PUBLISHED_RELEASE'}, module.DiagnosticErrorCode.UNSUPPORTED),
            ({'success': False, 'error_code': 'CONNECTION_OR_COMMAND_FAILED'}, module.DiagnosticErrorCode.UNREACHABLE),
        ]
        for result, expected in cases:
            with self.subTest(result=result):
                with mock.patch(
                    'netops.engine.services.platform_registry_service.execute_platform_action',
                    return_value=result,
                ):
                    with self.assertRaises(module.DiagnosticOrchestrationError) as ctx:
                        asyncio.run(probe(spec, {}))
                self.assertEqual(ctx.exception.code, expected)


class DiagnosticPasteTests(SimpleTestCase):
    def test_paste_parses_interface_output(self):
        payload = diagnostic_ops.parse_pasted(
            _Conn(), 'device-1',
            {'output': 'GigabitEthernet0/0/1 192.0.2.10 up up', 'purpose': 'interface_status'},
        )
        self.assertEqual(payload['status'], 'parsed')
        self.assertTrue(payload['read_only'])
        self.assertFalse(payload['external_call'])
        self.assertEqual(payload['evidence'][0]['status'], 'up/up')
        self.assertEqual(payload['identity']['vendor'], 'cisco')

    def test_paste_reports_parse_failure_without_raw_output(self):
        payload = diagnostic_ops.parse_pasted(
            _Conn(), 'device-1',
            {'output': 'password=do-not-return', 'purpose': 'interface_status'},
        )
        self.assertEqual(payload['status'], 'failed')
        self.assertEqual(payload['error_code'], 'DIA_PARSE_FAILED')
        self.assertNotIn('do-not-return', str(payload))

    def test_paste_requires_output(self):
        with self.assertRaisesMessage(ValueError, '请粘贴需要解析的命令输出'):
            diagnostic_ops.parse_pasted(_Conn(), 'device-1', {'output': '  '})

    def test_paste_rejects_unknown_purpose(self):
        with self.assertRaisesMessage(ValueError, '不支持的检查项'):
            diagnostic_ops.parse_pasted(
                _Conn(), 'device-1', {'output': 'x', 'purpose': 'reload'},
            )


class DiagnosticViewTests(SimpleTestCase):
    def test_plan_view_maps_missing_device_to_404(self):
        with mock.patch.object(
            diagnostic_ops, 'build_plan', side_effect=LookupError('设备不存在。'),
        ), mock.patch(
            'netops.inventory.diagnostic_views.engine_connection',
            return_value=_Context(_Conn()),
        ):
            with self.assertRaises(NotFound):
                _call_view(DiagnosticPlanView(), _request({'symptom': 'x'}), 'missing')

    def test_plan_view_maps_invalid_input_to_400(self):
        with mock.patch.object(
            diagnostic_ops, 'build_plan', side_effect=ValueError('不支持的诊断剧本。'),
        ), mock.patch(
            'netops.inventory.diagnostic_views.engine_connection',
            return_value=_Context(_Conn()),
        ):
            with self.assertRaises(ValidationError):
                _call_view(DiagnosticPlanView(), _request({'symptom': 'x'}), 'device-1')

    def test_run_view_mirrors_success_and_returns_payload(self):
        payload = {
            'state': 'conclusion', 'playbook': 'interface_down',
            'authorized_steps': [1], 'steps': [{'status': 'passed'}],
        }
        with mock.patch.object(
            diagnostic_ops, 'run_plan', return_value=payload,
        ) as run_plan, mock.patch(
            'netops.inventory.diagnostic_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch(
            'netops.inventory.diagnostic_views.mirror_event',
        ) as mirror:
            response = _call_view(
                DiagnosticRunView(),
                _request({'symptom': 'x', 'playbook': 'interface_down', 'authorized_steps': [1]}),
                'device-1',
            )
        self.assertEqual(response.data, payload)
        self.assertTrue(run_plan.called)
        mirror.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['metadata']['passed_steps'], 1)

    def test_run_view_mirrors_failure_and_reraises(self):
        with mock.patch.object(
            diagnostic_ops, 'run_plan', side_effect=diagnostic_ops.DiagnosticThrottled('过于频繁'),
        ), mock.patch(
            'netops.inventory.diagnostic_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch(
            'netops.inventory.diagnostic_views.mirror_failure',
        ) as failure:
            from netops.inventory.diagnostic_views import DiagnosticThrottled

            with self.assertRaises(DiagnosticThrottled):
                _call_view(DiagnosticRunView(), _request({'symptom': 'x'}), 'device-1')
        failure.assert_called_once()
