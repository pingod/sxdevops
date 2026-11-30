"""Wave 7 PAM 会话审计与访问申请的单元测试（不访问 nexora 数据库）。"""
import os

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.pam import jit, services
from netops.pam.urls import router
from netops.pam.views import (
    PamAccessRequestViewSet,
    PamAssetViewSet,
    PamJitGrantViewSet,
    PamSessionViewSet,
)


class PamRouteTests(SimpleTestCase):
    def test_wave7_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {'pam/sessions', 'pam/access-requests', 'pam/assets', 'pam/jit-grants'},
        )

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_pam')
        self.assertEqual(config.name, 'netops.pam')

    def test_session_routes_are_reversible(self):
        self.assertEqual(reverse('netops-pam-session-list'), '/api/netops/pam/sessions/')
        self.assertEqual(
            reverse('netops-pam-session-kill', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/kill/',
        )
        self.assertEqual(
            reverse('netops-pam-session-commands', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/commands/',
        )
        self.assertEqual(
            reverse('netops-pam-session-export'), '/api/netops/pam/sessions/export/'
        )
        self.assertEqual(
            reverse('netops-pam-session-recording', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/recording/',
        )

    def test_access_request_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-pam-access-request-list'),
            '/api/netops/pam/access-requests/',
        )
        self.assertEqual(
            reverse('netops-pam-access-request-approve', kwargs={'pk': 'r1'}),
            '/api/netops/pam/access-requests/r1/approve/',
        )
        self.assertEqual(
            reverse('netops-pam-access-request-reject', kwargs={'pk': 'r1'}),
            '/api/netops/pam/access-requests/r1/reject/',
        )
        self.assertEqual(reverse('netops-pam-asset-list'), '/api/netops/pam/assets/')

    def test_jit_grant_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-pam-jit-grant-list'), '/api/netops/pam/jit-grants/'
        )
        self.assertEqual(
            reverse('netops-pam-jit-grant-revoke', kwargs={'pk': 'jit_1'}),
            '/api/netops/pam/jit-grants/jit_1/revoke/',
        )
        self.assertEqual(
            reverse('netops-pam-jit-grant-check', kwargs={'pk': 'jit_1'}),
            '/api/netops/pam/jit-grants/jit_1/check/',
        )
        self.assertEqual(
            reverse('netops-pam-jit-grant-review', kwargs={'pk': 'jit_1'}),
            '/api/netops/pam/jit-grants/jit_1/review/',
        )


class PamFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'pam'])
    def test_wave7_permissions_follow_module_switch(self):
        for code in (
            'netops.pam.view',
            'netops.pam.request',
            'netops.pam.operate',
        ):
            self.assertTrue(features.permission_enabled(code), code)

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave7_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.pam.view'))
        self.assertTrue(features.permission_enabled('netops.view'))

    def test_views_are_gated_by_pam_module(self):
        for view_class in (
            PamSessionViewSet,
            PamAccessRequestViewSet,
            PamAssetViewSet,
            PamJitGrantViewSet,
        ):
            self.assertEqual(view_class.netops_module, 'pam', view_class.__name__)


class PamPermissionTests(SimpleTestCase):
    def _codes(self, view_class, action):
        view = view_class()
        view.action = action
        mapping = view.rbac_permissions
        return tuple([mapping[action]] if isinstance(mapping[action], str) else mapping[action])

    def test_session_reads_require_view_and_kill_requires_operate(self):
        for action_name in ('list', 'retrieve', 'commands', 'export'):
            self.assertEqual(
                self._codes(PamSessionViewSet, action_name),
                ('netops.pam.view',),
                action_name,
            )
        self.assertEqual(
            self._codes(PamSessionViewSet, 'kill'), ('netops.pam.operate',)
        )

    def test_jit_grant_permissions(self):
        self.assertEqual(
            self._codes(PamJitGrantViewSet, 'list'), ('netops.pam.view',)
        )
        self.assertEqual(
            self._codes(PamJitGrantViewSet, 'create'), ('netops.pam.operate',)
        )
        self.assertEqual(
            self._codes(PamJitGrantViewSet, 'revoke'), ('netops.pam.operate',)
        )
        self.assertEqual(
            self._codes(PamJitGrantViewSet, 'check'), ('netops.pam.view',)
        )
        self.assertEqual(
            self._codes(PamJitGrantViewSet, 'review'), ('netops.pam.operate',)
        )

    def test_access_request_permissions(self):
        self.assertEqual(
            self._codes(PamAccessRequestViewSet, 'list'), ('netops.pam.view',)
        )
        self.assertEqual(
            self._codes(PamAccessRequestViewSet, 'create'), ('netops.pam.request',)
        )
        self.assertEqual(
            self._codes(PamAccessRequestViewSet, 'approve'), ('netops.pam.operate',)
        )
        self.assertEqual(
            self._codes(PamAccessRequestViewSet, 'reject'), ('netops.pam.operate',)
        )


