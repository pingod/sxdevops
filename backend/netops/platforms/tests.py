"""平台注册与版本的单元测试（不访问 nexora 数据库）。"""
import os

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.platforms import librenms, services
from netops.platforms.urls import router
from netops.platforms.views import (
    LibreNMSBindingViewSet,
    LibreNMSInstanceViewSet,
    PlatformProfileViewSet,
    PlatformRegistryViewSet,
    PlatformReleaseViewSet,
)


class PlatformRouteTests(SimpleTestCase):
    def test_wave8_platform_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'platforms',
                'platforms/profiles',
                'platforms/releases',
                'platforms/librenms/instances',
                'platforms/librenms/bindings',
            },
        )

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_platforms')
        self.assertEqual(config.name, 'netops.platforms')

    def test_platform_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-platform-profile-list'),
            '/api/netops/platforms/profiles/',
        )
        self.assertEqual(
            reverse('netops-platform-profile-health', args=['p-1']),
            '/api/netops/platforms/profiles/p-1/health/',
        )
        self.assertEqual(
            reverse('netops-platform-profile-releases', args=['p-1']),
            '/api/netops/platforms/profiles/p-1/releases/',
        )
        self.assertEqual(
            reverse('netops-platform-release-publish', args=['r-1']),
            '/api/netops/platforms/releases/r-1/publish/',
        )
        self.assertEqual(
            reverse(
                'netops-platform-release-update-action',
                args=['r-1', 'get_cpu'],
            ),
            '/api/netops/platforms/releases/r-1/actions/get_cpu/',
        )
        self.assertEqual(
            reverse('netops-platform-capabilities'),
            '/api/netops/platforms/capabilities/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-list'),
            '/api/netops/platforms/librenms/instances/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-health', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/health/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-devices', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/devices/',
        )
        self.assertEqual(
            reverse('netops-librenms-binding-list'),
            '/api/netops/platforms/librenms/bindings/',
        )
        self.assertEqual(
            reverse('netops-librenms-binding-upsert'),
            '/api/netops/platforms/librenms/bindings/upsert/',
        )
        self.assertEqual(
            reverse('netops-librenms-binding-disable'),
            '/api/netops/platforms/librenms/bindings/disable/',
        )
        self.assertEqual(
            reverse('netops-platform-identify'),
            '/api/netops/platforms/identify/',
        )
        self.assertEqual(
            reverse('netops-platform-device-identify', args=['d-1']),
            '/api/netops/platforms/devices/d-1/identify/',
        )
        self.assertEqual(
            reverse('netops-platform-device-bind', args=['d-1']),
            '/api/netops/platforms/devices/d-1/bind/',
        )
        self.assertEqual(
            reverse('netops-platform-action-execute'),
            '/api/netops/platforms/actions/execute/',
        )
        self.assertEqual(
            reverse('netops-platform-device-action-runs', args=['d-1']),
            '/api/netops/platforms/devices/d-1/action-runs/',
        )


class PlatformFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'platforms'])
    def test_wave8_platform_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.platform.view'))
        self.assertTrue(features.permission_enabled('netops.platform.publish'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave8_platform_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.platform.view'))

    def test_views_are_gated_by_platforms_module(self):
        for view_class in (
            PlatformRegistryViewSet,
            PlatformProfileViewSet,
            PlatformReleaseViewSet,
        ):
            self.assertEqual(view_class.netops_module, 'platforms')

    def test_release_workflow_requires_publish_permission(self):
        self.assertEqual(
            PlatformReleaseViewSet.rbac_permissions['publish'],
            'netops.platform.publish',
        )
        self.assertEqual(
            PlatformReleaseViewSet.rbac_permissions['submit'],
            'netops.platform.manage',
        )
        self.assertEqual(
            PlatformProfileViewSet.rbac_permissions['rollback'],
            'netops.platform.publish',
        )
        self.assertEqual(
            PlatformRegistryViewSet.rbac_permissions['action_preview'],
            'netops.platform.manage',
        )
        self.assertEqual(
            PlatformRegistryViewSet.rbac_permissions['identify'],
            'netops.platform.view',
        )
        self.assertEqual(
            PlatformRegistryViewSet.rbac_permissions['device_bind'],
            'netops.platform.manage',
        )
        self.assertEqual(
            PlatformRegistryViewSet.rbac_permissions['action_execute'],
            'netops.platform.manage',
        )
        self.assertEqual(
            PlatformRegistryViewSet.rbac_permissions['device_action_runs'],
            'netops.platform.view',
        )


class PlatformPayloadTests(SimpleTestCase):
    def test_profile_code_must_be_lower_snake_case(self):
        with self.assertRaisesMessage(ValueError, 'platform_code'):
            services.profile_payload({
                'platform_code': 'Bad Code',
                'connection_driver': 'ssh',
                'parser_platform': 'ios',
            })

    def test_profile_create_requires_identity_fields(self):
        with self.assertRaisesMessage(ValueError, 'connection_driver 不能为空'):
            services.profile_payload({'platform_code': 'cisco_ios'})

    def test_profile_partial_update_allows_single_field(self):
        payload = services.profile_payload({'name_zh': '思科 IOS'}, partial=True)
        self.assertEqual(payload, {'name_zh': '思科 IOS'})

    def test_release_defaults_to_read_only_policy(self):
        self.assertEqual(
            services.release_payload({}), {'safety_policy': {'read_only': True}}
        )

    def test_release_rejects_non_object_policy(self):
        with self.assertRaisesMessage(ValueError, 'safety_policy 必须是对象'):
            services.release_payload({'safety_policy': ['read_only']})

    def test_action_requires_command(self):
        with self.assertRaisesMessage(ValueError, 'command 不能为空'):
            services.action_payload({'field_contract': {}})

    def test_transition_rejects_unknown_event(self):
        with self.assertRaisesMessage(ValueError, '不支持的版本流转动作'):
            services.transition_event('delete')

    def test_conflict_status_is_normalized(self):
        self.assertEqual(services.conflict_status('open'), 'OPEN')
        with self.assertRaisesMessage(ValueError, '冲突状态'):
            services.conflict_status('pending')

    def test_health_and_conflict_limits_are_bounded(self):
        self.assertEqual(services.range_hours(None), 168)
        with self.assertRaisesMessage(ValueError, 'range_hours'):
            services.range_hours('999')
        self.assertEqual(services.conflict_limit(None), 100)
        with self.assertRaisesMessage(ValueError, 'limit'):
            services.conflict_limit('0')

    def test_preview_requires_safe_action_code(self):
        with self.assertRaisesMessage(ValueError, 'action_code'):
            services.preview_payload({
                'device_id': 'd-1',
                'action_code': 'Get CPU',
            })

    def test_execute_payload_reuses_preview_contract(self):
        with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
            services.execute_payload({'action_code': 'get_cpu'})
        with self.assertRaisesMessage(ValueError, 'parameters 必须是对象'):
            services.execute_payload({
                'device_id': 'd-1',
                'action_code': 'get_cpu',
                'parameters': ['bad'],
            })
        self.assertEqual(
            services.execute_payload({
                'device_id': 'd-1',
                'action_code': 'get_cpu',
            }),
            {'device_id': 'd-1', 'action_code': 'get_cpu', 'parameters': {}},
        )

    def test_action_run_limit_is_bounded(self):
        with self.assertRaisesMessage(ValueError, 'limit'):
            services.action_runs('d-1', {}, limit=0)
        with self.assertRaisesMessage(ValueError, 'limit'):
            services.action_runs('d-1', {}, limit=101)
        with self.assertRaisesMessage(ValueError, 'device_id'):
            services.action_runs('', {})

class LibreNMSPayloadTests(SimpleTestCase):
    def test_instance_create_requires_name_url_and_token(self):
        with self.assertRaisesMessage(ValueError, 'display_name 必填'):
            librenms.create_instance({})
        with self.assertRaisesMessage(ValueError, 'LibreNMS 地址'):
            librenms.create_instance({
                'display_name': 'lab',
                'base_url': 'https://librenms.example.com',
                'token_credential_id': 'cred-1',
            })
        with self.assertRaisesMessage(ValueError, 'token_credential_id 必填'):
            librenms.create_instance({
                'display_name': 'lab',
                'base_url': 'http://localhost:8000',
            })

    def test_instance_cannot_be_created_enabled(self):
        with self.assertRaisesMessage(ValueError, '健康检查'):
            librenms.create_instance({
                'display_name': 'lab',
                'base_url': 'http://localhost:8000',
                'token_credential_id': 'cred-1',
                'enabled': True,
            })

    def test_instance_update_requires_fields(self):
        with self.assertRaisesMessage(ValueError, '没有可更新的字段'):
            librenms.update_instance('lnms-1', {})

    def test_boolean_fields_accept_string_forms(self):
        self.assertTrue(librenms._bool('true', 'enabled'))
        self.assertFalse(librenms._bool('off', 'enabled'))
        with self.assertRaisesMessage(ValueError, 'enabled'):
            librenms._bool('maybe', 'enabled')

    def test_safe_instance_hides_token(self):
        item = librenms._safe_instance({
            'id': 'lnms-1',
            'display_name': 'lab',
            'base_url': 'http://localhost:8000',
            'token_credential_id': 'cred-1',
            'has_token': True,
            'enabled': False,
        })
        self.assertEqual(item['id'], 'lnms-1')
        self.assertTrue(item['has_token'])
        self.assertNotIn('encrypted_password', item)

    def test_binding_desired_state_is_validated(self):
        with self.assertRaisesMessage(ValueError, 'desired_state'):
            librenms.upsert_binding('d-1', {
                'instance_id': 'lnms-1',
                'native_device_id': '1',
                'desired_state': 'paused',
            })

    def test_binding_list_rejects_unknown_state(self):
        with self.assertRaisesMessage(ValueError, 'desired_state'):
            librenms.list_bindings({'desired_state': 'paused'})

    def test_librenms_permissions_follow_platform_codes(self):
        self.assertEqual(LibreNMSInstanceViewSet.netops_module, 'platforms')
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['list'],
            'netops.platform.view',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['health'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSBindingViewSet.rbac_permissions['upsert'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSBindingViewSet.rbac_permissions['list'],
            'netops.platform.view',
        )


class PlatformIdentificationPayloadTests(SimpleTestCase):
    def test_identify_requires_observations(self):
        with self.assertRaisesMessage(ValueError, '至少一条识别命令输出'):
            services.identify_observations({}, {'username': 'tester'})

    def test_observations_accept_json_string(self):
        with self.assertRaisesMessage(ValueError, '至少一条识别命令输出'):
            services.identify_observations(
                {'observations': '{}'}, {'username': 'tester'}
            )

    def test_observations_reject_non_object(self):
        with self.assertRaisesMessage(ValueError, 'observations 必须是'):
            services.identify_observations(
                {'observations': ['show version']}, {'username': 'tester'}
            )

    def test_observations_limit_command_count(self):
        observations = {f'show {index}': 'x' for index in range(21)}
        with self.assertRaisesMessage(ValueError, '最多 20 条'):
            services.identify_observations(
                {'observations': observations}, {'username': 'tester'}
            )

    def test_bind_requires_profile(self):
        with self.assertRaisesMessage(ValueError, 'platform_profile_id 不能为空'):
            services.bind_device('d-1', {}, {'username': 'tester'})
