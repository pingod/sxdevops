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
from netops.changeorders import collaboration, services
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