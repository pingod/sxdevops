"""Wave 7 PAM 会话审计与访问申请的单元测试（不访问 nexora 数据库）。"""
import hashlib
import io
import json
import os
import pathlib
import tempfile
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.exceptions import NotFound

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.pam import control, jit, remote_desktop, replay, risk, services, tacacs, terminal, transfers
from netops.pam import views as pam_views
from netops.pam.urls import router
from netops.pam.views import (
    PamAccessRequestViewSet,
    PamAssetViewSet,
    PamBatchOperationViewSet,
    PamJitGrantViewSet,
    PamRemoteDesktopViewSet,
    PamSessionViewSet,
    PamTacacsViewSet,
)


class PamRouteTests(SimpleTestCase):
    def test_wave7_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'pam/sessions',
                'pam/approvals',
                'pam/deferred-actions',
                'pam/access-requests',
                'pam/assets',
                'pam/jit-grants',
                'pam/remote-desktop',
                'pam/batch-operations',
                'pam/tacacs',
                'pam/windows',
                'pam/change-transactions',
            },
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
        self.assertEqual(
            reverse('netops-pam-session-recording-stream', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/recording-stream/',
        )
        self.assertEqual(
            reverse('netops-pam-session-replay', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/replay/',
        )
        self.assertEqual(
            reverse('netops-pam-session-interventions', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/interventions/',
        )
        self.assertEqual(
            reverse('netops-pam-session-takeover', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/takeover/',
        )
        self.assertEqual(
            reverse('netops-pam-session-files', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/',
        )
        self.assertEqual(
            reverse('netops-pam-session-file-download', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/download/',
        )
        self.assertEqual(
            reverse('netops-pam-session-file-upload', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/upload/',
        )
        self.assertEqual(
            reverse('netops-pam-session-transfers', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/transfers/',
        )
        self.assertEqual(
            reverse('netops-pam-batch-operation-list'),
            '/api/netops/pam/batch-operations/',
        )
        self.assertEqual(
            reverse('netops-pam-batch-operation-progress', kwargs={'pk': 'b1'}),
            '/api/netops/pam/batch-operations/b1/progress/',
        )
        self.assertEqual(
            reverse('netops-pam-tacacs-list'), '/api/netops/pam/tacacs/'
        )
        self.assertEqual(
            reverse('netops-pam-tacacs-reconcile'),
            '/api/netops/pam/tacacs/reconcile/',
        )

    def test_remote_desktop_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-pam-remote-desktop-sessions'),
            '/api/netops/pam/remote-desktop/sessions/',
        )
        self.assertEqual(
            reverse(
                'netops-pam-remote-desktop-profiles',
                kwargs={'asset_id': 'a1'},
            ),
            '/api/netops/pam/remote-desktop/profiles/a1/',
        )
        self.assertEqual(
            reverse(
                'netops-pam-remote-desktop-save-profile',
                kwargs={'asset_id': 'a1', 'protocol': 'rdp'},
            ),
            '/api/netops/pam/remote-desktop/profiles/a1/rdp/',
        )
        self.assertEqual(
            reverse('netops-pam-remote-desktop-recover'),
            '/api/netops/pam/remote-desktop/recover/',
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
            PamRemoteDesktopViewSet,
            PamBatchOperationViewSet,
            PamTacacsViewSet,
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
        self.assertEqual(
            self._codes(PamSessionViewSet, 'create'), ('netops.pam.request',)
        )
        for action_name in (
            'replay', 'recording_stream', 'interventions', 'files', 'transfers',
        ):
            self.assertEqual(
                self._codes(PamSessionViewSet, action_name),
                ('netops.pam.view',),
                action_name,
            )
        for action_name in ('takeover', 'file_download', 'file_upload'):
            self.assertEqual(
                self._codes(PamSessionViewSet, action_name),
                ('netops.pam.operate',),
                action_name,
            )

    def test_batch_and_tacacs_permissions(self):
        self.assertEqual(
            self._codes(PamBatchOperationViewSet, 'list'), ('netops.pam.view',)
        )
        self.assertEqual(
            self._codes(PamBatchOperationViewSet, 'create'), ('netops.pam.operate',)
        )
        self.assertEqual(
            self._codes(PamBatchOperationViewSet, 'progress'), ('netops.pam.operate',)
        )
        self.assertEqual(
            self._codes(PamTacacsViewSet, 'list'), ('netops.pam.view',)
        )
        self.assertEqual(
            self._codes(PamTacacsViewSet, 'reconcile'), ('netops.pam.operate',)
        )

    def test_remote_desktop_permissions(self):
        self.assertEqual(
            self._codes(PamRemoteDesktopViewSet, 'sessions'),
            ('netops.pam.request',),
        )
        self.assertEqual(
            self._codes(PamRemoteDesktopViewSet, 'profiles'),
            ('netops.pam.view',),
        )
        self.assertEqual(
            self._codes(PamRemoteDesktopViewSet, 'save_profile'),
            ('netops.pam.operate',),
        )
        self.assertEqual(
            self._codes(PamRemoteDesktopViewSet, 'recover'),
            ('netops.pam.operate',),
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


class PamRecordingStreamTests(SimpleTestCase):
    class View(PamSessionViewSet):
        def __init__(self):
            super().__init__()
            self.request = SimpleNamespace()

    def _payload(self, **overrides):
        payload = {
            'filename': 'recording_s1.guac',
            'content_type': 'application/octet-stream',
        }
        payload.update(overrides)
        return payload

    def test_stream_serves_file_inline_with_audit(self):
        handle = tempfile.NamedTemporaryFile(delete=False)
        handle.write(b'4.sync;')
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        view = self.View()
        with patch.object(
            pam_views.services, 'read_recording', return_value=self._payload(path=handle.name)
        ), patch.object(pam_views, 'mirror_event') as mirror:
            response = view.recording_stream(view.request, 's1')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response['Content-Disposition'].startswith('inline;'))
        self.assertIn('recording_s1.guac', response['Content-Disposition'])
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertEqual(b''.join(response.streaming_content), b'4.sync;')
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'pam.session.recording.stream'
        )
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 's1')

    def test_stream_serves_object_storage_inline(self):
        view = self.View()
        with patch.object(
            pam_views.services,
            'read_recording',
            return_value=self._payload(stream=io.BytesIO(b'4.sync;')),
        ), patch.object(pam_views, 'mirror_event'):
            response = view.recording_stream(view.request, 's1')
        self.assertTrue(response['Content-Disposition'].startswith('inline;'))
        self.assertEqual(b''.join(response.streaming_content), b'4.sync;')

    def test_missing_session_maps_to_404(self):
        view = self.View()
        with patch.object(
            pam_views.services,
            'read_recording',
            side_effect=LookupError('PAM 会话不存在'),
        ), self.assertRaises(NotFound):
            view.recording_stream(view.request, 's1')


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


class PamTerminalPayloadTests(SimpleTestCase):
    def test_terminal_session_requires_asset(self):
        with self.assertRaisesMessage(ValueError, '请选择资产'):
            terminal.create_terminal_session(
                {},
                requester_username='tester',
                requester_user_id='u1',
                can_operate=True,
            )

    def test_terminal_session_validates_level_and_method(self):
        with self.assertRaisesMessage(ValueError, '访问级别无效'):
            terminal.create_terminal_session(
                {'asset_id': 'a1', 'access_level': 'root'},
                requester_username='tester',
                requester_user_id='u1',
                can_operate=True,
            )
        with self.assertRaisesMessage(ValueError, '暂只支持 Web 受控终端'):
            terminal.create_terminal_session(
                {'asset_id': 'a1', 'connect_method': 'agent'},
                requester_username='tester',
                requester_user_id='u1',
                can_operate=True,
            )

    def test_admin_level_requires_operate_permission(self):
        with self.assertRaisesMessage(PermissionError, '特权访问'):
            terminal.create_terminal_session(
                {'asset_id': 'a1', 'access_level': 'admin'},
                requester_username='tester',
                requester_user_id='u1',
                can_operate=False,
            )

    def test_invalid_token_is_rejected_without_query(self):
        self.assertIsNone(terminal.validate_session_token(''))
        self.assertIsNone(terminal.validate_session_token('x' * 201))


class PamRemoteDesktopPayloadTests(SimpleTestCase):
    def test_session_requires_asset_protocol_and_reason(self):
        base = {
            'requester_username': 'tester',
            'requester_user_id': 'u1',
            'can_operate': True,
        }
        with self.assertRaisesMessage(ValueError, '请选择资产'):
            remote_desktop.create_session({}, **base)
        with self.assertRaisesMessage(ValueError, '远程桌面协议无效'):
            remote_desktop.create_session(
                {'asset_id': 'a1', 'protocol': 'ssh', 'reason': 'check'},
                **base,
            )
        with self.assertRaisesMessage(ValueError, '请填写发起远程桌面的原因'):
            remote_desktop.create_session(
                {'asset_id': 'a1', 'protocol': 'rdp', 'reason': 'x'},
                **base,
            )

    def test_admin_remote_desktop_requires_permission_and_mfa(self):
        payload = {'asset_id': 'a1', 'protocol': 'rdp', 'access_level': 'admin', 'reason': 'check'}
        with self.assertRaisesMessage(PermissionError, '受控会话操作权限'):
            remote_desktop.create_session(
                payload,
                requester_username='tester',
                requester_user_id='u1',
                can_operate=False,
            )
        with self.assertRaisesMessage(PermissionError, 'MFA 动态码验证'):
            remote_desktop.create_session(
                payload,
                requester_username='tester',
                requester_user_id='u1',
                can_operate=True,
                mfa_verified=False,
            )

    def test_target_host_validation(self):
        self.assertEqual(remote_desktop._validate_host('10.0.0.10'), '10.0.0.10')
        self.assertEqual(
            remote_desktop._validate_host('host.example.com'), 'host.example.com'
        )
        for value in ('', 'http://10.0.0.10', 'user@host', 'bad host'):
            with self.assertRaisesMessage(ValueError, '资产管理地址无效'):
                remote_desktop._validate_host(value)

    def test_ticket_digest_is_sha256(self):
        self.assertEqual(
            remote_desktop._ticket_digest('ticket'),
            '14069429150abcbf244c4c2fb2c4c46a49c93ca9457263ecd9ebb176de3a58bb',
        )

    def test_recording_locations_are_session_scoped(self):
        spool, guacd = remote_desktop.recording_locations('pam-rdp-test')
        self.assertTrue(str(spool).endswith('pam-rdp-test/pam-rdp-test.guac'))
        self.assertEqual(guacd, '/recordings/pam-rdp-test')

    def test_recording_directory_is_handed_to_guacd_when_root(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.object(
                remote_desktop.os,
                'getenv',
                side_effect=lambda key, default=None: (
                    root if key == 'GUACAMOLE_RECORDING_DIR' else default
                ),
            ), patch.object(
                remote_desktop.os, 'geteuid', return_value=0, create=True
            ), patch.object(remote_desktop.os, 'chown') as chown:
                spool, guacd = remote_desktop.recording_locations('s1')
        self.assertEqual(spool, pathlib.Path(root) / 's1' / 's1.guac')
        self.assertEqual(guacd, '/recordings/s1')
        chown.assert_called_once_with(spool.parent, 1000, 1000)


class PamWebSocketRoutingTests(SimpleTestCase):
    @override_settings(NETOPS_ENABLED=True, NETOPS_MODULES=['core', 'pam'])
    def test_pam_websocket_patterns(self):
        from netops.pam import routing

        patterns = [item.pattern.regex.pattern for item in routing._build()]
        self.assertEqual(len(patterns), 3)
        self.assertTrue(any('remote-desktop' in pattern for pattern in patterns))
        self.assertTrue(any('takeover' in pattern for pattern in patterns))
        self.assertTrue(any(pattern.startswith('ws/netops/pam/') for pattern in patterns))

    @override_settings(NETOPS_ENABLED=True, NETOPS_MODULES=['core'])
    def test_pam_websocket_requires_module(self):
        from netops.pam import routing

        self.assertEqual(routing._build(), [])

    @override_settings(NETOPS_ENABLED=False)
    def test_pam_websocket_requires_netops(self):
        from netops.pam import routing

        self.assertEqual(routing._build(), [])


class PamReplayTests(SimpleTestCase):
    def test_parse_cast_returns_timeline(self):
        header = json.dumps({'version': 2, 'width': 100, 'height': 30})
        lines = [
            header,
            json.dumps([0.5, 'o', 'show version\r\n']),
            json.dumps([1.0, 'i', 'show version\r']),
            json.dumps([2.0, 'r', '120x40']),
            'not-json',
        ]
        fmt, parsed_header, events, truncated = replay._parse_cast('\n'.join(lines))
        self.assertEqual(fmt, 'asciicast')
        self.assertEqual(parsed_header['width'], 100)
        self.assertEqual([item['type'] for item in events], ['output', 'input', 'resize'])
        self.assertFalse(truncated)

    def test_parse_cast_truncates_at_event_limit(self):
        lines = [json.dumps({'version': 2}), json.dumps([0, 'o', 'a']), json.dumps([1, 'o', 'b'])]
        with patch.object(replay, 'MAX_REPLAY_EVENTS', 1):
            fmt, _header, events, truncated = replay._parse_cast('\n'.join(lines))
        self.assertEqual(fmt, 'asciicast')
        self.assertEqual(len(events), 1)
        self.assertTrue(truncated)

    @staticmethod
    def _guac(*args):
        return ','.join(f'{len(str(value))}.{value}' for value in args) + ';'

    def test_parse_guac_reads_sync_and_input(self):
        stream = ''.join([
            self._guac('size', '80', '24'),
            self._guac('sync', '1500'),
            self._guac('key', '65', '1'),
            self._guac('clipboard', 'hello'),
            self._guac('sync', '2500'),
        ])
        fmt, header, events, truncated = replay._parse_guac(stream.encode('latin-1'))
        self.assertEqual(fmt, 'guacamole')
        self.assertEqual(header, {'width': '80', 'height': '24'})
        self.assertEqual([item['type'] for item in events], ['sync', 'input', 'input', 'sync'])
        self.assertEqual(events[0]['time'], 1.5)
        self.assertEqual(events[-1]['time'], 2.5)
        self.assertFalse(truncated)

    def test_guac_decoder_skips_truncated_instruction(self):
        stream = '4.size,2.80,2.24;' + '99.sy'
        fmt, header, events, _truncated = replay._parse_guac(stream.encode('latin-1'))
        self.assertEqual(fmt, 'guacamole')
        self.assertEqual(header['width'], '80')
        self.assertEqual(events, [])


class PamCommandRiskTests(SimpleTestCase):
    @staticmethod
    def _row(index, text, action, level, *, policy='ALLOW', confirmation=0,
             accepted='accepted', dims=None):
        return {
            'command_index': index,
            'command_safe': text,
            'canonical_action': action,
            'risk_level': level,
            'risk_dimensions_json': json.dumps(dims or {}),
            'policy_decision': policy,
            'confirmation_required': confirmation,
            'accepted_state': accepted,
            'execution_status': 'recorded',
            'created_at': '2026-12-01T00:00:00+00:00',
        }

    @staticmethod
    def _session():
        return {
            'id': 's1', 'target_hostname': 'core-sw', 'status': 'closed',
            'risk_level': 'L4', 'risk_summary': 'blocked command', 'command_count': 6,
            'created_at': '2026-12-01T00:00:00+00:00',
            'connected_at': '2026-12-01T00:00:01+00:00',
            'closed_at': '2026-12-01T00:10:00+00:00',
        }

    def test_explanations_include_dimensions(self):
        text = risk.explain_command('CONFIG_CHANGE', {
            'history_repeats': 2, 'asset_criticality': 'high', 'context': 'change_window',
        })
        self.assertIn('配置变更', text)
        self.assertIn('重复 2 次', text)
        self.assertIn('资产重要度 high', text)
        self.assertIn('变更窗口', text)
        self.assertIn('凭据', risk.explain_command('CREDENTIAL_INPUT'))

    def test_invalid_dimensions_are_ignored(self):
        row = self._row(1, 'show version', 'READ_OPERATIONAL_STATE', 'L1')
        row['risk_dimensions_json'] = '{broken'
        payload = risk.build_analysis(self._session(), [row])
        self.assertEqual(payload['commands'][0]['dimensions'], {})
        self.assertIn('只读运维', payload['commands'][0]['explanation'])

    def test_analysis_counts_and_severity_order(self):
        rows = [
            self._row(1, 'configure terminal', 'CONFIG_CHANGE', 'L3',
                      policy='CONFIRM', confirmation=1, accepted='pending'),
            self._row(2, 'reload', 'DESTRUCTIVE_CHANGE', 'L4', policy='BLOCK'),
            self._row(3, 'password 123', 'CREDENTIAL_INPUT', 'L4', policy='BLOCK'),
            self._row(4, 'show version', 'READ_OPERATIONAL_STATE', 'L1'),
            self._row(5, 'save', 'CONFIG_CHANGE', 'L3'),
            self._row(6, '', 'OTHER_COMMAND', 'L2'),
        ]
        payload = risk.build_analysis(self._session(), rows)
        summary = payload['summary']
        self.assertEqual(summary['total'], 5)
        self.assertEqual(summary['levels'], {'L1': 1, 'L2': 0, 'L3': 2, 'L4': 2})
        self.assertEqual(summary['blocked'], 2)
        self.assertEqual(summary['pending_confirmation'], 1)
        self.assertEqual(summary['risky'], 4)
        kinds = [item['kind'] for item in payload['findings']]
        self.assertIn('blocked_commands', kinds)
        self.assertIn('credential_input', kinds)
        self.assertIn('destructive_commands', kinds)
        self.assertIn('pending_confirmation', kinds)
        self.assertIn('risky_ratio', kinds)
        self.assertEqual(payload['findings'][0]['severity'], 'critical')

    def test_repeated_and_config_burst_findings(self):
        rows = [
            self._row(index, 'interface Gi0/1', 'CONFIG_CHANGE', 'L3')
            for index in range(1, 6)
        ]
        payload = risk.build_analysis(self._session(), rows)
        kinds = [item['kind'] for item in payload['findings']]
        self.assertIn('config_burst', kinds)
        self.assertIn('repeated_commands', kinds)
        repeated = next(item for item in payload['findings'] if item['kind'] == 'repeated_commands')
        self.assertIn('5 次', repeated['detail'])

    def test_route_and_permissions(self):
        self.assertEqual(
            reverse('netops-pam-session-command-risk', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/command-risk/',
        )
        self.assertEqual(
            PamSessionViewSet.rbac_permissions['command_risk'], 'netops.pam.view',
        )


class _FakeResult:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row


class _FakeConn:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.statements = []
        self.committed = False

    def execute(self, sql, params=()):
        self.statements.append((sql.strip(), params))
        if sql.lstrip().upper().startswith('SELECT'):
            return _FakeResult(self.rows.pop(0) if self.rows else None)
        return _FakeResult()

    def commit(self):
        self.committed = True


class _FakeConnContext:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *args):
        return False


class _FakeSftpFile:
    def __init__(self, sftp, path):
        self.sftp = sftp
        self.path = path
        self.pos = 0

    def seek(self, pos):
        self.pos = pos

    def write(self, content):
        data = self.sftp.files[self.path]
        if self.pos > len(data):
            data.extend(b'\x00' * (self.pos - len(data)))
        data[self.pos:self.pos + len(content)] = content
        self.pos += len(content)

    def read(self, _size=-1):
        return bytes(self.sftp.files[self.path])

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeSftp:
    def __init__(self, files=None):
        self.files = {path: bytearray(data) for path, data in (files or {}).items()}
        self.existing_dirs = set()
        self.mkdirs = []
        self.removed = []

    def open(self, path, mode):
        if mode == 'wb':
            self.files[path] = bytearray()
        return _FakeSftpFile(self, path)

    def stat(self, path):
        if path in self.files:
            return SimpleNamespace(st_size=len(self.files[path]), st_mode=0o100644)
        if path in self.mkdirs or path in self.existing_dirs:
            return SimpleNamespace(st_size=0, st_mode=0o040755)
        raise IOError(f'no such file: {path}')

    def mkdir(self, path):
        self.mkdirs.append(path)

    def remove(self, path):
        self.files.pop(path, None)
        self.removed.append(path)

    def close(self):
        pass


class PamChunkUploadTests(SimpleTestCase):
    def _patch_engine(self, conn):
        return patch.object(transfers, 'engine_connection', return_value=_FakeConnContext(conn))

    @staticmethod
    def _session():
        return {'id': 's1', 'status': 'active', 'tenant_id': 't1'}

    @staticmethod
    def _row(**overrides):
        row = {
            'id': 'up_1', 'token_hash': transfers._token_hash('tok'),
            'session_id': 's1', 'actor_id': 'u1', 'file_name': 'a.bin',
            'remote_path': '/upload/a.bin', 'total_size': 8, 'received_bytes': 4,
            'mfa_verified': 1, 'state': 'active', 'created_at': '2026-12-01T00:00:00+00:00',
        }
        row.update(overrides)
        return row

    def test_validate_upload_strips_path_and_bounds_size(self):
        self.assertEqual(transfers._validate_upload('dir/a.bin', '12'), ('a.bin', 12))
        with self.assertRaisesMessage(ValueError, '请选择'):
            transfers._validate_upload('  ', 1)
        with self.assertRaisesMessage(ValueError, '整数'):
            transfers._validate_upload('a.bin', 'x')
        with self.assertRaisesMessage(ValueError, '为空'):
            transfers._validate_upload('a.bin', 0)
        with self.assertRaisesMessage(ValueError, '上传上限'):
            transfers._validate_upload('a.bin', transfers.MAX_UPLOAD_BYTES + 1)

    def test_ensure_remote_dir_creates_missing_levels(self):
        sftp = _FakeSftp()
        sftp.existing_dirs = set()
        self.assertEqual(transfers._ensure_remote_dir(sftp, '/opt/upload'), '/opt/upload')
        self.assertEqual(sftp.mkdirs, ['/opt', '/opt/upload'])

    def test_ensure_remote_dir_rejects_file_at_path(self):
        sftp = _FakeSftp({'/opt': b'x'})
        sftp.existing_dirs = set()
        with self.assertRaisesMessage(ValueError, '不是目录'):
            transfers._ensure_remote_dir(sftp, '/opt')

    def test_open_for_append_checks_remote_size(self):
        sftp = _FakeSftp({'/upload/a.bin': b'abcd'})
        handle = transfers._open_remote_for_append(sftp, '/upload/a.bin', 4)
        self.assertEqual(handle.pos, 4)
        with self.assertRaisesMessage(ValueError, '不一致'):
            transfers._open_remote_for_append(sftp, '/upload/a.bin', 2)
        with self.assertRaisesMessage(ValueError, '不存在'):
            transfers._open_remote_for_append(sftp, '/upload/missing.bin', 1)

    def test_init_upload_blocks_sensitive_file_without_mfa(self):
        with patch.object(transfers, '_session', return_value=self._session()), \
                patch.object(transfers, '_audit', return_value={}) as audit, \
                patch('netops.engine.services.pam_audit_service.evaluate_file_transfer_policy',
                      return_value={'policy_decision': 'CONFIRM'}):
            with self.assertRaisesMessage(PermissionError, 'MFA'):
                transfers.init_upload('s1', '/upload', 'config.bak', 10,
                                      actor_id='u1', user=None)
        audit.assert_called_once()

    def test_init_upload_creates_session(self):
        conn = _FakeConn(rows=[None])
        with patch.object(transfers, '_session', return_value=self._session()), \
                self._patch_engine(conn), \
                patch('netops.engine.services.pam_audit_service.evaluate_file_transfer_policy',
                      return_value={'policy_decision': 'ALLOW'}):
            payload = transfers.init_upload('s1', '/upload', 'a.bin', 12,
                                            actor_id='u1', user=None)
        self.assertTrue(payload['upload_id'].startswith('up_'))
        self.assertEqual(payload['offset'], 0)
        self.assertEqual(payload['total_size'], 12)
        self.assertEqual(len(payload['token']), 64)
        self.assertTrue(any(sql.startswith('INSERT') for sql, _ in conn.statements))
        self.assertTrue(conn.committed)

    def test_init_upload_reuses_active_upload_for_same_size(self):
        conn = _FakeConn(rows=[self._row(total_size=12, received_bytes=4)])
        with patch.object(transfers, '_session', return_value=self._session()), \
                self._patch_engine(conn), \
                patch('netops.engine.services.pam_audit_service.evaluate_file_transfer_policy',
                      return_value={'policy_decision': 'ALLOW'}):
            payload = transfers.init_upload('s1', '/upload', 'a.bin', 12,
                                            actor_id='u1', user=None)
        self.assertEqual(payload['upload_id'], 'up_1')
        self.assertEqual(payload['offset'], 4)
        self.assertTrue(any(sql.startswith('UPDATE') for sql, _ in conn.statements))
        self.assertFalse(any(sql.startswith('INSERT') for sql, _ in conn.statements))

    def test_init_upload_supersedes_upload_for_new_size(self):
        conn = _FakeConn(rows=[self._row(total_size=4, received_bytes=2)])
        with patch.object(transfers, '_session', return_value=self._session()), \
                self._patch_engine(conn), \
                patch('netops.engine.services.pam_audit_service.evaluate_file_transfer_policy',
                      return_value={'policy_decision': 'ALLOW'}):
            payload = transfers.init_upload('s1', '/upload', 'a.bin', 12,
                                            actor_id='u1', user=None)
        self.assertNotEqual(payload['upload_id'], 'up_1')
        self.assertTrue(any(
            sql.startswith('UPDATE') and 'state' in sql and 'superseded' in params
            for sql, params in conn.statements
        ))
        self.assertTrue(any(sql.startswith('INSERT') for sql, _ in conn.statements))

    def test_upload_status_returns_snapshot(self):
        with patch.object(transfers, '_authorized_upload', return_value=self._row()):
            payload = transfers.upload_status('s1', 'up_1', 'tok', actor_id='u1')
        self.assertEqual(payload['received_bytes'], 4)
        self.assertFalse(payload['completed'])

    def test_upload_chunk_rejects_offset_mismatch(self):
        with patch.object(transfers, '_session', return_value=self._session()), \
                patch.object(transfers, '_authorized_upload', return_value=self._row()), \
                patch.object(transfers, '_connect') as connect:
            with self.assertRaisesMessage(ValueError, '续传偏移不一致'):
                transfers.upload_chunk('s1', 'up_1', 'tok', 8, b'efgh',
                                       actor_id='u1', user=None)
        connect.assert_not_called()

    def test_upload_chunk_completes_and_audits(self):
        sftp = _FakeSftp({'/upload/a.bin': b'abcd'})
        conn = _FakeConn()
        with patch.object(transfers, '_session', return_value=self._session()), \
                patch.object(transfers, '_authorized_upload', return_value=self._row()), \
                patch.object(transfers, '_connect', return_value=(SimpleNamespace(close=lambda: None), sftp)), \
                self._patch_engine(conn), \
                patch.object(transfers, '_audit', return_value={'ok': True}) as audit:
            payload = transfers.upload_chunk('s1', 'up_1', 'tok', 4, b'efgh',
                                             actor_id='u1', user=None)
        self.assertTrue(payload['completed'])
        self.assertEqual(bytes(sftp.files['/upload/a.bin']), b'abcdefgh')
        self.assertEqual(payload['received_bytes'], 8)
        audit.assert_called_once()
        audit_kwargs = audit.call_args.kwargs
        self.assertEqual(audit_kwargs['content_hash'], hashlib.sha256(b'abcdefgh').hexdigest())
        self.assertTrue(any(sql.startswith('UPDATE') for sql, _ in conn.statements))

    def test_upload_chunk_rejects_checksum_mismatch(self):
        sftp = _FakeSftp({'/upload/a.bin': b'abcd'})
        with patch.object(transfers, '_session', return_value=self._session()), \
                patch.object(transfers, '_authorized_upload', return_value=self._row()), \
                patch.object(transfers, '_connect', return_value=(SimpleNamespace(close=lambda: None), sftp)), \
                self._patch_engine(_FakeConn()), \
                patch.object(transfers, '_audit', return_value={}) as audit:
            with self.assertRaisesMessage(ValueError, '校验失败'):
                transfers.upload_chunk('s1', 'up_1', 'tok', 4, b'efgh',
                                       actor_id='u1', user=None, sha256='bad')
        self.assertIn('/upload/a.bin', sftp.removed)
        audit.assert_not_called()

    def test_routes_and_permissions(self):
        self.assertEqual(
            reverse('netops-pam-session-file-upload-init', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/upload/init/',
        )
        self.assertEqual(
            reverse('netops-pam-session-file-upload-chunk', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/upload/chunk/',
        )
        self.assertEqual(
            reverse('netops-pam-session-file-upload-status', kwargs={'pk': 's1'}),
            '/api/netops/pam/sessions/s1/files/upload/status/',
        )
        for action_name in ('file_upload_init', 'file_upload_chunk', 'file_upload_status'):
            self.assertEqual(
                PamSessionViewSet.rbac_permissions[action_name], 'netops.pam.operate',
                action_name,
            )


class _FakeTacacsResult:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows or []

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _FakeTacacsConn:
    def __init__(self, events=None, state=None, duplicate=False):
        self.events = list(events or [])
        self.state = state
        self.duplicate = duplicate
        self.statements = []

    def execute(self, sql, params=()):
        text = sql.strip()
        upper = text.upper()
        self.statements.append((text, params))
        if upper.startswith('SELECT') and 'PAM_TACACS_COLLECTOR_STATE' in upper:
            return _FakeTacacsResult(self.state)
        if upper.startswith('SELECT ID FROM PAM_TACACS_ACCOUNTING_RECORDS'):
            return _FakeTacacsResult({'id': 'tacr_existing'} if self.duplicate else None)
        if 'FROM PAM_COMMAND_EVENTS' in upper:
            return _FakeTacacsResult(rows=self.events)
        if upper.startswith('UPDATE PAM_TACACS_COLLECTOR_STATE'):
            self.state = {
                'source': params[4], 'offset_bytes': params[0],
                'lines_read': params[1], 'last_run_at': params[2],
            }
        if upper.startswith('INSERT INTO PAM_TACACS_COLLECTOR_STATE'):
            self.state = {
                'source': params[0], 'offset_bytes': params[1],
                'lines_read': params[2], 'last_run_at': params[3],
            }
        return _FakeTacacsResult()

    def commit(self):
        pass


class PamTacacsCollectionTests(SimpleTestCase):
    def test_parse_accounting_line(self):
        record = tacacs.parse_accounting_line(
            'Dec  1 10:00:00 2026\tsw1\talice\ttty0\tstart\t'
            'task_id=42 service=shell priv-lvl=15 cmd=show version'
        )
        self.assertEqual(record['occurred_at'], '2026-12-01T10:00:00+00:00')
        self.assertEqual(record['host'], 'sw1')
        self.assertEqual(record['username'], 'alice')
        self.assertEqual(record['record_type'], 'start')
        self.assertEqual(record['task_id'], '42')
        self.assertEqual(record['privilege'], '15')
        self.assertEqual(record['action'], 'show version')

    def test_parse_accounting_line_defaults_year_and_quotes(self):
        record = tacacs.parse_accounting_line(
            'Jul  1 08:00:00 host user tty update cmd="configure terminal"'
        )
        self.assertEqual(record['occurred_at'][:10],
                         f'{datetime.now(timezone.utc).year}-07-01')
        self.assertEqual(record['action'], 'configure terminal')
        self.assertIsNone(tacacs.parse_accounting_line('not a tacacs line'))
        self.assertEqual(tacacs.parse_accounting_line(
            'Jul  1 08:00:00 host user tty start task_id=1')['action'], '')

    def test_collect_matches_command_event(self):
        conn = _FakeTacacsConn(events=[{
            'id': 'e1', 'session_id': 's1', 'command_safe': 'show version',
            'target_ip': 'sw1', 'target_hostname': 'sw1',
            'session_tenant': 'tenant-default',
        }])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=show version\n')
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)), \
                    patch('netops.engine.services.pam_audit_service.reconcile_tacacs_event',
                          return_value={'id': 'tac_1', 'matched': True}) as reconcile:
                summary = tacacs.collect(path, tenant_id='tenant-default')
        self.assertEqual(summary['imported'], 1)
        self.assertEqual(summary['matched'], 1)
        self.assertEqual(summary['unmatched'], 0)
        self.assertEqual(reconcile.call_args.kwargs['nexora_action'], 'show version')
        self.assertEqual(reconcile.call_args.kwargs['external_action'], 'show version')
        self.assertTrue(any(sql.startswith('UPDATE') and 'reconciliation_id' in sql
                            for sql, _ in conn.statements))

    def test_collect_records_unmatched_without_event(self):
        conn = _FakeTacacsConn(events=[])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=reload\n')
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)), \
                    patch('netops.engine.services.pam_audit_service.reconcile_tacacs_event') as reconcile:
                summary = tacacs.collect(path, tenant_id='tenant-default')
        self.assertEqual(summary['unmatched'], 1)
        self.assertEqual(summary['matched'], 0)
        reconcile.assert_not_called()

    def test_collect_skips_duplicate_lines(self):
        conn = _FakeTacacsConn(duplicate=True)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=show version\n')
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)):
                summary = tacacs.collect(path, tenant_id='tenant-default')
        self.assertEqual(summary['duplicates'], 1)
        self.assertEqual(summary['imported'], 0)

    def test_collect_dry_run_does_not_write(self):
        conn = _FakeTacacsConn()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=show ip route\n')
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)):
                summary = tacacs.collect(path, tenant_id='tenant-default', dry_run=True)
        self.assertEqual(summary['imported'], 1)
        self.assertTrue(summary['dry_run'])
        self.assertFalse(any(sql.startswith(('INSERT', 'UPDATE')) for sql, _ in conn.statements))

    def test_collect_continues_from_saved_offset(self):
        conn = _FakeTacacsConn()
        first = 'Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=show version\n'
        second = 'Dec  1 10:00:05 2026 sw1 alice tty0 stop cmd=show version\n'
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write(first + second)
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)):
                head = tacacs.collect(path, tenant_id='tenant-default', limit=1)
                tail = tacacs.collect(path, tenant_id='tenant-default', limit=1)
        self.assertEqual(head['read'], 1)
        self.assertEqual(head['offset'], len(first.encode('utf-8')))
        self.assertEqual(tail['read'], 1)
        self.assertEqual(tail['offset'], len((first + second).encode('utf-8')))

    def test_collect_resets_offset_when_log_rotated(self):
        conn = _FakeTacacsConn(state={
            'source': 'accounting.log', 'offset_bytes': 9999,
            'lines_read': 3, 'last_run_at': '2026-12-01T09:00:00+00:00',
        })
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'accounting.log')
            with open(path, 'w', encoding='utf-8') as handle:
                handle.write('Dec  1 10:00:00 2026 sw1 alice tty0 start cmd=show version\n')
            with patch.object(tacacs, 'engine_connection', return_value=_FakeConnContext(conn)):
                summary = tacacs.collect(path, tenant_id='tenant-default')
        self.assertEqual(summary['read'], 1)
        self.assertEqual(summary['imported'], 1)

    def test_collect_requires_configured_source(self):
        with patch.object(tacacs, 'configured_source', return_value=''):
            with self.assertRaisesMessage(ValueError, 'NETOPS_TACACS_ACCOUNTING_FILE'):
                tacacs.collect()

    def test_collector_status_and_schedule_skip_without_config(self):
        with patch.object(tacacs, 'configured_source', return_value=''):
            self.assertFalse(tacacs.collector_status()['configured'])
            self.assertEqual(tacacs.scheduled_collect(),
                             {'enabled': False, 'reason': 'not_configured'})

    def test_list_records_rejects_unknown_state(self):
        with self.assertRaisesMessage(ValueError, '采集状态筛选无效'):
            tacacs.list_records(state='broken')

    def test_routes_and_permissions(self):
        self.assertEqual(
            reverse('netops-pam-tacacs-collect'), '/api/netops/pam/tacacs/collect/'
        )
        self.assertEqual(
            reverse('netops-pam-tacacs-records'), '/api/netops/pam/tacacs/records/'
        )
        self.assertEqual(
            reverse('netops-pam-tacacs-collector'), '/api/netops/pam/tacacs/collector/'
        )
        for action_name in ('records', 'collector'):
            self.assertEqual(
                PamTacacsViewSet.rbac_permissions[action_name], 'netops.pam.view',
                action_name,
            )
        self.assertEqual(
            PamTacacsViewSet.rbac_permissions['collect'], 'netops.pam.operate'
        )


