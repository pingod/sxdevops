"""变更工单的单元测试（不访问 nexora 数据库）。"""
import contextlib
import os
import tempfile
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.changeorders import collaboration, services, snapshot
from netops.changeorders.urls import router
from netops.changeorders.views import ChangeOrderTemplateViewSet, ChangeOrderViewSet


class ChangeOrderRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'change-orders', 'change-order-templates'})

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_changeorders')
        self.assertEqual(config.name, 'netops.changeorders')

    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-change-order-list'), '/api/netops/change-orders/')
        self.assertEqual(
            reverse('netops-change-order-summary'),
            '/api/netops/change-orders/summary/',
        )
        self.assertEqual(
            reverse('netops-change-order-transition', args=['o-1']),
            '/api/netops/change-orders/o-1/transition/',
        )
        self.assertEqual(
            reverse('netops-change-order-bookmark', args=['o-1']),
            '/api/netops/change-orders/o-1/bookmark/',
        )
        self.assertEqual(
            reverse('netops-change-order-attachments', args=['o-1']),
            '/api/netops/change-orders/o-1/attachments/',
        )
        self.assertEqual(
            reverse('netops-change-order-attachment-detail', args=['o-1', 'att-1']),
            '/api/netops/change-orders/o-1/attachments/att-1/',
        )
        self.assertEqual(
            reverse('netops-change-order-attachment-preview', args=['o-1', 'att-1']),
            '/api/netops/change-orders/o-1/attachments/att-1/preview/',
        )
        self.assertEqual(
            reverse('netops-change-order-comments', args=['o-1']),
            '/api/netops/change-orders/o-1/comments/',
        )
        self.assertEqual(
            reverse('netops-change-order-result-review', args=['o-1']),
            '/api/netops/change-orders/o-1/result-review/',
        )
        self.assertEqual(
            reverse('netops-change-order-reminders'),
            '/api/netops/change-orders/reminders/',
        )
        self.assertEqual(
            reverse('netops-change-order-bulk-transition'),
            '/api/netops/change-orders/bulk-transition/',
        )
        self.assertEqual(
            reverse('netops-change-order-export'),
            '/api/netops/change-orders/export/',
        )
        self.assertEqual(
            reverse('netops-change-order-assignment-options'),
            '/api/netops/change-orders/assignment-options/',
        )
        self.assertEqual(
            reverse('netops-change-order-validate-ticket', args=['BG202612020001']),
            '/api/netops/change-orders/validate-ticket/BG202612020001/',
        )
        self.assertEqual(
            reverse('netops-change-order-timeline', args=['o-1']),
            '/api/netops/change-orders/o-1/timeline/',
        )
        self.assertEqual(
            reverse('netops-change-order-assignment', args=['o-1']),
            '/api/netops/change-orders/o-1/assignment/',
        )
        self.assertEqual(
            reverse('netops-change-order-verification', args=['o-1']),
            '/api/netops/change-orders/o-1/verification/',
        )
        self.assertEqual(
            reverse('netops-change-order-control-sheet', args=['o-1']),
            '/api/netops/change-orders/o-1/control-sheet/',
        )
        self.assertEqual(
            reverse('netops-change-order-emergency-review', args=['o-1']),
            '/api/netops/change-orders/o-1/emergency-review/',
        )
        self.assertEqual(
            reverse('netops-change-order-template-list'),
            '/api/netops/change-order-templates/',
        )


class ChangeOrderFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'changeorders'])
    def test_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.change.view'))
        self.assertTrue(features.permission_enabled('netops.change.manage'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.change.view'))

    def test_views_are_gated_by_module(self):
        self.assertEqual(ChangeOrderViewSet.netops_module, 'changeorders')
        self.assertEqual(ChangeOrderTemplateViewSet.netops_module, 'changeorders')

    def test_permission_mapping(self):
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['list'], 'netops.change.view'
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['transition'],
            'netops.change.manage',
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['attachments'],
            'netops.change.view',
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['attachment_preview'],
            'netops.change.view',
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['result_review'],
            'netops.change.manage',
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['bulk_transition'],
            'netops.change.manage',
        )
        self.assertEqual(
            ChangeOrderViewSet.rbac_permissions['export'],
            'netops.change.view',
        )
        self.assertEqual(
            ChangeOrderTemplateViewSet.rbac_permissions['create'],
            'netops.change.manage',
        )


class ChangeOrderPayloadTests(SimpleTestCase):
    def test_title_is_required(self):
        with self.assertRaisesMessage(ValueError, 'title 不能为空'):
            services._payload({'description': 'x'})

    def test_target_devices_must_be_collection(self):
        with self.assertRaisesMessage(ValueError, 'target_devices'):
            services._payload({'title': 'T', 'target_devices': 'd-1'})

    def test_transition_rejects_unknown_status(self):
        with self.assertRaisesMessage(ValueError, '不支持的工单状态'):
            services.transition_order('o-1', {'status': 'done'}, {'username': 't'})

    def test_transition_rejects_invalid_edge(self):
        with mock.patch.object(
            services, 'get_order', return_value={'id': 'o-1', 'status': 'draft'}
        ):
            with self.assertRaisesMessage(ValueError, '不允许的状态流转'):
                services.transition_order(
                    'o-1', {'status': 'approved'}, {'username': 't', 'role': 'Administrator'}
                )

    def test_transition_requires_initial_reviewer(self):
        with mock.patch.object(
            services, 'get_order', return_value={'id': 'o-1', 'status': 'draft'}
        ):
            with self.assertRaisesMessage(ValueError, '初审人'):
                services.transition_order(
                    'o-1', {'status': 'initial_review'}, {'username': 't'}
                )

    def test_final_approval_requires_administrator(self):
        with mock.patch.object(
            services,
            'get_order',
            return_value={'id': 'o-1', 'status': 'final_review', 'requester_id': 'u-1'},
        ):
            with self.assertRaisesMessage(ValueError, '管理员'):
                services.transition_order(
                    'o-1', {'status': 'approved'}, {'id': 'u-2', 'username': 't', 'role': 'Operator'}
                )

    def test_transition_writes_in_app_notification(self):
        order = {
            'id': 'o-1', 'status': 'draft', 'order_number': 'CHG-1',
            'title': '核心交换机升级', 'requester_id': 'u-1',
            'assigned_initial_reviewer_id': 'u-2', 'assigned_final_approver_id': '',
        }
        updated = {**order, 'status': 'initial_review'}
        engine = mock.Mock()
        engine.update_change_order.return_value = updated
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(object()),
                ), \
                mock.patch.object(services, '_engine', return_value=engine), \
                mock.patch(
                    'netops.core.notifications.user_ids_for_roles',
                    return_value=['u-admin'],
                ), \
                mock.patch(
                    'netops.core.notifications.notify_users', return_value=1,
                ) as notify:
            services.transition_order(
                'o-1', {'status': 'initial_review'},
                {'id': 'u-9', 'username': 't', 'role': 'Operator'},
            )
        notify.assert_called_once()
        recipients = set(notify.call_args.args[0])
        self.assertEqual(recipients, {'u-1', 'u-2', 'u-admin'})
        self.assertEqual(notify.call_args.kwargs['category'], 'change_order')
        self.assertEqual(notify.call_args.kwargs['ref_id'], 'o-1')
        self.assertEqual(notify.call_args.kwargs['exclude_user_id'], 'u-9')

    def test_requester_cannot_approve_own_order(self):
        with mock.patch.object(
            services,
            'get_order',
            return_value={'id': 'o-1', 'status': 'final_review', 'requester_id': 'u-1'},
        ):
            with self.assertRaisesMessage(ValueError, '申请人不能审批'):
                services.transition_order(
                    'o-1', {'status': 'approved'}, {'id': 'u-1', 'username': 't', 'role': 'Administrator'}
                )

    def test_template_requires_name(self):
        with self.assertRaisesMessage(ValueError, 'name 不能为空'):
            services.create_template({}, {'username': 't'})


