"""交换机堆叠成员：参数校验、导入、对账、更换与路由单元测试。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import stack_member_ops, views as inventory_views
from netops.inventory.views import DeviceViewSet, StackMemberViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


def _row(**overrides):
    row = {
        'stack_asset_tag': 'stack-core',
        'member_number': 1,
        'physical_asset_tag': 'SW-01',
        'serial_number': 'SN-1',
        'model': 'S5735',
        'rack_name': 'R1',
        'u_start': 10,
        'u_height': 1,
        'notes': '',
    }
    row.update(overrides)
    return row


class _FakeManager:
    def __init__(self, device):
        self.device = device

    def filter(self, **kwargs):
        return self

    def first(self):
        return self.device


class NormalizeRowsTests(SimpleTestCase):
    def test_defaults_and_trim(self):
        rows = stack_member_ops._normalize_rows([_row(notes='  ok  ', u_start='')])
        self.assertEqual(rows[0]['row_number'], 1)
        self.assertEqual(rows[0]['notes'], 'ok')
        self.assertIsNone(rows[0]['u_start'])
        self.assertEqual(rows[0]['u_height'], 1)

    def test_rejects_invalid_shapes(self):
        with self.assertRaisesMessage(ValueError, 'rows 必须是数组'):
            stack_member_ops._normalize_rows('x')
        with self.assertRaisesMessage(ValueError, '请至少提供一行'):
            stack_member_ops._normalize_rows([])
        with self.assertRaisesMessage(ValueError, '单次最多导入 1000 行'):
            stack_member_ops._normalize_rows([_row()] * 1001)

    def test_rejects_field_errors(self):
        with self.assertRaisesMessage(ValueError, '堆叠资产标签不能为空'):
            stack_member_ops._normalize_rows([_row(stack_asset_tag='')])
        with self.assertRaisesMessage(ValueError, '成员编号必须在 1 到 64 之间'):
            stack_member_ops._normalize_rows([_row(member_number=0)])
        with self.assertRaisesMessage(ValueError, '成员编号必须是整数'):
            stack_member_ops._normalize_rows([_row(member_number='abc')])
        with self.assertRaisesMessage(ValueError, '机架 U 高必须在 1 到 48 之间'):
            stack_member_ops._normalize_rows([_row(u_height=49)])


class StackMemberServiceTests(SimpleTestCase):
    def test_list_without_asset_link_is_empty(self):
        self.assertEqual(
            stack_member_ops.list_members(''),
            {'asset_id': '', 'linked': False, 'items': []},
        )

    def test_list_calls_engine_with_history_flag(self):
        fake = SimpleNamespace(
            list_stack_members=mock.Mock(return_value=[{'id': 'm1'}, 'ignored']),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            payload = stack_member_ops.list_members('asset-1', include_history=True)
        self.assertTrue(payload['linked'])
        self.assertEqual(payload['items'], [{'id': 'm1'}])
        fake.list_stack_members.assert_called_once_with('asset-1', include_history=True)

    def test_preview_translates_conflicts(self):
        engine_payload = {
            'summary': {'total': 1, 'create': 0, 'update': 0, 'existing': 0, 'conflict': 1},
            'items': [{
                'row_number': 1,
                'action': 'conflict',
                'conflicts': [{
                    'row_number': 1,
                    'field': 'stack_asset_tag',
                    'message': 'Logical stack asset not found: stack-x',
                }],
            }],
            'conflicts': [{
                'row_number': 1,
                'field': 'stack_asset_tag',
                'message': 'Logical stack asset not found: stack-x',
            }],
            'can_commit': False,
        }
        fake = SimpleNamespace(
            preview_stack_member_import=mock.Mock(return_value=engine_payload),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            payload = stack_member_ops.preview([_row()])
        self.assertFalse(payload['can_commit'])
        self.assertEqual(payload['conflicts'][0]['message'], '未找到堆叠逻辑资产：stack-x。')
        self.assertEqual(payload['conflicts'][0]['field_label'], '堆叠资产标签')
        self.assertEqual(
            payload['items'][0]['conflicts'][0]['message'],
            '未找到堆叠逻辑资产：stack-x。',
        )
        self.assertEqual(
            fake.preview_stack_member_import.call_args.kwargs['tenant_id'],
            'tenant-default',
        )

    def test_commit_conflict_becomes_409_error(self):
        fake = SimpleNamespace(
            commit_stack_member_import=mock.Mock(side_effect=ValueError('conflict')),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '堆叠成员导入存在冲突'):
                stack_member_ops.commit([_row()], 'tester', USER)

    def test_commit_passes_audit_context_and_normalizes_result(self):
        fake = SimpleNamespace(
            commit_stack_member_import=mock.Mock(return_value={
                'ok': True,
                'created': 1,
                'updated': 2,
                'unchanged': 3,
                'created_ids': ['m1'],
                'updated_ids': ['m2', 'm3'],
            }),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            payload = stack_member_ops.commit([_row()], 'tester', USER)
        self.assertEqual(payload['created'], 1)
        self.assertEqual(payload['unchanged'], 3)
        context = fake.commit_stack_member_import.call_args.kwargs['audit_context']
        self.assertEqual(context, {'actor_username': 'tester', 'actor_role': 'Operator'})

    def test_reconcile_requires_asset_and_counts(self):
        with self.assertRaisesMessage(ValueError, '未关联物理资产'):
            stack_member_ops.reconcile('')
        fake = SimpleNamespace(
            reconcile_stack_members_with_snmp=mock.Mock(return_value={
                'asset_id': 'asset-1',
                'reconciled_at': '2026-01-01T00:00:00+00:00',
                'matched_members': [{'member_id': 'm1'}],
                'missing_members': [{'member_id': 'm2'}],
                'mismatched_members': [{'member_id': 'm3'}],
                'unregistered_chassis': [{'entity_index': 9}],
            }),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            payload = stack_member_ops.reconcile('asset-1')
        self.assertEqual(payload['matched_count'], 1)
        self.assertEqual(payload['missing_count'], 1)
        self.assertEqual(payload['mismatch_count'], 1)
        self.assertEqual(payload['unregistered_count'], 1)

    def test_replace_validates_and_hides_engine_error(self):
        with self.assertRaisesMessage(ValueError, '新序列号不能为空'):
            stack_member_ops.replace('m1', {}, 'tester', USER)
        fake = SimpleNamespace(
            replace_stack_member=mock.Mock(side_effect=ValueError('same sn')),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            with self.assertRaisesMessage(FileExistsError, '成员更换失败'):
                stack_member_ops.replace(
                    'm1', {'new_serial_number': 'SN-2'}, 'tester', USER,
                )

    def test_replace_returns_member_pair(self):
        fake = SimpleNamespace(
            replace_stack_member=mock.Mock(return_value={
                'retired_member': {'id': 'm1'},
                'new_member': {'id': 'm2'},
            }),
        )
        with mock.patch.object(stack_member_ops, '_service', return_value=fake):
            payload = stack_member_ops.replace(
                'm1',
                {
                    'new_serial_number': ' SN-2 ',
                    'new_physical_asset_tag': 'SW-02',
                    'notes': 'x' * 600,
                },
                'tester',
                USER,
            )
        self.assertEqual(payload['new_member']['id'], 'm2')
        kwargs = fake.replace_stack_member.call_args.kwargs
        self.assertEqual(kwargs['new_serial_number'], 'SN-2')
        self.assertEqual(len(kwargs['notes']), 500)


class StackMemberRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-device-stack-members', args=['d1']),
            '/api/netops/devices/d1/stack-members/',
        )
        self.assertEqual(
            reverse('netops-device-stack-members-reconcile', args=['d1']),
            '/api/netops/devices/d1/stack-members/reconcile/',
        )
        self.assertEqual(
            reverse('netops-stack-member-import-preview'),
            '/api/netops/stack-members/import/preview/',
        )
        self.assertEqual(
            reverse('netops-stack-member-import-commit'),
            '/api/netops/stack-members/import/',
        )
        self.assertEqual(
            reverse('netops-stack-member-replace', args=['m1']),
            '/api/netops/stack-members/m1/replace/',
        )
        match = resolve('/api/netops/stack-members/import/preview/')
        self.assertIs(match.func.cls, StackMemberViewSet)
        self.assertEqual(match.func.actions, {'post': 'import_preview'})

    def test_permissions(self):
        self.assertEqual(
            DeviceViewSet.rbac_permissions['stack_members'], 'netops.device.view',
        )
        self.assertEqual(
            DeviceViewSet.rbac_permissions['stack_members_reconcile'],
            'netops.device.manage',
        )
        for action in ('import_preview', 'import_commit', 'replace'):
            self.assertEqual(
                StackMemberViewSet.rbac_permissions[action], 'netops.device.manage',
            )


class StackMemberViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        return SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_list_returns_unlinked_payload(self):
        device = SimpleNamespace(id='d1', hostname='core-1', asset_id=None)
        with mock.patch.object(
            inventory_views.Device, 'objects', new=_FakeManager(device),
        ):
            response = DeviceViewSet().stack_members(self._request(), pk='d1')
        self.assertEqual(response.data, {'asset_id': '', 'linked': False, 'items': []})

    def test_list_missing_device_returns_404(self):
        with mock.patch.object(
            inventory_views.Device, 'objects', new=_FakeManager(None),
        ):
            with self.assertRaisesMessage(NotFound, '设备不存在'):
                DeviceViewSet().stack_members(self._request(), pk='missing')

    def test_reconcile_mirrors_result(self):
        device = SimpleNamespace(id='d1', hostname='core-1', asset_id='asset-1')
        payload = {
            'asset_id': 'asset-1',
            'matched_count': 2,
            'missing_count': 1,
            'mismatch_count': 1,
            'unregistered_count': 0,
        }
        with mock.patch.object(
            inventory_views.Device, 'objects', new=_FakeManager(device),
        ), mock.patch.object(
            inventory_views.stack_member_ops, 'reconcile', return_value=payload,
        ) as reconcile, mock.patch.object(
            inventory_views, 'mirror_event',
        ) as mirror:
            response = DeviceViewSet().stack_members_reconcile(
                self._request(), pk='d1',
            )
        self.assertEqual(response.data, payload)
        reconcile.assert_called_once_with('asset-1')
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.device.stack_members_reconcile',
        )

    def test_import_preview_returns_payload(self):
        payload = {
            'summary': {'total': 1, 'create': 1, 'update': 0,
                        'existing': 0, 'conflict': 0},
            'items': [],
            'conflicts': [],
            'can_commit': True,
        }
        with mock.patch.object(
            inventory_views.stack_member_ops, 'preview', return_value=payload,
        ) as preview, mock.patch.object(inventory_views, 'mirror_event') as mirror:
            response = StackMemberViewSet().import_preview(
                self._request({'rows': [_row()]}),
            )
        self.assertEqual(response.data, payload)
        preview.assert_called_once_with([_row()])
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.stack_member.import_preview',
        )

    def test_import_commit_uses_manage_permission_and_returns_201(self):
        payload = {
            'ok': True, 'created': 1, 'updated': 0, 'unchanged': 0,
            'created_ids': ['m1'], 'updated_ids': [],
        }
        with mock.patch.object(
            inventory_views.stack_member_ops, 'commit', return_value=payload,
        ) as commit, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            view = StackMemberViewSet()
            view.request = self._request()
            response = view.import_commit(self._request({'rows': [_row()]}))
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, payload)
        commit.assert_called_once_with([_row()], 'tester', USER)
        self.assertEqual(
            mirror.call_args.kwargs['action'],
            'netops.stack_member.import_commit',
        )

    def test_replace_mirrors_new_member(self):
        payload = {
            'retired_member': {'id': 'm1'},
            'new_member': {'id': 'm2', 'serial_number': 'SN-2',
                           'asset_id': 'asset-1', 'member_number': 1,
                           'status': 'active'},
        }
        with mock.patch.object(
            inventory_views.stack_member_ops, 'replace', return_value=payload,
        ) as replace, mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(inventory_views, 'mirror_event') as mirror:
            view = StackMemberViewSet()
            view.request = self._request()
            response = view.replace(
                self._request({'new_serial_number': 'SN-2'}), pk='m1',
            )
        self.assertEqual(response.data, payload)
        replace.assert_called_once_with('m1', {'new_serial_number': 'SN-2'}, 'tester', USER)
        self.assertEqual(
            mirror.call_args.kwargs['resource_id'], 'm2',
        )

    def test_view_translates_validation_errors(self):
        with mock.patch.object(
            inventory_views.stack_member_ops, 'preview',
            side_effect=ValueError('请至少提供一行堆叠成员数据。'),
        ):
            with self.assertRaisesMessage(ValidationError, '请至少提供一行'):
                StackMemberViewSet().import_preview(self._request({'rows': []}))