class PamTransferTests(SimpleTestCase):
    def test_safe_remote_path_normalizes(self):
        self.assertEqual(transfers._safe_remote_path('etc/config'), '/etc/config')
        self.assertEqual(transfers._safe_remote_path('/var/log/'), '/var/log')

    def test_safe_remote_path_rejects_parent(self):
        with self.assertRaisesMessage(ValueError, '上级目录'):
            transfers._safe_remote_path('/var/../etc')

    def test_transfer_limits_are_bounded(self):
        self.assertEqual(transfers.MAX_DOWNLOAD_BYTES, 20 * 1024 * 1024)
        self.assertEqual(transfers.MAX_UPLOAD_BYTES, 10 * 1024 * 1024)
        self.assertEqual(transfers.MAX_DIRECTORY_ENTRIES, 500)


class PamControlTests(SimpleTestCase):
    def test_group_name_is_channel_safe(self):
        self.assertEqual(control.group_name('session-1/a:b'), 'pam-session-session-1ab')

    def test_intervention_actions_include_takeover(self):
        self.assertIn('takeover', control.INTERVENTION_ACTIONS)
        self.assertIn('takeover_end', control.INTERVENTION_ACTIONS)
        self.assertIn('notify', control.ENGINE_ACTIONS)

    def test_notify_requires_message(self):
        with patch.object(
            control,
            '_session_row',
            return_value={'id': 's1', 'tenant_id': 't', 'status': 'active'},
        ):
            with self.assertRaisesMessage(ValueError, '要发送给会话用户的消息'):
                control.record_intervention(
                    session_id='s1', action='notify', actor_id='ops', reason=''
                )

    def test_unknown_action_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '不支持的会话干预动作'):
            control.record_intervention(
                session_id='s1', action='reboot', actor_id='ops'
            )

    def test_takeover_requires_open_session(self):
        with patch.object(
            control,
            '_session_row',
            return_value={'id': 's1', 'tenant_id': 't', 'status': 'closed'},
        ):
            with self.assertRaisesMessage(ValueError, '会话已结束'):
                control.record_intervention(
                    session_id='s1', action='takeover', actor_id='ops'
                )