class ChangeOrderCollaborationTests(SimpleTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        overrides = override_settings(NETOPS_CHANGE_ATTACHMENT_ROOT=temporary.name)
        overrides.enable()
        self.addCleanup(overrides.disable)

    def test_attachment_extension_is_restricted(self):
        class Upload:
            name = 'payload.exe'
            size = 10

            def chunks(self):
                yield b'x' * 10

        with mock.patch.object(collaboration, '_ensure_order', return_value={}):
            with self.assertRaisesMessage(ValueError, '不支持的附件类型'):
                collaboration.save_attachment('o-1', Upload(), {'username': 't'})

    def test_attachment_size_is_limited(self):
        class Upload:
            name = 'notes.txt'
            size = collaboration.MAX_ATTACHMENT_BYTES + 1

        with mock.patch.object(collaboration, '_ensure_order', return_value={}):
            with self.assertRaisesMessage(ValueError, '10 MB'):
                collaboration.save_attachment('o-1', Upload(), {'username': 't'})

    def test_attachment_preview_content_types(self):
        cases = {
            '报告.pdf': 'application/pdf',
            '截图.PNG': 'image/png',
            '现场.jpg': 'image/jpeg',
            'notes.txt': 'text/plain; charset=utf-8',
            '结果.csv': 'text/csv; charset=utf-8',
        }
        for file_name, content_type in cases.items():
            with self.subTest(file_name=file_name), mock.patch.object(
                collaboration, 'get_attachment_file',
                return_value=('/tmp/attachment', file_name),
            ):
                path, name, actual = collaboration.get_attachment_preview(
                    'o-1', 'att-1', {'username': 't'},
                )
                self.assertEqual(path, '/tmp/attachment')
                self.assertEqual(name, file_name)
                self.assertEqual(actual, content_type)

    def test_attachment_preview_rejects_office_files(self):
        with mock.patch.object(
            collaboration, 'get_attachment_file',
            return_value=('/tmp/attachment', '方案.docx'),
        ):
            with self.assertRaisesMessage(ValueError, '不支持在线预览'):
                collaboration.get_attachment_preview('o-1', 'att-1', {'username': 't'})

    def test_safe_path_rejects_escape(self):
        with self.assertRaisesMessage(ValueError, '路径不合法'):
            collaboration._safe_path('/etc/passwd')

    def test_result_review_requires_review_status(self):
        with mock.patch.object(
            collaboration, '_ensure_order',
            return_value={'id': 'o-1', 'status': 'approved'},
        ):
            with self.assertRaisesMessage(ValueError, '实施复核阶段'):
                collaboration.result_review(
                    'o-1', {'decision': 'pass', 'summary': 'ok'}, {'username': 't'},
                )

    def test_result_review_requires_permission(self):
        with mock.patch.object(
            collaboration, '_ensure_order',
            return_value={'id': 'o-1', 'status': 'implementation_review'},
        ), mock.patch.object(collaboration, '_can_result_review', return_value=False):
            with self.assertRaisesMessage(PermissionError, '复核人'):
                collaboration.result_review(
                    'o-1', {'decision': 'pass', 'summary': 'ok'}, {'username': 't'},
                )

    def test_result_review_decision_is_validated(self):
        with mock.patch.object(
            collaboration, '_ensure_order',
            return_value={'id': 'o-1', 'status': 'implementation_review'},
        ), mock.patch.object(collaboration, '_can_result_review', return_value=True):
            with self.assertRaisesMessage(ValueError, 'pass 或 fail'):
                collaboration.result_review(
                    'o-1', {'decision': 'maybe', 'summary': 'ok'}, {'username': 't'},
                )

    def test_bulk_transition_limits_orders(self):
        with self.assertRaisesMessage(ValueError, '最多处理'):
            collaboration.bulk_transition(
                [f'o-{index}' for index in range(collaboration.MAX_BULK_ORDERS + 1)],
                'cancelled', {'username': 't'},
            )

    def _fake_list_orders(self, total, calls):
        def fake(params, _user):
            calls.append(params['page'])
            start = (params['page'] - 1) * params['page_size']
            count = max(0, min(params['page_size'], total - start))
            return {
                'items': [
                    {'order_number': f'CHG-{start + index}'} for index in range(count)
                ],
                'total': total,
            }
        return fake

    def test_export_plan_streams_all_pages(self):
        calls = []
        with mock.patch.object(
            services, 'list_orders', side_effect=self._fake_list_orders(250, calls),
        ):
            rows, total, truncated = collaboration.export_plan({}, {'id': 'u-1'})
            items = list(rows)
        self.assertEqual(total, 250)
        self.assertEqual(len(items), 250)
        self.assertFalse(truncated)
        self.assertEqual(calls, [1, 2, 3])

    def test_export_plan_truncates_at_limit(self):
        calls = []
        with mock.patch.object(
            services, 'list_orders', side_effect=self._fake_list_orders(250, calls),
        ):
            rows, total, truncated = collaboration.export_plan(
                {}, {'id': 'u-1'}, limit=150,
            )
            items = list(rows)
        self.assertEqual(total, 250)
        self.assertEqual(len(items), 150)
        self.assertTrue(truncated)
        self.assertEqual(calls, [1, 2])

    def test_export_csv_row_escapes_formula(self):
        content = collaboration.export_csv_row({'order_number': '=SUM(A1)'})
        self.assertIn("'=SUM(A1)", content)

    def test_export_csv_has_bom_columns(self):
        content = collaboration.export_csv([{
            'order_number': 'CHG-1', 'title': '测试变更', 'status': 'draft',
        }])
        self.assertTrue(content.startswith('工单号,标题'))
        self.assertIn('CHG-1', content)
        self.assertIn('测试变更', content)

class _Cursor:
    def __init__(self, row=None, rows=None, rowcount=0):
        self._row = row
        self._rows = rows or []
        self.rowcount = rowcount

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _Connection:
    """按顺序返回预置结果的假连接，用于校验 SQL 与写入参数。"""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=None):
        self.calls.append((' '.join(str(sql).split()), tuple(params or ())))
        return self._responses.pop(0)

    def commit(self):
        self.commits += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _order(**overrides):
    order = {
        'id': 'o-1',
        'order_number': 'BG202612020001',
        'title': '核心交换机升级',
        'status': 'approved',
        'order_type': 'config_change',
        'requester_id': 'u-1',
        'requester_username': 'alice',
        'tenant_id': 't-1',
        'target_devices': ['dev-1'],
        'commands': ['interface Gi0/1', 'description uplink'],
        'scheduled_start': '2026-12-01T00:00:00Z',
        'scheduled_end': '2026-12-31T00:00:00Z',
        'control_sheet': {'implementer': {'id': 'u-2', 'username': 'bob'}},
        'result_detail': {},
    }
    order.update(overrides)
    return order


