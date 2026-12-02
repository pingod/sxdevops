"""平台注册与版本的单元测试（不访问 nexora 数据库）。"""
import os
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.platforms import action_templates, librenms, services
from netops.platforms.urls import router
from netops.platforms.views import (
    LibreNMSBindingViewSet,
    LibreNMSInstanceViewSet,
    LibreNMSRuleViewSet,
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
                'platforms/librenms/rules',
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
            reverse('netops-librenms-instance-alerts', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/alerts/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-sync-alerts', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/alerts/sync/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-detail', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-wireless', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/wireless/',
        )
        self.assertEqual(
            reverse('netops-librenms-instance-sync-wireless', args=['lnms-1']),
            '/api/netops/platforms/librenms/instances/lnms-1/wireless/sync/',
        )
        self.assertEqual(
            reverse('netops-librenms-rules-list'),
            '/api/netops/platforms/librenms/rules/',
        )
        self.assertEqual(
            reverse('netops-librenms-rules-status'),
            '/api/netops/platforms/librenms/rules/status/',
        )
        self.assertEqual(
            reverse('netops-librenms-rules-sync'),
            '/api/netops/platforms/librenms/rules/sync/',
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
            reverse('netops-librenms-binding-bulk'),
            '/api/netops/platforms/librenms/bindings/bulk/',
        )
        self.assertEqual(
            reverse('netops-librenms-binding-bulk-disable'),
            '/api/netops/platforms/librenms/bindings/bulk/disable/',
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
            reverse('netops-platform-device-platform-detect', args=['d-1']),
            '/api/netops/platforms/devices/d-1/platform-detect/',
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
            PlatformRegistryViewSet.rbac_permissions['device_platform_detect'],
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
        self.assertEqual(LibreNMSRuleViewSet.netops_module, 'platforms')
        self.assertEqual(
            LibreNMSRuleViewSet.rbac_permissions['status'],
            'netops.platform.view',
        )
        self.assertEqual(
            LibreNMSRuleViewSet.rbac_permissions['sync'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['alerts'],
            'netops.platform.view',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['sync_alerts'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['wireless'],
            'netops.platform.view',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['sync_wireless'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSInstanceViewSet.rbac_permissions['destroy'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSBindingViewSet.rbac_permissions['bulk'],
            'netops.platform.manage',
        )
        self.assertEqual(
            LibreNMSBindingViewSet.rbac_permissions['bulk_disable'],
            'netops.platform.manage',
        )


class _WirelessConnCtx:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc_info):
        return False


class _WirelessCursor:
    def __init__(self, result=None, rowcount=0):
        self._result = result
        self.rowcount = rowcount

    def fetchone(self):
        if isinstance(self._result, list):
            return self._result[0] if self._result else None
        return self._result

    def fetchall(self):
        if isinstance(self._result, list):
            return list(self._result)
        return []


class _WirelessConn:
    def __init__(self, *results):
        self._results = list(results)
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((' '.join(str(sql).split()), params))
        result = self._results.pop(0) if self._results else None
        return _WirelessCursor(result)

    def commit(self):
        self.commits += 1


class LibreNMSWirelessSyncTests(SimpleTestCase):
    def test_wireless_controller_os_is_classified(self):
        self.assertTrue(librenms.is_wireless_controller({'os': 'arubaos', 'hardware': ''}))
        self.assertTrue(librenms.is_wireless_controller({'os': 'ciscowlc'}))
        self.assertTrue(librenms.is_wireless_controller({'os': 'ruckuswireless-unleashed'}))

    def test_generic_os_requires_wireless_model_evidence(self):
        self.assertTrue(librenms.is_wireless_controller({
            'os': 'ios', 'hardware': 'Cisco AIR-CT5508-K9',
        }))
        self.assertTrue(librenms.is_wireless_controller({
            'os': 'comware', 'display': 'H3C WX3520H WLAN Controller',
        }))
        self.assertFalse(librenms.is_wireless_controller({
            'os': 'ios', 'hardware': 'Cisco ISR4331 Router',
        }))
        self.assertFalse(librenms.is_wireless_controller({'os': 'linux'}))
        self.assertFalse(librenms.is_wireless_controller({}))

    def test_candidate_requires_native_device_id(self):
        self.assertIsNone(librenms._wireless_candidate('lnms-1', {'os': 'arubaos'}, 'now'))
        candidate = librenms._wireless_candidate(
            'lnms-1',
            {'device_id': 7, 'hostname': 'ac-1', 'os': 'ARUBAOS', 'status': 'up'},
            '2026-12-01T00:00:00+00:00',
        )
        self.assertEqual(candidate['native_device_id'], '7')
        self.assertEqual(candidate['os_key'], 'arubaos')
        self.assertEqual(candidate['hostname'], 'ac-1')

    def test_merge_plan_is_idempotent(self):
        now = '2026-12-01T00:00:00+00:00'
        candidates = [
            librenms._wireless_candidate(
                'lnms-1', {'device_id': '2', 'hostname': 'ac-2', 'os': 'arubaos'}, now,
            ),
            librenms._wireless_candidate(
                'lnms-1', {'device_id': '1', 'hostname': 'ac-1', 'os': 'ciscowlc'}, now,
            ),
        ]
        upserts, removed = librenms.plan_wireless_merge([], candidates, now)
        self.assertEqual([row['native_device_id'] for row in upserts], ['1', '2'])
        self.assertEqual(removed, [])
        state = [{
            'id': row['id'],
            'native_device_id': row['native_device_id'],
            'created_at': row['created_at'],
        } for row in upserts]

        upserts_again, removed_again = librenms.plan_wireless_merge(state, candidates, now)
        self.assertEqual(removed_again, [])
        self.assertEqual(
            [row['id'] for row in upserts_again],
            [row['id'] for row in upserts],
        )

        upserts_trimmed, removed_trimmed = librenms.plan_wireless_merge(
            state, candidates[:1], now,
        )
        self.assertEqual(len(upserts_trimmed), 1)
        self.assertEqual(removed_trimmed, ['1'])

    def test_sync_state_records_failure_and_success(self):
        conn = _WirelessConn()
        with mock.patch.object(
            librenms, 'engine_connection', lambda: _WirelessConnCtx(conn)
        ):
            librenms._record_wireless_sync(
                'lnms-1', status='failed', now='2026-12-01T00:00:00+00:00',
                error_code='unreachable', error_text='实例不可达',
            )
        sql, params = conn.statements[0]
        self.assertIn('wireless_sync_status = ?', sql)
        self.assertEqual(params[:4], ('failed', 'unreachable', '实例不可达', '2026-12-01T00:00:00+00:00'))

        conn = _WirelessConn()
        with mock.patch.object(
            librenms, 'engine_connection', lambda: _WirelessConnCtx(conn)
        ):
            librenms._record_wireless_sync(
                'lnms-1', status='synced', now='2026-12-01T00:01:00+00:00', count=3,
            )
        sql, params = conn.statements[0]
        self.assertIn('wireless_last_synced_at = ?', sql)
        self.assertIn('wireless_controller_count = ?', sql)
        self.assertEqual(
            params,
            ('synced', '', '', '2026-12-01T00:01:00+00:00', 3, '2026-12-01T00:01:00+00:00', 'lnms-1'),
        )

    def test_sync_failure_marks_instance_before_raising(self):
        instance = {
            'id': 'lnms-1', 'base_url': 'http://localhost:8000',
            'token_credential_id': 'cred-1', 'display_name': 'lab',
            'enabled': True, 'health_state': 'healthy',
        }
        load_conn = _WirelessConn(instance)
        status_conn = _WirelessConn()
        statuses = []

        def connection():
            statuses.append(len(statuses))
            return _WirelessConnCtx(status_conn if len(statuses) > 1 else load_conn)

        def fail_call(*_args, **_kwargs):
            raise librenms.LibreNMSUnavailable('LibreNMS 实例不可达')

        with mock.patch.object(librenms, 'engine_connection', connection), \
                mock.patch.object(librenms, '_instance_token', lambda *_: 'token'), \
                mock.patch.object(librenms, '_call', fail_call):
            with self.assertRaisesMessage(librenms.LibreNMSUnavailable, '不可达'):
                librenms.sync_wireless_controllers('lnms-1')

        sql, params = status_conn.statements[-1]
        self.assertIn('wireless_sync_status = ?', sql)
        self.assertEqual(params[0], 'failed')
        self.assertEqual(params[1], 'unreachable')

    def test_bulk_payload_requires_items_within_limit(self):
        with self.assertRaisesMessage(ValueError, '非空数组'):
            librenms.bulk_upsert_bindings({})
        with self.assertRaisesMessage(ValueError, '最多'):
            librenms.bulk_upsert_bindings({
                'items': [{'device_id': f'd-{index}'} for index in range(51)],
            })
        with self.assertRaisesMessage(ValueError, '非空数组'):
            librenms.bulk_disable_bindings({'device_ids': []})

    def test_bulk_binding_reports_per_item_errors(self):
        with mock.patch.object(
            librenms, 'upsert_binding', side_effect=[{'id': 'b-1'}, ValueError('实例未启用')]
        ):
            payload = librenms.bulk_upsert_bindings({
                'items': [
                    {'device_id': 'd-1', 'instance_id': 'lnms-1', 'native_device_id': '1'},
                    {'device_id': 'd-2', 'instance_id': 'lnms-1', 'native_device_id': '2'},
                    {'device_id': ''},
                ],
            })
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['succeeded'], 1)
        self.assertEqual(payload['failed'], 2)
        self.assertEqual(payload['items'][1]['error'], '实例未启用')
        self.assertEqual(payload['items'][2]['error'], 'device_id 必填')

    def test_delete_requires_force_when_bindings_exist(self):
        conn = _WirelessConn(
            {'id': 'lnms-1', 'display_name': 'lab'},
            {'total': 2},
        )
        with mock.patch.object(
            librenms, 'engine_connection', lambda: _WirelessConnCtx(conn)
        ), self.assertRaisesMessage(ValueError, '需确认后强制删除'):
            librenms.delete_instance('lnms-1')


class LibreNMSAlertMappingTests(SimpleTestCase):
    def test_rule_status_filter_rejects_unknown_value(self):
        with self.assertRaisesMessage(ValueError, '规则状态无效'):
            librenms.list_rules(status='paused')

    def test_alert_severity_maps_librenms_levels(self):
        self.assertEqual(librenms._alert_severity({'severity': 'critical'}), 'critical')
        self.assertEqual(librenms._alert_severity({'severity': 'Major'}), 'major')
        self.assertEqual(librenms._alert_severity({'severity': 'minor'}), 'warning')
        self.assertEqual(librenms._alert_severity({'severity': 'ok'}), 'info')
        self.assertEqual(librenms._alert_severity({'severity': 'unknown'}), 'major')
        self.assertEqual(librenms._alert_severity({}), 'major')

    def test_alert_severity_accepts_numeric_forms(self):
        self.assertEqual(librenms._alert_severity({'severity': 2}), 'critical')
        self.assertEqual(librenms._alert_severity({'severity': '1'}), 'warning')
        self.assertEqual(librenms._alert_severity({'severity': '0'}), 'info')

    def test_alert_id_is_deterministic_and_instance_scoped(self):
        first = librenms._alert_id('lnms-1', '42')
        self.assertEqual(first, librenms._alert_id('lnms-1', 42))
        self.assertNotEqual(first, librenms._alert_id('lnms-2', '42'))
        self.assertTrue(first.startswith('alert-lnms-'))

    def test_alert_title_prefers_nested_rule_name(self):
        self.assertEqual(
            librenms._alert_title({'rule': {'name': '接口中断'}}),
            '接口中断',
        )
        self.assertEqual(
            librenms._alert_title({'name': 'CPU 高'}),
            'CPU 高',
        )
        self.assertEqual(librenms._alert_title({}), 'LibreNMS alert')

    def test_alert_timestamp_normalizes_to_utc(self):
        self.assertEqual(
            librenms._alert_timestamp({'timestamp': '2026-01-02T03:04:05Z'}),
            '2026-01-02T03:04:05+00:00',
        )
        self.assertEqual(
            librenms._alert_timestamp({'timestamp': '2026-01-02T03:04:05+08:00'}),
            '2026-01-01T19:04:05+00:00',
        )

    def test_native_device_id_reads_nested_device(self):
        self.assertEqual(
            librenms._native_device_id({'device': {'device_id': 7}}),
            '7',
        )
        self.assertEqual(librenms._native_device_id({'device_id': '9'}), '9')
        self.assertEqual(librenms._native_device_id({}), '')


class PlatformActionTemplateTests(SimpleTestCase):
    def test_template_payload_is_validated(self):
        with self.assertRaisesMessage(ValueError, '模板名称不能为空'):
            action_templates.create_template({'id': 'sx-1'}, {})
        with self.assertRaisesMessage(ValueError, '动作编码不能为空'):
            action_templates.create_template({'id': 'sx-1'}, {'name': '巡检'})
        with self.assertRaisesMessage(ValueError, 'action_code 必须'):
            action_templates.create_template(
                {'id': 'sx-1'}, {'name': '巡检', 'action_code': 'Show Version'},
            )
        with self.assertRaisesMessage(ValueError, 'JSON 对象'):
            action_templates.create_template(
                {'id': 'sx-1'},
                {'name': '巡检', 'action_code': 'show_version', 'parameters': ['x']},
            )
        with self.assertRaisesMessage(ValueError, 'platform_code 必须'):
            action_templates.create_template(
                {'id': 'sx-1'},
                {
                    'name': '巡检', 'action_code': 'show_version',
                    'platform_code': 'Huawei VRP',
                },
            )

    def test_template_parameters_accept_json_string_and_limit_size(self):
        self.assertEqual(
            action_templates._parameters('{"interface": "GE0/0/1"}'),
            {'interface': 'GE0/0/1'},
        )
        self.assertEqual(action_templates._parameters(''), {})
        with self.assertRaisesMessage(ValueError, '超过 20000 字节'):
            action_templates._parameters({'payload': 'x' * 20001})

    def test_template_requires_netops_user(self):
        with self.assertRaisesMessage(ValueError, '网络运维用户标识'):
            action_templates.create_template(
                {}, {'name': '巡检', 'action_code': 'show_version'},
            )

    def test_batch_requires_devices_action_and_limit(self):
        with self.assertRaisesMessage(ValueError, 'device_ids 必须是非空数组'):
            action_templates.batch_execute({}, {'id': 'sx-1'})
        with self.assertRaisesMessage(ValueError, '请选择动作或参数模板'):
            action_templates.batch_execute({'device_ids': ['d-1']}, {'id': 'sx-1'})
        with self.assertRaisesMessage(ValueError, '单次最多执行 50 台设备'):
            action_templates.batch_execute(
                {'device_ids': [f'd-{index}' for index in range(51)],
                 'action_code': 'show_version'},
                {'id': 'sx-1'},
            )

    def test_batch_records_per_device_results(self):
        def fake_execute(data, user):
            if data['device_id'] == 'd-2':
                raise RuntimeError('设备不可达')
            return {'success': True, 'records': [{'if': 1}], 'parse_status': 'OK'}

        with mock.patch.object(services, 'execute_action', side_effect=fake_execute):
            payload = action_templates.batch_execute(
                {'device_ids': ['d-1', 'd-2', 'd-1'], 'action_code': 'show_version'},
                {'id': 'sx-1'},
            )
        self.assertEqual(payload['succeeded'], 1)
        self.assertEqual(payload['failed'], 1)
        self.assertEqual([item['device_id'] for item in payload['items']], ['d-1', 'd-2'])
        self.assertEqual(payload['items'][0]['record_count'], 1)
        self.assertIn('设备不可达', payload['items'][1]['error'])

    def test_template_permissions_are_declared(self):
        mapping = PlatformRegistryViewSet().rbac_permissions
        self.assertEqual(mapping['action_templates'], 'netops.platform.view')
        self.assertEqual(mapping['action_template_detail'], 'netops.platform.view')
        self.assertEqual(mapping['action_batch_execute'], 'netops.platform.manage')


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


class PlatformDetectTests(SimpleTestCase):
    USER = {'username': 'tester', 'role': 'Operator'}

    def _fake(self):
        return mock.Mock(
            identify_device=mock.Mock(return_value={'status': 'MATCHED', 'suggestions': []}),
            identify_device_from_snmp=mock.Mock(return_value=None),
            identify_device_from_inventory=mock.Mock(return_value=None),
            identify_device_live=mock.Mock(return_value={'status': 'MATCHED', 'suggestions': []}),
        )

    def test_requires_device_id(self):
        with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
            services.detect_platform_device('', {}, self.USER)

    def test_observations_skip_detection_chain(self):
        fake = self._fake()
        fake.identify_device.return_value = {
            'status': 'MATCHED', 'suggestions': [{'platform_code': 'vendor_a'}],
        }
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device(
                'd-1', {'observations': {'show version': 'VendorA OS 1.0'}}, self.USER
            )
        self.assertEqual(payload['data']['source'], 'observations')
        self.assertEqual(payload['data']['status'], 'MATCHED')
        self.assertEqual(fake.identify_device.call_args.args[0], 'd-1')
        self.assertEqual(
            fake.identify_device.call_args.args[1], {'show version': 'VendorA OS 1.0'}
        )
        fake.identify_device_from_snmp.assert_not_called()
        fake.identify_device_live.assert_not_called()

    def test_empty_observations_use_chain(self):
        fake = self._fake()
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device(
                'd-1', {'observations': {}}, self.USER
            )
        self.assertEqual(payload['data']['source'], 'cli')
        fake.identify_device.assert_not_called()
        fake.identify_device_from_snmp.assert_called_once()
        fake.identify_device_from_inventory.assert_called_once()
        fake.identify_device_live.assert_called_once()

    def test_chain_prefers_snmp_result(self):
        fake = self._fake()
        fake.identify_device_from_snmp.return_value = {
            'source': 'snmp_live', 'status': 'MATCHED', 'suggestions': [],
        }
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(payload['data']['source'], 'snmp_live')
        self.assertIn('实时 SNMP', payload['message'])
        fake.identify_device_from_inventory.assert_not_called()
        fake.identify_device_live.assert_not_called()

    def test_chain_falls_back_to_inventory(self):
        fake = self._fake()
        fake.identify_device_from_inventory.return_value = {
            'source': 'snmp_inventory', 'status': 'NO_MATCH', 'suggestions': [],
        }
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(payload['data']['source'], 'snmp_inventory')
        self.assertIn('库存版本', payload['message'])
        fake.identify_device_live.assert_not_called()

    def test_chain_falls_back_to_cli(self):
        fake = self._fake()
        fake.identify_device_live.return_value = {
            'status': 'MATCHED', 'suggestions': [], 'commands': ['show version'],
            'output': 'raw device banner',
        }
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(payload['data']['source'], 'cli')
        self.assertEqual(payload['data']['commands'], ['show version'])
        self.assertNotIn('output', payload['data'])
        self.assertIn('CLI', payload['message'])

    def test_payload_whitelist_drops_unknown_fields(self):
        fake = self._fake()
        fake.identify_device_from_snmp.return_value = {
            'source': 'snmp_live', 'status': 'MATCHED', 'suggestions': [],
            'raw_output': 'secret banner', 'tenant_id': 'tenant-1',
        }
        with mock.patch.object(services, '_identification', return_value=fake):
            payload = services.detect_platform_device('d-1', {}, self.USER)
        self.assertNotIn('raw_output', payload['data'])
        self.assertNotIn('tenant_id', payload['data'])

    def test_device_not_found_maps_to_404(self):
        class _EngineError(ValueError):
            code = 'DEVICE_NOT_FOUND'
            status_code = 404

        fake = self._fake()
        fake.identify_device_from_snmp.side_effect = _EngineError('Device not found')
        with mock.patch.object(services, '_identification', return_value=fake):
            with self.assertRaises(services.PlatformDetectError) as ctx:
                services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(str(ctx.exception), '设备不存在')

    def test_scope_denied_maps_to_403(self):
        class _EngineError(ValueError):
            code = 'DEVICE_SCOPE_DENIED'
            status_code = 403

        fake = self._fake()
        fake.identify_device_from_snmp.side_effect = _EngineError('outside scope')
        with mock.patch.object(services, '_identification', return_value=fake):
            with self.assertRaises(services.PlatformDetectError) as ctx:
                services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(str(ctx.exception), '设备不在当前资源范围内')

    def test_unsupported_driver_maps_to_409(self):
        class _EngineError(ValueError):
            code = 'IDENTIFICATION_DRIVER_UNSUPPORTED'
            status_code = 409

        fake = self._fake()
        fake.identify_device_live.side_effect = _EngineError('unsupported')
        with mock.patch.object(services, '_identification', return_value=fake):
            with self.assertRaises(services.PlatformDetectError) as ctx:
                services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn('没有获批的识别命令', str(ctx.exception))

    def test_command_failure_maps_to_502_without_raw_message(self):
        class _EngineError(ValueError):
            code = 'IDENTIFICATION_COMMAND_FAILED'
            status_code = 502

        fake = self._fake()
        fake.identify_device_live.side_effect = _EngineError('telnet 192.0.2.10 failed')
        with mock.patch.object(services, '_identification', return_value=fake):
            with self.assertRaises(services.PlatformDetectError) as ctx:
                services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertEqual(str(ctx.exception), '设备识别命令执行失败')
        self.assertNotIn('192.0.2.10', str(ctx.exception))

    def test_unknown_error_maps_to_502(self):
        fake = self._fake()
        fake.identify_device_from_snmp.side_effect = RuntimeError('boom')
        with mock.patch.object(services, '_identification', return_value=fake):
            with self.assertRaises(services.PlatformDetectError) as ctx:
                services.detect_platform_device('d-1', {}, self.USER)
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertEqual(str(ctx.exception), '设备平台识别失败，请稍后重试')

    def test_view_returns_detection_payload(self):
        from types import SimpleNamespace

        from netops.platforms.views import PlatformRegistryViewSet

        payload = {'success': True, 'data': {'source': 'cli'}, 'message': 'ok'}
        view = PlatformRegistryViewSet()
        request = SimpleNamespace(data={}, user=SimpleNamespace(username='tester'))
        with mock.patch.object(
            services, 'detect_platform_device', return_value=payload
        ) as detect, mock.patch.object(
            PlatformRegistryViewSet, 'netops_user', return_value=self.USER
        ):
            response = view.device_platform_detect(request, device_id='d-1')
        self.assertEqual(response.data, payload)
        self.assertEqual(detect.call_args.args[0], 'd-1')

    def test_view_maps_detect_error_status(self):
        from types import SimpleNamespace

        from rest_framework.exceptions import APIException

        from netops.platforms.views import PlatformRegistryViewSet

        view = PlatformRegistryViewSet()
        request = SimpleNamespace(data={}, user=SimpleNamespace(username='tester'))
        with mock.patch.object(
            services,
            'detect_platform_device',
            side_effect=services.PlatformDetectError('设备不存在', status_code=404),
        ), mock.patch.object(
            PlatformRegistryViewSet, 'netops_user', return_value=self.USER
        ):
            with self.assertRaises(APIException) as ctx:
                view.device_platform_detect(request, device_id='d-1')
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(str(ctx.exception.detail), '设备不存在')
