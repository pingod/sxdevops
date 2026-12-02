"""TextFSM 智能解析与动作关联选项单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import textfsm_service
from netops.config.wave2_views import TextfsmTemplateViewSet

H3C_V7 = 'h3c_comware_v7'
H3C_V5 = 'h3c_comware_v5'
H3C_V9 = 'h3c_comware_v9'

DEFINITIONS = (
    {
        'action_code': 'get_version',
        'name_zh': '设备信息',
        'name_en': 'Device Information',
        'purpose': '设备版本和型号',
        'risk': 'low',
        'fields': ['version'],
        'optional_fields': ['vendor'],
        'timeout_seconds': 30,
        'raw_output_retention_days': 1,
    },
    {
        'action_code': 'get_interfaces',
        'name_zh': '接口列表',
        'name_en': 'Interfaces',
        'purpose': '接口状态与速率',
        'risk': 'low',
    },
    {
        'action_code': 'get_running_config',
        'name_zh': '运行配置',
        'name_en': 'Running config',
        'purpose': '整段配置文本',
        'risk': 'medium',
    },
    {
        'action_code': 'get_startup_config',
        'name_zh': '启动配置',
        'name_en': 'Startup config',
        'purpose': '整段配置文本',
        'risk': 'medium',
    },
    {
        'action_code': 'get_custom_thing',
        'name_zh': '',
        'name_en': '',
        'purpose': '',
        'risk': '',
    },
)

PARSE_RECORD = {'INTERFACE': 'GE0/0/1', 'STATUS': 'up', 'credential_id': 'cred-should-not-leak'}


class _FakeCatalog:
    def __init__(self, commands=None, raises=False):
        self.commands = commands or {}
        self.raises = raises
        self.profiles = []

    def iter_action_definitions(self):
        return DEFINITIONS

    def get_profile_action_commands(self, profile):
        self.profiles.append(profile)
        if self.raises:
            raise RuntimeError('profile catalog unavailable')
        if not profile.get('platform_code') and not profile.get('parser_platform'):
            return {}
        return dict(self.commands)


class _FakeTextfsm:
    def __init__(self, result=None, platform=None):
        self.result = result
        self.platform = platform
        self.calls = []

    def resolve_textfsm_platform(self, platform):
        return self.platform if self.platform is not None else (platform or None)

    def smart_parse_cli(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


class ActionOptionsTests(SimpleTestCase):
    def _call(self, catalog, platform=H3C_V7, textfsm=None):
        with mock.patch.object(
            textfsm_service, '_action_catalog', return_value=catalog,
        ), mock.patch.object(
            textfsm_service, '_textfsm', return_value=textfsm or _FakeTextfsm(),
        ):
            return textfsm_service.action_options(platform)

    def test_items_only_expose_whitelisted_fields(self):
        catalog = _FakeCatalog({'get_version': 'display version'})
        items = self._call(catalog)
        keys = {
            'action_code', 'name_zh', 'name_en', 'purpose', 'risk',
            'command', 'group_zh', 'group_en', 'available',
        }
        for item in items:
            self.assertEqual(set(item), keys)
        self.assertEqual(items[0]['action_code'], 'get_version')
        self.assertEqual(items[0]['command'], 'display version')
        self.assertTrue(items[0]['available'])
        self.assertEqual(items[0]['group_zh'], '系统状态监控')

    def test_config_dump_actions_are_excluded(self):
        catalog = _FakeCatalog({'get_running_config': 'display current-configuration'})
        codes = [item['action_code'] for item in self._call(catalog)]
        self.assertNotIn('get_running_config', codes)
        self.assertNotIn('get_startup_config', codes)

    def test_missing_command_marks_action_unavailable(self):
        catalog = _FakeCatalog({'get_version': 'display version'})
        items = self._call(catalog)
        interfaces = next(item for item in items if item['action_code'] == 'get_interfaces')
        self.assertIsNone(interfaces['command'])
        self.assertFalse(interfaces['available'])

    def test_unknown_action_falls_back_to_other_group_and_name(self):
        catalog = _FakeCatalog()
        items = self._call(catalog)
        custom = next(item for item in items if item['action_code'] == 'get_custom_thing')
        self.assertEqual(custom['group_zh'], '其他查询')
        self.assertEqual(custom['name_zh'], 'get_custom_thing')
        self.assertEqual(custom['name_en'], 'get_custom_thing')
        self.assertEqual(custom['risk'], 'low')

    def test_h3c_alias_maps_platform_profile(self):
        catalog = _FakeCatalog()
        self._call(catalog, platform=H3C_V5)
        self.assertEqual(catalog.profiles[-1]['platform_code'], 'hp_comware')
        self._call(catalog, platform=H3C_V7)
        self.assertEqual(catalog.profiles[-1]['platform_code'], 'h3c_comware')
        self._call(catalog, platform=H3C_V9)
        self.assertEqual(catalog.profiles[-1]['platform_code'], 'h3c_comware9')

    def test_huawei_vrpv8_reuses_vrp_catalog(self):
        catalog = _FakeCatalog()
        textfsm = _FakeTextfsm(platform='huawei_vrpv8')
        self._call(catalog, platform='huawei_vrpv8', textfsm=textfsm)
        self.assertEqual(catalog.profiles[-1]['parser_platform'], 'huawei_vrp')

    def test_empty_platform_returns_actions_without_commands(self):
        catalog = _FakeCatalog({'get_version': 'display version'})
        items = self._call(catalog, platform='')
        self.assertTrue(items)
        self.assertFalse(any(item['available'] for item in items))
        self.assertTrue(all(item['command'] is None for item in items))

    def test_catalog_failure_returns_empty_commands(self):
        catalog = _FakeCatalog(raises=True)
        items = self._call(catalog)
        self.assertTrue(items)
        self.assertFalse(any(item['available'] for item in items))


class SmartParseServiceTests(SimpleTestCase):
    def _call(self, payload, result, platform=None):
        textfsm = _FakeTextfsm(result=result, platform=platform)
        with mock.patch.object(textfsm_service, '_textfsm', return_value=textfsm):
            parsed = textfsm_service.smart_parse(payload)
        return parsed, textfsm

    def test_output_and_command_are_required(self):
        with self.assertRaisesRegex(ValueError, '设备输出内容不能为空'):
            self._call({'output': '   ', 'command': 'show version'}, {})
        with self.assertRaisesRegex(ValueError, '查询命令不能为空'):
            self._call({'output': 'data', 'command': ' '}, {})

    def test_success_payload_is_projected(self):
        result = {
            'success': True,
            'platform': H3C_V7,
            'command': 'display interface brief',
            'template': 'h3c_comware_v7_display_interface_brief.textfsm',
            'template_source': 'builtin',
            'confidence': 0.92345,
            'candidate_rows': 3,
            'matched_rows': 3,
            'data': [PARSE_RECORD],
            'message': '解析成功',
            'template_content': 'Value INTERFACE (\\S+)',
        }
        parsed, textfsm = self._call(
            {
                'output': 'GE0/0/1 up\n',
                'command': ' display interface brief ',
                'platform': H3C_V7,
                'version': ' v7 ',
                'model': '',
            },
            result,
        )
        self.assertTrue(parsed['success'])
        self.assertEqual(parsed['confidence'], 0.9234)
        self.assertEqual(parsed['data'], [PARSE_RECORD])
        self.assertNotIn('template_content', parsed)
        self.assertEqual(
            set(parsed),
            {
                'success', 'platform', 'command', 'template', 'template_source',
                'confidence', 'candidate_rows', 'matched_rows', 'data', 'message',
            },
        )
        self.assertEqual(textfsm.calls[-1]['command'], 'display interface brief')
        self.assertEqual(textfsm.calls[-1]['version'], 'v7')
        self.assertIsNone(textfsm.calls[-1]['model'])

    def test_unmatched_output_returns_chinese_message_without_error(self):
        parsed, _textfsm = self._call(
            {'output': 'unknown output', 'command': 'show version'},
            {
                'success': False,
                'platform': None,
                'command': 'show version',
                'template': None,
                'template_source': None,
                'confidence': 0.0,
                'candidate_rows': 0,
                'matched_rows': 0,
                'data': [],
                'message': '未找到匹配的解析模板，且未匹配到任何原生解析通道',
            },
        )
        self.assertFalse(parsed['success'])
        self.assertEqual(parsed['data'], [])
        self.assertIn('未找到匹配的解析模板', parsed['message'])

    def test_missing_message_gets_default_text(self):
        parsed, _textfsm = self._call(
            {'output': 'raw', 'command': 'show version'},
            {'success': False, 'data': []},
        )
        self.assertIn('未找到匹配的解析模板', parsed['message'])
        self.assertEqual(parsed['command'], 'show version')
        self.assertEqual(parsed['candidate_rows'], 0)

    def test_non_dict_records_are_dropped(self):
        parsed, _textfsm = self._call(
            {'output': 'raw', 'command': 'show version'},
            {'success': True, 'data': ['bad', {'INTERFACE': 'GE0/0/1'}, None]},
        )
        self.assertEqual(parsed['data'], [{'INTERFACE': 'GE0/0/1'}])
        self.assertEqual(parsed['matched_rows'], 1)

    def test_invalid_confidence_is_zero(self):
        parsed, _textfsm = self._call(
            {'output': 'raw', 'command': 'show version'},
            {'success': True, 'confidence': 'unknown', 'data': []},
        )
        self.assertEqual(parsed['confidence'], 0.0)


class SmartParseViewTests(SimpleTestCase):
    def _view(self):
        view = TextfsmTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
            data={},
            query_params={},
        )
        return view

    def test_smart_parse_action_returns_service_payload(self):
        view = self._view()
        view.request.data = {'output': 'raw', 'command': 'show version'}
        with mock.patch.object(
            textfsm_service, 'smart_parse',
            return_value={'success': True, 'data': [{'VERSION': '1.0'}]},
        ) as patched:
            response = view.smart_parse(view.request)
        patched.assert_called_once_with({'output': 'raw', 'command': 'show version'})
        self.assertEqual(response.data['data'], [{'VERSION': '1.0'}])

    def test_smart_parse_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch.object(
            textfsm_service, 'smart_parse',
            side_effect=ValueError('查询命令不能为空'),
        ):
            with self.assertRaises(ValidationError):
                view.smart_parse(view.request)

    def test_action_options_action_passes_platform(self):
        view = self._view()
        view.request.query_params = {'platform': H3C_V7}
        with mock.patch.object(
            textfsm_service, 'action_options',
            return_value=[{'action_code': 'get_version'}],
        ) as patched:
            response = view.action_options(view.request)
        patched.assert_called_once_with(H3C_V7)
        self.assertEqual(response.data, {'items': [{'action_code': 'get_version'}]})

    def test_action_options_defaults_to_empty_platform(self):
        view = self._view()
        with mock.patch.object(
            textfsm_service, 'action_options', return_value=[],
        ) as patched:
            response = view.action_options(view.request)
        patched.assert_called_once_with('')
        self.assertEqual(response.data, {'items': []})