class SnapshotTests(SimpleTestCase):
    """审批快照、变更窗口、验证门禁与 MFA 的口径。"""

    def test_snapshot_hash_is_stable(self):
        order = _order()
        digest = snapshot.approval_snapshot_hash(order)
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(snapshot.approval_snapshot_hash(dict(order)), digest)
        # 无时区的窗口按 Asia/Shanghai 解释，与带 +08:00 的等价写法一致。
        local = _order(
            scheduled_start='2026-12-01T08:00:00',
            scheduled_end='2026-12-31T08:00:00',
        )
        aware = _order(
            scheduled_start='2026-12-01T00:00:00Z',
            scheduled_end='2026-12-31T00:00:00Z',
        )
        self.assertEqual(
            snapshot.approval_snapshot_hash(local),
            snapshot.approval_snapshot_hash(aware),
        )

    def test_snapshot_hash_covers_scope(self):
        base = snapshot.approval_snapshot_hash(_order())
        cases = [
            {'title': '其他变更'},
            {'commands': ['interface Gi0/1']},
            {'target_devices': ['dev-2']},
            {'scheduled_end': '2026-12-30T00:00:00Z'},
            {'control_sheet': {'implementer': {'id': 'u-3', 'username': 'cara'}}},
            {'control_sheet_attachments': [
                {'id': 'att-1', 'file_name': '方案.pdf', 'file_size': 10},
            ]},
        ]
        for override in cases:
            with self.subTest(override=override):
                self.assertNotEqual(
                    snapshot.approval_snapshot_hash(_order(**override)), base,
                )

    def test_snapshot_matches_requires_version_and_hash(self):
        order = _order(result_detail={})
        with self.assertRaisesMessage(ValueError, '缺少审批快照'):
            snapshot.assert_snapshot_matches(order)
        current = snapshot.approval_snapshot_hash(order)
        with self.assertRaisesMessage(ValueError, '旧版审批快照'):
            snapshot.assert_snapshot_matches(_order(result_detail={
                'approval_snapshot_hash': current, 'approval_snapshot_version': 1,
            }))
        with self.assertRaisesMessage(ValueError, '快照已变化'):
            snapshot.assert_snapshot_matches(_order(result_detail={
                'approval_snapshot_hash': 'x' * 64,
                'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
            }))
        self.assertEqual(
            snapshot.assert_snapshot_matches(_order(result_detail={
                'approval_snapshot_hash': current,
                'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
            })),
            current,
        )

    def test_window_approvable_allows_future_but_not_expired(self):
        from datetime import datetime, timezone

        order = _order(
            scheduled_start='2026-12-01T00:00:00Z',
            scheduled_end='2026-12-31T00:00:00Z',
        )
        start, end = snapshot.assert_window_approvable(
            order, now=datetime(2026, 11, 1, tzinfo=timezone.utc),
        )
        self.assertLess(start, end)
        with self.assertRaisesMessage(ValueError, '已结束'):
            snapshot.assert_window_approvable(
                order, now=datetime(2027, 1, 1, tzinfo=timezone.utc),
            )
        with self.assertRaisesMessage(ValueError, '变更窗口缺失'):
            snapshot.assert_window_approvable(_order(scheduled_start=''))

    def test_window_open_requires_running_window(self):
        from datetime import datetime, timezone

        order = _order(
            scheduled_start='2026-12-01T00:00:00Z',
            scheduled_end='2026-12-31T00:00:00Z',
        )
        snapshot.assert_window_open(
            order, now=datetime(2026, 12, 10, tzinfo=timezone.utc),
        )
        with self.assertRaisesMessage(ValueError, '尚未开始'):
            snapshot.assert_window_open(
                order, now=datetime(2026, 11, 1, tzinfo=timezone.utc),
            )
        with self.assertRaisesMessage(ValueError, '已结束'):
            snapshot.assert_window_open(
                order, now=datetime(2027, 1, 1, tzinfo=timezone.utc),
            )
        with self.assertRaisesMessage(ValueError, '变更窗口无效'):
            snapshot.assert_window_open(_order(
                scheduled_start='2026-12-31T00:00:00Z',
                scheduled_end='2026-12-01T00:00:00Z',
            ))

    def test_explicit_execution_profile_rejects_bare_admin(self):
        with self.assertRaisesMessage(PermissionError, '执行权限配置'):
            snapshot.assert_explicit_execution_profile(
                {'role': 'Administrator'}, 'command',
            )
        snapshot.assert_explicit_execution_profile(
            {'role': 'Administrator', 'role_profile': 'network_admin'}, 'command',
        )
        snapshot.assert_explicit_execution_profile(
            {'role': 'Operator'}, 'command',
        )

    def test_mfa_window_and_identity(self):
        from datetime import datetime, timedelta, timezone

        now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
        fresh = _order(result_detail={
            'mfa_verified_at': now.isoformat(),
            'mfa_verified_by_id': 'u-2',
            'mfa_verified_by': 'bob',
        })
        snapshot.assert_mfa_valid(fresh, 'u-2', 'bob', now=now)
        with self.assertRaisesMessage(PermissionError, '身份与当前账号不一致'):
            snapshot.assert_mfa_valid(fresh, 'u-9', 'bob', now=now)
        stale = _order(result_detail={
            'mfa_verified_at': (now - timedelta(minutes=10)).isoformat(),
            'mfa_verified_by_id': 'u-2',
            'mfa_verified_by': 'bob',
        })
        with self.assertRaisesMessage(PermissionError, 'MFA 已过期'):
            snapshot.assert_mfa_valid(stale, 'u-2', 'bob', now=now)
        missing = _order(result_detail={
            'mfa_verified_at': '',
            'mfa_verified_by_id': 'u-2',
            'mfa_verified_by': 'bob',
        })
        with self.assertRaisesMessage(PermissionError, '缺少有效的 MFA 记录'):
            snapshot.assert_mfa_valid(missing, 'u-2', 'bob', now=now)

    def test_verification_requires_passing_technical_record(self):
        order = _order()
        current = snapshot.approval_snapshot_hash(order)
        with self.assertRaisesMessage(ValueError, '技术验证'):
            snapshot.assert_verification_complete(order)
        failed = _order(result_detail={
            'verification_records': [{
                'kind': 'technical', 'result': 'failed',
                'approval_snapshot_hash': current,
            }],
        })
        with self.assertRaisesMessage(ValueError, '技术验证'):
            snapshot.assert_verification_complete(failed)
        passed = _order(result_detail={
            'verification_records': [{
                'kind': 'technical', 'result': 'passed',
                'approval_snapshot_hash': current,
            }],
        })
        snapshot.assert_verification_complete(passed)
        # 快照变化后旧验证记录不再生效。
        changed = _order(title='改名', result_detail={
            'verification_records': [{
                'kind': 'technical', 'result': 'passed',
                'approval_snapshot_hash': current,
            }],
        })
        with self.assertRaisesMessage(ValueError, '技术验证'):
            snapshot.assert_verification_complete(changed)

    def test_business_verification_required_when_configured(self):
        order = _order(
            control_sheet={
                'implementer': {'id': 'u-2', 'username': 'bob'},
                'business_confirmer': {'id': 'u-3', 'username': 'cara'},
            },
        )
        current = snapshot.approval_snapshot_hash(order)
        technical_only = _order(
            control_sheet=order['control_sheet'],
            result_detail={'verification_records': [{
                'kind': 'technical', 'result': 'passed',
                'approval_snapshot_hash': current,
            }]},
        )
        with self.assertRaisesMessage(ValueError, '业务验证'):
            snapshot.assert_verification_complete(technical_only)
        both = _order(
            control_sheet=order['control_sheet'],
            result_detail={'verification_records': [
                {'kind': 'technical', 'result': 'passed', 'approval_snapshot_hash': current},
                {'kind': 'business', 'result': 'passed', 'approval_snapshot_hash': current},
            ]},
        )
        snapshot.assert_verification_complete(both)

    def test_rollback_ignores_records_before_rollback_start(self):
        order = _order()
        current = snapshot.approval_snapshot_hash(order)
        detail = {
            'rollback_started_at': '2026-12-10T00:00:00Z',
            'verification_records': [
                {
                    'kind': 'technical', 'result': 'passed',
                    'created_at': '2026-12-05T00:00:00Z',
                    'approval_snapshot_hash': current,
                },
                {
                    'kind': 'technical', 'result': 'passed',
                    'created_at': '2026-12-11T00:00:00Z',
                    'approval_snapshot_hash': current,
                },
            ],
        }
        rollback_order = _order(result_detail=detail)
        records = snapshot.current_records(rollback_order, rollback=True)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['created_at'], '2026-12-11T00:00:00Z')
        with self.assertRaisesMessage(ValueError, '回退开始记录'):
            snapshot.current_records(
                _order(result_detail={'verification_records': []}), rollback=True,
            )

    def test_archive_authorization_moves_facts_to_history(self):
        detail = {
            'approval_snapshot_hash': 'a' * 64,
            'approval_snapshot_version': 2,
            'execution_started_at': '2026-12-02T00:00:00Z',
            'approved_at': '2026-12-01T00:00:00Z',
        }
        snapshot.archive_authorization(
            detail, actor={'id': 'u-9', 'username': 'ops'},
            reason='工单附件已变更', at='2026-12-02T01:00:00Z',
        )
        self.assertNotIn('approval_snapshot_hash', detail)
        self.assertNotIn('approved_at', detail)
        history = detail['invalidated_approval_authorizations']
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]['reason'], '工单附件已变更')
        self.assertEqual(
            history[0]['authorization']['approval_snapshot_hash'], 'a' * 64,
        )