class PamLoginMfaTests(SimpleTestCase):
    @override_settings(NETOPS_ENABLED=True)
    def test_missing_code_requests_mfa(self):
        from rbac.views import _verify_login_mfa

        user = SimpleNamespace(get_username=lambda: 'ops')
        with patch('netops.core.mfa.login_required', return_value=True):
            response = _verify_login_mfa(None, user, '')
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.data['mfa_required'])

    @override_settings(NETOPS_ENABLED=True)
    def test_invalid_code_returns_mfa_required(self):
        from rbac.views import _verify_login_mfa

        user = SimpleNamespace(get_username=lambda: 'ops')
        with patch('netops.core.mfa.login_required', return_value=True):
            with patch('netops.core.mfa.verify', side_effect=ValueError('验证码错误，请重新输入')):
                response = _verify_login_mfa(None, user, '123456')
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.data['mfa_required'])
        self.assertIn('验证码错误', response.data['detail'])

    @override_settings(NETOPS_ENABLED=True)
    def test_valid_code_passes(self):
        from rbac.views import _verify_login_mfa

        user = SimpleNamespace(get_username=lambda: 'ops')
        with patch('netops.core.mfa.login_required', return_value=True):
            with patch('netops.core.mfa.verify', return_value={'verified': True}):
                self.assertIsNone(_verify_login_mfa(None, user, '123456'))

    @override_settings(NETOPS_ENABLED=False)
    def test_netops_disabled_skips_mfa(self):
        from rbac.views import _verify_login_mfa

        user = SimpleNamespace(get_username=lambda: 'ops')
        self.assertIsNone(_verify_login_mfa(None, user, ''))


class PamRemoteDesktopPermissionTests(SimpleTestCase):
    def test_list_requires_pam_view(self):
        from netops.pam.views import PamRemoteDesktopViewSet
        self.assertEqual(
            PamRemoteDesktopViewSet.required_permissions,
            ('netops.pam.view',),
        )
