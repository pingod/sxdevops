"""配置漂移回滚预览的单元测试（不访问数据库、不连接设备、不写库）。"""
import os
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import rollback_preview_ops
from netops.config.wave2_views import ConfigDriftViewSet

SNAPSHOT = {
    'id': 'snap-1',
    'device_id': 'device-1',
    'raw_hash': 'a' * 64,
    'integrity_status': 'verified',
    'timestamp': '2026-12-02T00:00:00+00:00',
}
CURRENT = {
    'id': 'snap-2',
    'device_id': 'device-1',
    'raw_hash': 'b' * 64,
    'integrity_status': 'verified',
    'timestamp': '2026-12-03T00:00:00+00:00',
}
DEVICE = {
    'id': 'device-1',
    'hostname': 'edge-sw',
    'ip_address': '192.0.2.10',
    'platform': 'vendor-a',
    'status': 'online',
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 前缀应答目标快照、设备与最新快照。"""

    def __init__(self, snapshot=SNAPSHOT, device=DEVICE, current=CURRENT):
        self.snapshot = snapshot
        self.device = device
        self.current = current
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT * FROM CONFIG_SNAPSHOTS WHERE ID = ?'):
            return _Result([self.snapshot] if self.snapshot else [])
        if text.startswith('SELECT ID, HOSTNAME, IP_ADDRESS'):
            return _Result([self.device] if self.device else [])
        if text.startswith('SELECT * FROM CONFIG_SNAPSHOTS WHERE DEVICE_ID = ?'):
            return _Result([self.current] if self.current else [])
        return _Result()

    def commit(self):
        raise AssertionError('回滚预览不允许写库')

    @property
    def statements(self):
        return [call[0] for call in self.calls]


def _contents(mapping):
    def reader(snapshot):
        return mapping.get((snapshot or {}).get('id'), '')

    return reader


BASE_CONTENT = """hostname edge-sw
interface GigabitEthernet0/1
 description uplink
 ip address 192.0.2.10 255.255.255.0
!
"""

CURRENT_CONTENT = """hostname edge-sw
interface GigabitEthernet0/1
 description uplink-v2
 ip address 192.0.2.10 255.255.255.0
!
"""


class ScanChangeCommandsTests(SimpleTestCase):
    def test_clean_commands_are_low_risk(self):
        result = rollback_preview_ops.scan_change_commands([
            'interface GigabitEthernet0/1',
            'description uplink',
        ])
        self.assertEqual(result['max_risk'], 'low')
        self.assertFalse(result['blocked'])
        self.assertEqual(result['findings'], [])
        self.assertEqual(result['scanned_lines'], 2)

    def test_write_erase_is_blocked(self):
        result = rollback_preview_ops.scan_change_commands(['write erase'])
        self.assertTrue(result['blocked'])
        self.assertEqual(result['max_risk'], 'critical')
        finding = result['findings'][0]
        self.assertEqual(finding['action'], 'block')
        self.assertEqual(finding['line'], 1)

    def test_restore_and_format_are_blocked(self):
        for command in (
            'erase startup-config',
            'reset saved-configuration',
            'factory reset',
            'format flash:',
            'rm -rf /',
            'del /s /q C:\\config',
        ):
            with self.subTest(command=command):
                result = rollback_preview_ops.scan_change_commands([command])
                self.assertTrue(result['blocked'], command)
                self.assertEqual(result['max_risk'], 'critical')

    def test_reload_and_shutdown_require_approval(self):
        result = rollback_preview_ops.scan_change_commands([
            'reload',
            'interface GigabitEthernet0/1',
            'shutdown',
        ])
        self.assertFalse(result['blocked'])
        self.assertEqual(result['max_risk'], 'high')
        self.assertEqual([item['line'] for item in result['findings']], [1, 3])
        self.assertTrue(
            all(item['action'] == 'require_approval' for item in result['findings']),
        )

    def test_identity_and_management_changes_require_approval(self):
        for command in ('username admin', 'aaa new-model', 'line vty 0 4', 'ssh server enable'):
            with self.subTest(command=command):
                result = rollback_preview_ops.scan_change_commands([command])
                self.assertEqual(result['max_risk'], 'high')
                self.assertFalse(result['blocked'])

    def test_comments_and_blank_lines_are_ignored(self):
        result = rollback_preview_ops.scan_change_commands([
            '', '# write erase', '!', '// reload', '   ',
        ])
        self.assertEqual(result['findings'], [])
        self.assertEqual(result['scanned_lines'], 4)

    def test_multiline_payloads_are_flattened(self):
        result = rollback_preview_ops.scan_change_commands([
            'interface GigabitEthernet0/1\nshutdown',
        ])
        self.assertEqual(result['findings'][0]['line'], 2)
        self.assertEqual(result['findings'][0]['reason'], '接口或系统启停')

    def test_critical_outranks_high(self):
        result = rollback_preview_ops.scan_change_commands([
            'reload', 'erase startup-config',
        ])
        self.assertEqual(result['max_risk'], 'critical')
        self.assertTrue(result['blocked'])


class ValidationTests(SimpleTestCase):
    def test_requires_device_and_snapshot(self):
        with self.assertRaisesMessage(ValueError, '设备 ID不能为空'):
            rollback_preview_ops.preview(_Conn(), {})
        with self.assertRaisesMessage(ValueError, '快照 ID不能为空'):
            rollback_preview_ops.preview(_Conn(), {'device_id': 'device-1'})

    def test_selected_lines_must_be_positive_integers(self):
        for value in ('1,2', [0], ['x'], [True], [None], -1):
            with self.subTest(value=value):
                with self.assertRaisesMessage(ValueError, 'selected_lines'):
                    rollback_preview_ops.preview(_Conn(), {
                        'device_id': 'device-1',
                        'snapshot_id': 'snap-1',
                        'selected_lines': value,
                    })

    def test_selected_lines_are_capped(self):
        with self.assertRaisesMessage(ValueError, '一次最多'):
            rollback_preview_ops.preview(_Conn(), {
                'device_id': 'device-1',
                'snapshot_id': 'snap-1',
                'selected_lines': list(
                    range(1, rollback_preview_ops.MAX_SELECTED_LINES + 2),
                ),
            })

    def test_missing_snapshot_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '快照不存在'):
            rollback_preview_ops.preview(_Conn(snapshot=None), {
                'device_id': 'device-1', 'snapshot_id': 'snap-x',
            })

    def test_foreign_snapshot_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '快照不属于该设备'):
            rollback_preview_ops.preview(_Conn(), {
                'device_id': 'device-2', 'snapshot_id': 'snap-1',
            })

    def test_missing_device_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            rollback_preview_ops.preview(_Conn(device=None), {
                'device_id': 'device-1', 'snapshot_id': 'snap-1',
            })

    def test_unreadable_snapshot_content_is_rejected(self):
        with mock.patch.object(
            rollback_preview_ops, '_read_content', return_value='',
        ):
            with self.assertRaisesMessage(ValueError, '无法读取目标快照内容'):
                rollback_preview_ops.preview(_Conn(), {
                    'device_id': 'device-1', 'snapshot_id': 'snap-1',
                })


class FullModeTests(SimpleTestCase):
    def _preview(self, conn=None, snapshot=SNAPSHOT, device=DEVICE):
        conn = conn or _Conn(snapshot=snapshot, device=device)
        with mock.patch.object(
            rollback_preview_ops, '_read_content',
            side_effect=_contents({'snap-1': BASE_CONTENT, 'snap-2': CURRENT_CONTENT}),
        ):
            return rollback_preview_ops.preview(conn, {
                'device_id': 'device-1', 'snapshot_id': 'snap-1',
            })

    def test_full_mode_is_never_executable(self):
        payload = self._preview()
        self.assertEqual(payload['mode'], 'full')
        self.assertFalse(payload['executable'])
        self.assertEqual(payload['line_count'], len(BASE_CONTENT.splitlines()))
        self.assertIn('恢复驱动', payload['warning'])

    def test_full_mode_returns_integrity_and_approval_flags(self):
        payload = self._preview()
        self.assertEqual(payload['snapshot_hash'], 'a' * 64)
        self.assertEqual(payload['integrity_status'], 'verified')
        self.assertTrue(payload['requires_change_order'])
        self.assertTrue(payload['requires_mfa'])
        self.assertTrue(payload['requires_pre_restore_backup'])
        self.assertTrue(payload['requires_rollback_timer'])
        self.assertTrue(payload['plan_id'].startswith('recovery-'))

    def test_blockers_are_explained(self):
        snapshot = {**SNAPSHOT, 'integrity_status': 'pending'}
        device = {**DEVICE, 'ip_address': '', 'status': 'offline'}
        payload = self._preview(snapshot=snapshot, device=device)
        self.assertEqual(len(payload['blockers']), 3)
        joined = ' '.join(payload['blockers'])
        self.assertIn('完整性校验', joined)
        self.assertIn('备用管理地址', joined)
        self.assertIn('在线状态', joined)

    def test_preview_is_read_only(self):
        conn = _Conn()
        self._preview(conn=conn)
        self.assertTrue(conn.statements)
        for statement in conn.statements:
            self.assertTrue(statement.startswith('SELECT'), statement)


class SelectiveModeTests(SimpleTestCase):
    def _preview(self, selected, command_map=None):
        command_map = command_map or {}
        blocks = {
            'blocks': [{
                'header': '@@ -1,3 +1,4 @@',
                'lines': [
                    {'type': 'context', 'content': 'hostname edge-sw'},
                    {'type': 'add', 'content': 'interface GigabitEthernet0/2'},
                    {'type': 'remove', 'content': 'description uplink-v2'},
                    {'type': 'add', 'content': command_map.get(2, ' description uplink')},
                    {'type': 'add', 'content': command_map.get(3, ' ip address 192.0.2.10 255.255.255.0')},
                ],
            }],
        }
        with mock.patch.object(
            rollback_preview_ops, '_read_content',
            side_effect=_contents({'snap-1': BASE_CONTENT, 'snap-2': CURRENT_CONTENT}),
        ), mock.patch.object(
            rollback_preview_ops, 'compute_diff', return_value=blocks,
        ):
            return rollback_preview_ops.preview(_Conn(), {
                'device_id': 'device-1',
                'snapshot_id': 'snap-1',
                'selected_lines': selected,
            })

    def test_selects_only_added_lines(self):
        payload = self._preview([1, 3])
        self.assertEqual(payload['mode'], 'selective')
        self.assertEqual(payload['commands'], [
            'interface GigabitEthernet0/2',
            ' ip address 192.0.2.10 255.255.255.0',
        ])
        self.assertEqual(payload['line_count'], 2)
        self.assertTrue(payload['executable'])
        self.assertFalse(payload['guard']['blocked'])

    def test_ignores_unselected_and_context_lines(self):
        payload = self._preview([99])
        self.assertEqual(payload['commands'], [])
        self.assertEqual(payload['line_count'], 0)
        self.assertTrue(payload['executable'])

    def test_blocked_command_makes_plan_ineditable(self):
        payload = self._preview([2], command_map={2: 'write erase'})
        self.assertEqual(payload['commands'], ['write erase'])
        self.assertFalse(payload['executable'])
        self.assertTrue(payload['guard']['blocked'])
        self.assertEqual(payload['guard']['max_risk'], 'critical')

    def test_high_risk_command_requires_approval_but_stays_executable(self):
        payload = self._preview([2], command_map={2: 'reload'})
        self.assertTrue(payload['executable'])
        self.assertFalse(payload['guard']['blocked'])
        self.assertEqual(payload['guard']['max_risk'], 'high')

    def test_blockers_disable_selective_plan(self):
        with mock.patch.object(
            rollback_preview_ops, '_read_content',
            side_effect=_contents({'snap-1': BASE_CONTENT, 'snap-2': CURRENT_CONTENT}),
        ), mock.patch.object(
            rollback_preview_ops, 'compute_diff',
            return_value={'blocks': [{
                'header': '@@', 'lines': [{'type': 'add', 'content': 'hostname edge-sw'}],
            }]},
        ):
            payload = rollback_preview_ops.preview(
                _Conn(snapshot={**SNAPSHOT, 'integrity_status': 'pending'}),
                {
                    'device_id': 'device-1',
                    'snapshot_id': 'snap-1',
                    'selected_lines': [1],
                },
            )
        self.assertTrue(payload['blockers'])
        self.assertFalse(payload['executable'])


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-drift-rollback-preview'),
            '/api/netops/config-drift/rollback-preview/',
        )

    def test_requires_view_permission(self):
        self.assertEqual(
            ConfigDriftViewSet.rbac_permissions['rollback_preview'],
            'netops.config.view',
        )