class TransitionGovernanceTests(SimpleTestCase):
    """审批写入快照、实施要求 MFA 与独立实施人。"""

    def test_approved_writes_snapshot(self):
        from datetime import datetime, timezone

        order = _order(status='final_review', assigned_final_approver_id='u-9')
        updates = services._transition_updates(
            order, 'approved', {}, {'id': 'u-9', 'username': 'boss', 'role': 'Administrator'},
        )
        self.assertEqual(updates['status'], 'approved')
        self.assertEqual(updates['final_approver_id'], 'u-9')
        self.assertEqual(
            updates['result_detail']['approval_snapshot_hash'],
            snapshot.approval_snapshot_hash(order),
        )
        self.assertEqual(
            updates['result_detail']['approval_snapshot_version'],
            snapshot.APPROVAL_SNAPSHOT_VERSION,
        )
        with mock.patch.object(snapshot, 'assert_window_approvable',
                               side_effect=ValueError('变更窗口已结束')):
            with self.assertRaisesMessage(ValueError, '变更窗口已结束'):
                services._transition_updates(
                    order, 'approved', {}, {'id': 'u-9', 'username': 'boss'},
                )
        self.assertLess(
            datetime(2026, 12, 1, tzinfo=timezone.utc), datetime.now(timezone.utc),
        )

    def test_implementing_requires_mfa(self):
        order = _order()
        current = snapshot.approval_snapshot_hash(order)
        approved = _order(result_detail={
            'approval_snapshot_hash': current,
            'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
        })
        with self.assertRaisesMessage(ValueError, 'MFA 动态验证码'):
            services._transition_updates(
                approved, 'implementing', {}, {'id': 'u-2', 'username': 'bob'},
            )

    def test_implementing_rejects_result_reviewer(self):
        order = _order(control_sheet={
            'implementer': {'id': 'u-2', 'username': 'bob'},
            'co_reviewer': {'id': 'u-5', 'username': 'reviewer'},
        })
        with self.assertRaisesMessage(ValueError, '请先提交实施复核'):
            services._transition_updates(
                order, 'implementing', {'mfa_code': '123456'},
                {'id': 'u-2', 'username': 'bob'},
            )

    def test_completed_requires_verification(self):
        with self.assertRaisesMessage(ValueError, '技术验证'):
            services._transition_updates(
                _order(status='implementing'), 'completed',
                {'result_summary': 'done'}, {'id': 'u-2', 'username': 'bob'},
            )

    def test_transition_requires_designated_implementer(self):
        order = _order(
            result_detail={
                'approval_snapshot_hash': snapshot.approval_snapshot_hash(_order()),
                'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
            },
        )
        connection = _Connection([_Cursor(row={
            'id': 'u-2', 'username': 'bob', 'role': 'Operator',
            'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1',
        })])
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(services, '_connection',
                                  return_value=contextlib.nullcontext(connection)), \
                mock.patch.object(snapshot, 'assert_window_open'), \
                mock.patch('netops.core.mfa.verify',
                           return_value={'verified_until': '2026-12-02T12:05:00Z'}):
            with self.assertRaisesMessage(PermissionError, '指定的实施人'):
                services.transition_order(
                    'o-1', {'status': 'implementing', 'mfa_code': '123456'},
                    {'id': 'u-3', 'username': 'cara', 'role': 'Operator'},
                    request_user=object(),
                )

    def test_transition_rejects_approver_as_implementer(self):
        order = _order(
            final_approver_id='u-2',
            result_detail={
                'approval_snapshot_hash': snapshot.approval_snapshot_hash(_order()),
                'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
            },
        )
        connection = _Connection([_Cursor(row={
            'id': 'u-2', 'username': 'bob', 'role': 'Operator',
            'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1',
        })])
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(services, '_connection',
                                  return_value=contextlib.nullcontext(connection)), \
                mock.patch.object(snapshot, 'assert_window_open'), \
                mock.patch('netops.core.mfa.verify',
                           return_value={'verified_until': '2026-12-02T12:05:00Z'}):
            with self.assertRaisesMessage(PermissionError, '终审人不能实施'):
                services.transition_order(
                    'o-1', {'status': 'implementing', 'mfa_code': '123456'},
                    {'id': 'u-2', 'username': 'bob', 'role': 'Operator'},
                    request_user=object(),
                )

    def test_final_review_requires_designated_approver(self):
        with mock.patch.object(
            services, 'get_order',
            return_value=_order(status='initial_review'),
        ):
            with self.assertRaisesMessage(ValueError, '终审人'):
                services.transition_order(
                    'o-1', {'status': 'final_review'},
                    {'id': 'u-9', 'username': 'boss', 'role': 'Administrator'},
                )