class PamPayloadTests(SimpleTestCase):
    def test_status_filter_maps_active_and_history(self):
        self.assertEqual(
            services._status_filter_sql('active'),
            ("status IN ('active', 'connecting')", []),
        )
        self.assertEqual(
            services._status_filter_sql('history'),
            ("status NOT IN ('active', 'connecting')", []),
        )
        self.assertEqual(services._status_filter_sql(''), (None, []))

    def test_status_filter_rejects_unknown_value(self):
        with self.assertRaisesMessage(ValueError, '会话状态无效'):
            services._status_filter_sql('paused')

    def test_risk_filter_maps_risky_and_safe(self):
        sql, params = services._risk_filter_sql('risky')
        self.assertIn("'high'", sql)
        self.assertEqual(params, [])
        sql, _ = services._risk_filter_sql('safe')
        self.assertIn("'low'", sql)
        with self.assertRaisesMessage(ValueError, '风险筛选无效'):
            services._risk_filter_sql('unknown')

    def test_numeric_risk_mapping(self):
        self.assertEqual(services._numeric_risk('L4'), 2)
        self.assertEqual(services._numeric_risk('high'), 2)
        self.assertEqual(services._numeric_risk('L2'), 1)
        self.assertEqual(services._numeric_risk('L0'), 0)

    def test_session_filters_validate_before_query(self):
        with self.assertRaisesMessage(ValueError, '访问级别筛选无效'):
            services.list_sessions(access_level='root')
        with self.assertRaisesMessage(ValueError, '接入方式筛选无效'):
            services.list_sessions(connect_method='telnet')

    def test_access_request_validates_asset_and_level(self):
        with self.assertRaisesMessage(ValueError, '请选择资产'):
            services.create_access_request(
                asset_id='', access_level='normal', reason='',
                requester_user_id='u1', requester_username='tester',
            )
        with self.assertRaisesMessage(ValueError, '访问级别无效'):
            services.create_access_request(
                asset_id='a1', access_level='root', reason='',
                requester_user_id='u1', requester_username='tester',
            )

    def test_access_request_list_status_validated(self):
        with self.assertRaisesMessage(ValueError, '访问申请状态无效'):
            services.list_access_requests(status='unknown')

    def test_paged_payload_adds_total_pages(self):
        payload = services._paged({'items': [], 'total': 41, 'page': 2, 'page_size': 20})
        self.assertEqual(payload['total_pages'], 3)
        self.assertEqual(payload['page'], 2)


class PamRecordingTests(SimpleTestCase):
    def test_recording_filename_is_sanitized(self):
        self.assertEqual(
            services.recording_filename('sess/../1', '.cast'), 'recording_sess1.cast'
        )
        self.assertEqual(
            services.recording_filename('', '.unknown'), 'recording_session.bin'
        )

    def test_recording_media_types(self):
        self.assertEqual(services.RECORDING_MEDIA_TYPES['.cast'], 'application/octet-stream')
        self.assertEqual(services.RECORDING_MEDIA_TYPES['.mp4'], 'video/mp4')
        self.assertNotIn('.exe', services.RECORDING_MEDIA_TYPES)

    def test_recording_permission_is_view(self):
        self.assertEqual(
            PamSessionViewSet.rbac_permissions['recording'], 'netops.pam.view'
        )
        self.assertEqual(PamSessionViewSet.netops_module, 'pam')


class PamJitPayloadTests(SimpleTestCase):
    def test_break_glass_requires_server_side_mfa(self):
        with self.assertRaisesMessage(PermissionError, 'MFA 动态码验证'):
            jit.create_grant(
                {'break_glass': True, 'reason': 'incident', 'allowed_actions': ['show']},
                user={'username': 'tester', 'tenant_id': ''},
                mfa_verified=False,
            )

    def test_unknown_state_is_rejected_before_query(self):
        with self.assertRaisesMessage(ValueError, '未知授权状态'):
            jit.list_grants(state='paused')

    def test_check_requires_action(self):
        with self.assertRaisesMessage(ValueError, '请提供要校验的动作'):
            jit.check_grant('jit_1', {}, user={'username': 'tester'})

    def test_scope_must_be_object(self):
        with self.assertRaisesMessage(ValueError, 'scope 必须是对象'):
            jit.create_grant(
                {'scope': ['device-1'], 'allowed_actions': ['show']},
                user={'username': 'tester'},
            )

    def test_action_lists_are_normalized(self):
        self.assertEqual(
            jit._action_list([' show ', 'show', '', 'config'], 'allowed_actions'),
            ['show', 'config'],
        )
        with self.assertRaisesMessage(ValueError, 'allowed_actions 必须是数组'):
            jit._action_list('show', 'allowed_actions')

    def test_grant_decoration_marks_expired(self):
        row = {
            'id': 'jit_1',
            'tenant_id': 'tenant-default',
            'scope_json': '{"device_ids": ["d1"]}',
            'allowed_actions_json': '["show"]',
            'denied_actions_json': '[]',
            'state': 'active',
            'starts_at': '2026-01-01T00:00:00+00:00',
            'ends_at': '2026-01-01T01:00:00+00:00',
        }
        item = jit._decorate(row)
        self.assertEqual(item['scope'], {'device_ids': ['d1']})
        self.assertEqual(item['allowed_actions'], ['show'])
        self.assertTrue(item['expired'])
        self.assertEqual(item['state_label'], '生效中')