class AssignmentTests(SimpleTestCase):
    """实施人指派 / 接手 / 转派规则。"""

    def _assign(self, order, payload, user, implementer_row, engine=None):
        connection = _Connection([_Cursor(row=implementer_row)])
        engine = engine or mock.Mock()
        engine.update_change_order.return_value = {**order, 'status': 'initial_review'}
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(connection),
                ), \
                mock.patch.object(services, '_engine', return_value=engine):
            result = services.assign_implementer('o-1', payload, user)
        return result, engine, connection

    def test_assign_requires_requester_or_admin(self):
        with mock.patch.object(services, 'get_order', return_value=_order()):
            with self.assertRaisesMessage(PermissionError, '指派实施人'):
                services.assign_implementer(
                    'o-1', {'action': 'assign', 'implementer_id': 'u-2'},
                    {'id': 'u-7', 'username': 'eve', 'role': 'Operator'},
                )

    def test_claim_requires_empty_implementer(self):
        order = _order()
        with mock.patch.object(services, 'get_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '已指定实施人'):
                services.assign_implementer(
                    'o-1', {'action': 'claim'},
                    {'id': 'u-1', 'username': 'alice', 'role': 'Operator'},
                )

    def test_transfer_requires_reason(self):
        order = _order()
        with mock.patch.object(services, 'get_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '转派时必须填写原因'):
                services.assign_implementer(
                    'o-1', {'action': 'transfer', 'implementer_id': 'u-3'},
                    {'id': 'u-2', 'username': 'bob', 'role': 'Operator'},
                )

    def test_assignment_rejects_terminal_order(self):
        for status in ('completed', 'rolled_back', 'cancelled'):
            with self.subTest(status=status), mock.patch.object(
                services, 'get_order', return_value=_order(status=status),
            ):
                with self.assertRaisesMessage(ValueError, '终态工单'):
                    services.assign_implementer(
                        'o-1', {'action': 'assign', 'implementer_id': 'u-3'},
                        {'id': 'u-1', 'username': 'alice', 'role': 'Operator'},
                    )

    def test_transfer_rejects_unknown_action(self):
        with mock.patch.object(services, 'get_order', return_value=_order()):
            with self.assertRaisesMessage(ValueError, 'action 必须为'):
                services.assign_implementer(
                    'o-1', {'action': 'steal', 'implementer_id': 'u-3'},
                    {'id': 'u-2', 'username': 'bob', 'role': 'Operator'},
                )

    def test_assign_after_approval_resets_to_initial_review(self):
        order = _order(
            status='approved',
            result_detail={
                'approval_snapshot_hash': 'a' * 64,
                'approval_snapshot_version': 2,
                'approved_at': '2026-12-01T00:00:00Z',
            },
        )
        result, engine, _conn = self._assign(
            order,
            {'action': 'assign', 'implementer_id': 'u-3', 'reason': '调整实施人'},
            {'id': 'u-1', 'username': 'alice', 'role': 'Operator'},
            {'id': 'u-3', 'username': 'cara', 'role': 'Operator',
             'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1'},
        )
        updates = engine.update_change_order.call_args.args[2]
        self.assertEqual(updates['status'], 'initial_review')
        self.assertEqual(updates['actual_start'], '')
        self.assertEqual(
            updates['control_sheet']['implementer'],
            {'id': 'u-3', 'username': 'cara'},
        )
        detail = updates['result_detail']
        self.assertNotIn('approval_snapshot_hash', detail)
        self.assertEqual(
            detail['invalidated_approval_authorizations'][0]['reason'], '调整实施人',
        )
        self.assertEqual(detail['assignment_events'][-1]['to_implementer_id'], 'u-3')
        self.assertEqual(result['status'], 'initial_review')

    def test_assign_rejects_approver_as_implementer(self):
        order = _order(status='draft', final_approver_id='u-3', control_sheet={})
        with self.assertRaisesMessage(ValueError, '终审人不能被指派'):
            self._assign(
                order,
                {'action': 'assign', 'implementer_id': 'u-3'},
                {'id': 'u-1', 'username': 'alice', 'role': 'Operator'},
                {'id': 'u-3', 'username': 'cara', 'role': 'Operator',
                 'role_profile': 'net_ops', 'status': 'active', 'tenant_id': 't-1'},
            )

    def test_assign_blocks_transfer_after_execution_started(self):
        order = _order(
            status='implementing',
            result_detail={'execution_started_at': '2026-12-02T00:00:00Z'},
        )
        with mock.patch.object(services, 'get_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '不能在执行中转派'):
                services.assign_implementer(
                    'o-1',
                    {'action': 'transfer', 'implementer_id': 'u-3', 'reason': '换人'},
                    {'id': 'u-2', 'username': 'bob', 'role': 'Operator'},
                )

    def test_assignment_options_only_returns_active_accounts(self):
        connection = _Connection([_Cursor(rows=[
            {'id': 'u-1', 'username': 'alice', 'role': 'Operator',
             'role_profile': '', 'status': 'active', 'group_name': '网络组',
             'display_name': '爱丽丝'},
        ])])
        with mock.patch.object(
            services, '_connection',
            return_value=contextlib.nullcontext(connection),
        ):
            items = services.assignment_options({'id': 'u-1'})
        self.assertEqual(items[0]['username'], 'alice')
        self.assertIn("LOWER(TRIM(COALESCE(status, ''))) = 'active'",
                      connection.calls[0][0])


class VerificationTests(SimpleTestCase):
    """验证记录的身份与快照门禁。"""

    def _approved_order(self, **overrides):
        order = _order(status='implementing', **overrides)
        detail = dict(order.get('result_detail') or {})
        detail.update({
            'approval_snapshot_hash': snapshot.approval_snapshot_hash(order),
            'approval_snapshot_version': snapshot.APPROVAL_SNAPSHOT_VERSION,
        })
        order['result_detail'] = detail
        return order

    def test_verification_requires_implemented_status(self):
        with mock.patch.object(
            services, 'get_order', return_value=_order(status='approved'),
        ):
            with self.assertRaisesMessage(ValueError, '不能记录验证'):
                services.record_verification(
                    'o-1', {'kind': 'technical', 'result': 'passed', 'summary': 'ok'},
                    {'id': 'u-3', 'username': 'cara'},
                )

    def test_verification_rejects_stale_snapshot(self):
        order = self._approved_order(title='审批后改过的标题')
        order['result_detail']['approval_snapshot_hash'] = 'a' * 64
        with mock.patch.object(services, 'get_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '快照已变化'):
                services.record_verification(
                    'o-1', {'kind': 'technical', 'result': 'passed', 'summary': 'ok'},
                    {'id': 'u-3', 'username': 'cara'},
                )

    def test_technical_verifier_must_differ_from_implementer(self):
        order = self._approved_order()
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(object()),
                ):
            with self.assertRaisesMessage(PermissionError, '独立于实施人'):
                services.record_verification(
                    'o-1', {'kind': 'technical', 'result': 'passed', 'summary': 'ok'},
                    {'id': 'u-2', 'username': 'bob'},
                )

    def test_business_verification_requires_configured_confirmer(self):
        order = self._approved_order(control_sheet={
            'implementer': {'id': 'u-2', 'username': 'bob'},
            'business_confirmer': {'id': 'u-3', 'username': 'cara'},
        })
        order['result_detail']['approval_snapshot_hash'] = (
            snapshot.approval_snapshot_hash(order)
        )
        connection = _Connection([_Cursor(row={
            'id': 'u-3', 'username': 'cara', 'role': 'Operator',
            'role_profile': '', 'status': 'active', 'tenant_id': 't-1',
        })])
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(connection),
                ):
            with self.assertRaisesMessage(PermissionError, '业务确认人'):
                services.record_verification(
                    'o-1', {'kind': 'business', 'result': 'passed', 'summary': 'ok'},
                    {'id': 'u-4', 'username': 'dave'},
                )

    def test_technical_verification_is_appended(self):
        order = self._approved_order()
        engine = mock.Mock()
        engine.update_change_order.return_value = order
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(object()),
                ), \
                mock.patch.object(services, '_engine', return_value=engine):
            services.record_verification(
                'o-1', {'kind': 'technical', 'result': 'passed', 'summary': '业务恢复'},
                {'id': 'u-3', 'username': 'cara'},
            )
        detail = engine.update_change_order.call_args.args[2]['result_detail']
        record = detail['verification_records'][-1]
        self.assertEqual(record['kind'], 'technical')
        self.assertEqual(record['result'], 'passed')
        self.assertEqual(record['actor_id'], 'u-3')
        self.assertEqual(
            record['approval_snapshot_hash'], snapshot.approval_snapshot_hash(order),
        )


class EmergencyReviewTests(SimpleTestCase):
    """紧急变更事后复核的身份与状态门禁。"""

    def _order(self, **overrides):
        values = {
            'order_type': 'emergency',
            'status': 'completed',
            'actual_end': '2026-12-02T00:00:00Z',
            'emergency_review_status': 'pending',
            'emergency_review_owner_id': 'u-5',
        }
        values.update(overrides)
        return _order(**values)

    def test_review_rejects_non_emergency_order(self):
        with mock.patch.object(
            services, 'get_order', return_value=self._order(order_type='config_change'),
        ):
            with self.assertRaisesMessage(ValueError, '不是紧急变更'):
                services.record_emergency_review(
                    'o-1', {'outcome': 'accepted', 'note': 'ok'},
                    {'id': 'u-5', 'username': 'frank'},
                )

    def test_review_requires_completed_execution(self):
        with mock.patch.object(
            services, 'get_order', return_value=self._order(status='implementing'),
        ):
            with self.assertRaisesMessage(ValueError, '实施结果完成或已回退后'):
                services.record_emergency_review(
                    'o-1', {'outcome': 'accepted', 'note': 'ok'},
                    {'id': 'u-5', 'username': 'frank'},
                )

    def test_review_only_by_designated_owner(self):
        with mock.patch.object(services, 'get_order', return_value=self._order()):
            with self.assertRaisesMessage(PermissionError, '指定的事后复核人'):
                services.record_emergency_review(
                    'o-1', {'outcome': 'accepted', 'note': 'ok'},
                    {'id': 'u-6', 'username': 'grace'},
                )

    def test_review_requester_cannot_review_own_order(self):
        order = self._order(requester_id='u-5')
        with mock.patch.object(services, 'get_order', return_value=order):
            with self.assertRaisesMessage(PermissionError, '申请人不能复核'):
                services.record_emergency_review(
                    'o-1', {'outcome': 'accepted', 'note': 'ok'},
                    {'id': 'u-5', 'username': 'frank'},
                )

    def test_review_writes_conclusion(self):
        order = self._order()
        engine = mock.Mock()
        engine.update_change_order.return_value = order
        with mock.patch.object(services, 'get_order', return_value=order), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(object()),
                ), \
                mock.patch.object(services, '_engine', return_value=engine):
            services.record_emergency_review(
                'o-1', {'outcome': 'follow_up_required', 'note': '补充监控'},
                {'id': 'u-5', 'username': 'frank'},
            )
        updates = engine.update_change_order.call_args.args[2]
        self.assertEqual(updates['emergency_review_status'], 'follow_up_required')
        self.assertEqual(updates['emergency_review_note'], '补充监控')
        self.assertEqual(
            updates['result_detail']['emergency_post_review']['outcome'],
            'follow_up_required',
        )


class TimelineAndTicketTests(SimpleTestCase):
    """时间线与工单号校验。"""

    def test_timeline_returns_ordered_audit_events(self):
        connection = _Connection([_Cursor(rows=[
            {'id': 'e-1', 'event_type': 'change_order.transition',
             'summary': '提交初审', 'actor_username': 'alice',
             'created_at': '2026-12-01T00:00:00Z'},
        ])])
        with mock.patch.object(services, 'get_order', return_value=_order()), \
                mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(connection),
                ):
            items = services.get_timeline('o-1', {'id': 'u-1'})
        self.assertEqual(items[0]['event_type'], 'change_order.transition')
        self.assertIn('ORDER BY created_at ASC', connection.calls[0][0])
        self.assertEqual(connection.calls[0][1][-1], services.TIMELINE_LIMIT)

    def test_validate_ticket_reports_missing_order(self):
        connection = _Connection([_Cursor(row=None)])
        with mock.patch.object(
            services, '_connection',
            return_value=contextlib.nullcontext(connection),
        ):
            result = services.validate_ticket('BG404', {'id': 'u-1'})
        self.assertFalse(result['found'])
        self.assertEqual(result['reason'], 'not_found')

    def test_validate_ticket_checks_status_and_window(self):
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        cases = [
            (
                {'status': 'draft', 'scheduled_start': '', 'scheduled_end': ''},
                'invalid_status', False,
            ),
            (
                {'status': 'approved',
                 'scheduled_start': (now + timedelta(hours=2)).isoformat(),
                 'scheduled_end': (now + timedelta(hours=4)).isoformat()},
                'not_started', False,
            ),
            (
                {'status': 'approved',
                 'scheduled_start': (now - timedelta(hours=4)).isoformat(),
                 'scheduled_end': (now - timedelta(hours=2)).isoformat()},
                'expired', False,
            ),
            (
                {'status': 'implementing',
                 'scheduled_start': (now - timedelta(hours=1)).isoformat(),
                 'scheduled_end': (now + timedelta(hours=1)).isoformat()},
                'ok', True,
            ),
        ]
        for row, reason, valid in cases:
            with self.subTest(reason=reason):
                connection = _Connection([_Cursor(row={
                    'id': 'o-1', 'order_number': 'BG1', 'title': '变更', **row,
                })])
                with mock.patch.object(
                    services, '_connection',
                    return_value=contextlib.nullcontext(connection),
                ):
                    result = services.validate_ticket('BG1', {'id': 'u-1'})
                self.assertEqual(result['reason'], reason)
                self.assertEqual(result['valid'], valid)

    def test_validate_ticket_reports_bad_schedule(self):
        connection = _Connection([_Cursor(row={
            'id': 'o-1', 'order_number': 'BG1', 'title': '变更',
            'status': 'approved', 'scheduled_start': 'not-a-time', 'scheduled_end': '',
        })])
        with mock.patch.object(
            services, '_connection',
            return_value=contextlib.nullcontext(connection),
        ):
            result = services.validate_ticket('BG1', {'id': 'u-1'})
        self.assertEqual(result['reason'], 'invalid_schedule')


class ControlSheetUploadTests(SimpleTestCase):
    """变更控制表附件：格式、权限与审批失效。"""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        overrides = override_settings(NETOPS_CHANGE_ATTACHMENT_ROOT=temporary.name)
        overrides.enable()
        self.addCleanup(overrides.disable)

    class Upload:
        def __init__(self, name, size=16):
            self.name = name
            self.size = size

        def chunks(self):
            yield b'x' * self.size

    def _upload(self, order, upload, user):
        connection = _Connection([_Cursor()])
        engine = mock.Mock()
        engine.update_change_order.return_value = order
        with mock.patch.object(
            collaboration, '_ensure_order', return_value=order,
        ), mock.patch.object(
            collaboration, '_connection',
            return_value=contextlib.nullcontext(connection),
        ), mock.patch(
            'netops.engine.services.change_order_service.update_change_order',
            engine.update_change_order,
        ):
            payload = collaboration.upload_control_sheet('o-1', upload, user)
        return payload, engine, connection

    def test_rejects_unsupported_extension(self):
        order = _order(status='draft', requester_id='u-1')
        with mock.patch.object(collaboration, '_ensure_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '仅允许上传 PDF'):
                collaboration.upload_control_sheet(
                    'o-1', self.Upload('payload.exe'),
                    {'id': 'u-1', 'username': 'alice'},
                )

    def test_rejects_oversized_file(self):
        order = _order(status='draft', requester_id='u-1')
        with mock.patch.object(collaboration, '_ensure_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '20 MB'):
                collaboration.upload_control_sheet(
                    'o-1',
                    self.Upload('方案.pdf', collaboration.MAX_CONTROL_SHEET_BYTES + 1),
                    {'id': 'u-1', 'username': 'alice'},
                )

    def test_rejects_non_requester(self):
        order = _order(status='draft', requester_id='u-1')
        with mock.patch.object(collaboration, '_ensure_order', return_value=order):
            with self.assertRaisesMessage(PermissionError, '申请人或管理员'):
                collaboration.upload_control_sheet(
                    'o-1', self.Upload('方案.pdf'),
                    {'id': 'u-7', 'username': 'eve', 'role': 'Operator'},
                )

    def test_rejects_terminal_order(self):
        order = _order(status='completed', requester_id='u-1')
        with mock.patch.object(collaboration, '_ensure_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '终态工单'):
                collaboration.upload_control_sheet(
                    'o-1', self.Upload('方案.pdf'),
                    {'id': 'u-1', 'username': 'alice'},
                )

    def test_rejects_status_outside_whitelist(self):
        order = _order(status='implementation_review', requester_id='u-1')
        with mock.patch.object(collaboration, '_ensure_order', return_value=order):
            with self.assertRaisesMessage(ValueError, '不允许上传变更控制表附件'):
                collaboration.upload_control_sheet(
                    'o-1', self.Upload('方案.pdf'),
                    {'id': 'u-1', 'username': 'alice'},
                )

    def test_upload_on_approved_order_invalidates_approval(self):
        order = _order(
            status='approved',
            requester_id='u-1',
            result_detail={
                'approval_snapshot_hash': 'a' * 64,
                'approval_snapshot_version': 2,
            },
        )
        payload, engine, connection = self._upload(
            order, self.Upload('变更控制表.xlsx'),
            {'id': 'u-1', 'username': 'alice'},
        )
        self.assertEqual(payload['content_type'],
                         collaboration.CONTROL_SHEET_EXTENSIONS['xlsx'])
        insert_sql = connection.calls[0][0]
        self.assertIn('INSERT INTO change_order_control_sheet_attachments', insert_sql)
        updates = engine.update_change_order.call_args.args[2]
        self.assertEqual(updates['status'], 'initial_review')
        detail = updates['result_detail']
        self.assertNotIn('approval_snapshot_hash', detail)
        self.assertEqual(
            detail['lifecycle_events'][-1]['status'], 'approval_invalidated',
        )
        self.assertEqual(connection.commits, 1)

    def test_upload_on_draft_only_records_attachment_event(self):
        order = _order(status='draft', requester_id='u-1')
        _payload, engine, _conn = self._upload(
            order, self.Upload('控制表.pdf'),
            {'id': 'u-1', 'username': 'alice'},
        )
        updates = engine.update_change_order.call_args.args[2]
        self.assertNotIn('status', updates)
        self.assertEqual(
            updates['result_detail']['lifecycle_events'][-1]['status'],
            'attachment_changed',
        )
