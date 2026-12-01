"""Wave 6 工单、服务申请与 SLA 的单元测试（不访问 nexora 数据库）。"""
import json
import os
from datetime import date
from unittest.mock import patch

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.tickets import services, sla_export
from netops.tickets.urls import router
from netops.tickets.views import (
    AssignmentGroupViewSet,
    IncidentTicketViewSet,
    ServiceCatalogViewSet,
    ServiceRequestViewSet,
    SlaConfigViewSet,
    TicketOverviewViewSet,
)


class TicketRouteTests(SimpleTestCase):
    def test_wave6_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'tickets',
                'ticket-incidents',
                'ticket-assignment-groups',
                'service-catalog',
                'service-requests',
                'ticket-sla',
            },
        )

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_tickets')
        self.assertEqual(config.name, 'netops.tickets')

    def test_ticket_routes_are_reversible(self):
        self.assertEqual(reverse('netops-ticket-list'), '/api/netops/tickets/')
        self.assertEqual(reverse('netops-ticket-summary'), '/api/netops/tickets/summary/')
        self.assertEqual(
            reverse('netops-ticket-incident-list'), '/api/netops/ticket-incidents/'
        )
        self.assertEqual(
            reverse('netops-ticket-incident-actions', kwargs={'ticket_id': 't1'}),
            '/api/netops/ticket-incidents/t1/actions/',
        )
        self.assertEqual(
            reverse(
                'netops-ticket-incident-from-incident',
                kwargs={'incident_id': 'inc-1'},
            ),
            '/api/netops/ticket-incidents/from-incident/inc-1/',
        )

    def test_group_and_service_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ticket-group-list'),
            '/api/netops/ticket-assignment-groups/',
        )
        self.assertEqual(
            reverse('netops-ticket-group-members', kwargs={'pk': 'g1'}),
            '/api/netops/ticket-assignment-groups/g1/members/',
        )
        self.assertEqual(
            reverse(
                'netops-ticket-group-member-detail',
                kwargs={'pk': 'g1', 'user_id': 'u1'},
            ),
            '/api/netops/ticket-assignment-groups/g1/members/u1/',
        )
        self.assertEqual(
            reverse('netops-service-catalog-versions', kwargs={'item_id': 'c1'}),
            '/api/netops/service-catalog/c1/versions/',
        )
        self.assertEqual(
            reverse('netops-service-request-actions', kwargs={'request_id': 'r1'}),
            '/api/netops/service-requests/r1/actions/',
        )
        self.assertEqual(
            reverse(
                'netops-service-request-change-orders',
                kwargs={'request_id': 'r1'},
            ),
            '/api/netops/service-requests/r1/change-orders/',
        )
        self.assertEqual(
            reverse('netops-ticket-sla-work-calendars'),
            '/api/netops/ticket-sla/work-calendars/',
        )
        self.assertEqual(
            reverse('netops-ticket-sla-policies'),
            '/api/netops/ticket-sla/policies/',
        )
        self.assertEqual(
            reverse('netops-ticket-group-users'),
            '/api/netops/ticket-assignment-groups/users/',
        )
        self.assertEqual(
            reverse('netops-service-catalog-deactivate', kwargs={'pk': 'c1'}),
            '/api/netops/service-catalog/c1/deactivate/',
        )
        self.assertEqual(
            reverse('netops-service-catalog-activate', kwargs={'pk': 'c1'}),
            '/api/netops/service-catalog/c1/activate/',
        )
        self.assertEqual(
            reverse('netops-ticket-sla-breaches'),
            '/api/netops/ticket-sla/breaches/',
        )
        self.assertEqual(
            reverse('netops-ticket-sla-breaches-export'),
            '/api/netops/ticket-sla/breaches/export/',
        )
        self.assertEqual(
            reverse('netops-ticket-sla-notification-settings'),
            '/api/netops/ticket-sla/notification-settings/',
        )


class TicketFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'tickets'])
    def test_wave6_permissions_follow_module_switch(self):
        for code in (
            'netops.ticket.view',
            'netops.ticket.manage',
            'netops.service.view',
            'netops.service.request',
            'netops.service.manage',
            'netops.sla.view',
            'netops.sla.manage',
        ):
            self.assertTrue(features.permission_enabled(code), code)

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave6_permissions_hidden_without_module(self):
        for code in (
            'netops.ticket.view',
            'netops.service.view',
            'netops.sla.view',
        ):
            self.assertFalse(features.permission_enabled(code), code)
        self.assertTrue(features.permission_enabled('netops.view'))

    def test_views_are_gated_by_tickets_module(self):
        for view_class in (
            TicketOverviewViewSet,
            IncidentTicketViewSet,
            AssignmentGroupViewSet,
            ServiceCatalogViewSet,
            ServiceRequestViewSet,
            SlaConfigViewSet,
        ):
            self.assertEqual(view_class.netops_module, 'tickets', view_class.__name__)


class TicketPermissionTests(SimpleTestCase):
    def _codes(self, view_class, action, method, data=None, path='/'):
        factory = APIRequestFactory()
        if data is None:
            django_request = factory.generic(method, path)
        elif method == 'POST':
            django_request = factory.post(path, data, format='json')
        else:
            django_request = factory.generic(method, path, data=data, format='json')
        view = view_class()
        view.action = action
        view.request = Request(django_request, parsers=[JSONParser()])
        permissions = view.get_permissions()
        return permissions[-1].required_permissions

    def test_ticket_reads_require_view(self):
        self.assertEqual(
            self._codes(TicketOverviewViewSet, 'list', 'GET'),
            ('netops.ticket.view',),
        )
        self.assertEqual(
            self._codes(IncidentTicketViewSet, 'retrieve', 'GET'),
            ('netops.ticket.view',),
        )
        self.assertEqual(
            self._codes(AssignmentGroupViewSet, 'retrieve', 'GET'),
            ('netops.ticket.manage',),
        )

    def test_ticket_actions_require_manage(self):
        self.assertEqual(
            self._codes(IncidentTicketViewSet, 'actions', 'POST'),
            ('netops.ticket.manage',),
        )
        self.assertEqual(
            self._codes(IncidentTicketViewSet, 'from_incident', 'POST'),
            ('netops.ticket.manage',),
        )
        self.assertEqual(
            self._codes(AssignmentGroupViewSet, 'members', 'POST'),
            ('netops.ticket.manage',),
        )
        self.assertEqual(
            self._codes(AssignmentGroupViewSet, 'users', 'GET'),
            ('netops.ticket.manage',),
        )
        self.assertEqual(
            self._codes(AssignmentGroupViewSet, 'destroy', 'DELETE'),
            ('netops.ticket.manage',),
        )

    def test_catalog_read_is_view_and_publish_is_manage(self):
        self.assertEqual(
            self._codes(ServiceCatalogViewSet, 'list', 'GET'),
            ('netops.service.view',),
        )
        self.assertEqual(
            self._codes(ServiceCatalogViewSet, 'versions', 'POST'),
            ('netops.service.manage',),
        )
        self.assertEqual(
            self._codes(ServiceCatalogViewSet, 'deactivate', 'POST'),
            ('netops.service.manage',),
        )
        self.assertEqual(
            self._codes(ServiceCatalogViewSet, 'destroy', 'DELETE'),
            ('netops.service.manage',),
        )

    def test_service_request_create_requires_request(self):
        self.assertEqual(
            self._codes(ServiceRequestViewSet, 'create', 'POST'),
            ('netops.service.request',),
        )
        self.assertEqual(
            self._codes(ServiceRequestViewSet, 'list', 'GET'),
            ('netops.service.view',),
        )

    def test_service_request_requester_actions_use_request_permission(self):
        for action_name in ('confirm_complete', 'return', 'cancel', 'link_change_order'):
            self.assertEqual(
                self._codes(
                    ServiceRequestViewSet,
                    'actions',
                    'POST',
                    data={'action': action_name},
                ),
                ('netops.service.request',),
                action_name,
            )
        self.assertEqual(
            self._codes(
                ServiceRequestViewSet,
                'actions',
                'POST',
                data={'action': 'approve'},
            ),
            ('netops.service.manage',),
        )

    def test_sla_read_is_view_and_write_is_manage(self):
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'work_calendars', 'GET'),
            ('netops.sla.view',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'work_calendars', 'POST'),
            ('netops.sla.manage',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'policies', 'POST'),
            ('netops.sla.manage',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'breaches', 'GET'),
            ('netops.sla.view',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'breaches_export', 'GET'),
            ('netops.sla.view',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'notification_settings', 'GET'),
            ('netops.sla.view',),
        )
        self.assertEqual(
            self._codes(SlaConfigViewSet, 'notification_settings', 'POST'),
            ('netops.sla.manage',),
        )


class TicketPayloadTests(SimpleTestCase):
    def test_unknown_incident_action_is_rejected_before_query(self):
        with self.assertRaisesMessage(ValueError, '不支持的故障工单操作'):
            services.perform_incident_action('t1', {}, {'action': 'explode'})

    def test_unknown_service_request_action_is_rejected_before_query(self):
        with self.assertRaisesMessage(ValueError, '不支持的服务申请操作'):
            services.perform_service_request_action('r1', {}, {'action': 'explode'})

    def test_unified_ticket_source_type_is_validated(self):
        with self.assertRaisesMessage(ValueError, '工单类型无效'):
            services.list_unified_tickets({}, source_type='weird')

    def test_summary_dates_are_validated(self):
        with self.assertRaisesMessage(ValueError, '日期须使用 YYYY-MM-DD 格式'):
            services.get_ticket_summary({}, from_date='2026/01/01')
        with self.assertRaisesMessage(ValueError, '开始日期不能晚于结束日期'):
            services.get_ticket_summary({}, from_date='2026-02-01', to_date='2026-01-01')

    def test_date_value_defaults(self):
        self.assertEqual(
            services._date_value('', date(2026, 1, 2)), date(2026, 1, 2)
        )
        self.assertEqual(
            services._date_value('2026-03-04', date(2026, 1, 2)), date(2026, 3, 4)
        )

    def test_catalog_version_requires_approval_group(self):
        with self.assertRaisesMessage(ValueError, '启用审批时必须指定审批责任组'):
            services.publish_catalog_version(
                'c1', {}, {'requires_approval': True, 'approval_group_id': ''}
            )

    def test_catalog_request_schema_must_be_object(self):
        with self.assertRaisesMessage(ValueError, '申请字段须使用'):
            services.publish_catalog_version('c1', {}, {'request_schema': ['a']})

    def test_service_request_requires_catalog_and_title(self):
        with self.assertRaisesMessage(ValueError, '请选择服务目录项'):
            services.create_service_request({}, {'title': 'x'})
        with self.assertRaisesMessage(ValueError, '申请标题不能为空'):
            services.create_service_request({}, {'catalog_item_id': 'c1'})

    def test_calendar_schedule_must_be_object(self):
        with self.assertRaisesMessage(ValueError, '工作时间须按 monday 至 sunday 设置'):
            services.create_or_version_work_calendar(
                {}, {'name': '标准', 'schedule': ['09:00-18:00']}
            )

    def test_sla_policy_validates_source_priority_and_targets(self):
        base = {
            'name': 'P1 响应',
            'source_type': 'incident',
            'priority': 'P1',
            'calendar_version_id': 'cv1',
            'response_target_minutes': 15,
        }
        with self.assertRaisesMessage(ValueError, 'SLA 来源类型无效'):
            services.create_or_version_sla_policy({}, {**base, 'source_type': 'x'})
        with self.assertRaisesMessage(ValueError, 'SLA 优先级无效'):
            services.create_or_version_sla_policy({}, {**base, 'priority': 'P9'})
        with self.assertRaisesMessage(ValueError, '请选择工作日历版本'):
            services.create_or_version_sla_policy({}, {**base, 'calendar_version_id': ''})
        with self.assertRaisesMessage(ValueError, '至少设置一项正数服务时限'):
            services.create_or_version_sla_policy(
                {}, {**base, 'response_target_minutes': None}
            )

    def test_member_addition_requires_user_id(self):
        with self.assertRaisesMessage(ValueError, '请选择成员'):
            services.add_assignment_group_member('g1', {}, '')
        with self.assertRaisesMessage(ValueError, '请选择成员'):
            services.resolve_netops_user_id('')

    def test_sla_breach_filters_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'SLA 来源类型无效'):
            services.list_sla_breaches({}, source_type='weird')
        with self.assertRaisesMessage(ValueError, 'SLA 时钟类型无效'):
            services.list_sla_breaches({}, kind='weird')
        with self.assertRaisesMessage(ValueError, 'SLA 状态无效'):
            services.list_sla_breaches({}, status='weird')

    def test_notification_setting_defaults_to_enabled(self):
        self.assertTrue(services._as_bool(None, True))
        self.assertTrue(services._as_bool('enabled', False))
        self.assertFalse(services._as_bool('off', True))

    def test_link_change_order_requires_number(self):
        with self.assertRaisesMessage(ValueError, '请填写变更单编号'):
            services.link_change_order('r1', {}, '')

    def test_paged_payload_adds_total_pages(self):
        payload = services._paged({'items': [], 'total': 21, 'page': 2, 'page_size': 10})
        self.assertEqual(payload['total_pages'], 3)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(
            services._paged({'items': [], 'total': 0})['total_pages'], 1
        )

class TicketBatchExportTests(SimpleTestCase):
    def test_batch_ids_and_action_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'ids 必须是非空数组'):
            services.batch_incident_actions([], {}, {'action': 'claim'})
        with self.assertRaisesMessage(ValueError, '单次最多处理 100 张工单'):
            services.batch_incident_actions(
                [f't{index}' for index in range(101)], {}, {'action': 'claim'},
            )
        with self.assertRaisesMessage(ValueError, '不支持合并工单'):
            services.batch_incident_actions(['t1'], {}, {'action': 'merge'})
        with self.assertRaisesMessage(ValueError, '不支持的故障工单操作'):
            services.batch_incident_actions(['t1'], {}, {'action': 'explode'})

    def test_batch_records_per_ticket_results(self):
        calls = []

        def fake_action(ticket_id, user, data):
            calls.append((ticket_id, data.get('action')))
            if ticket_id == 't2':
                raise ValueError('工单已关闭')
            return {'ticket_number': f'INC-{ticket_id}', 'status': 'in_progress'}

        with patch.object(services, 'perform_incident_action', side_effect=fake_action):
            payload = services.batch_incident_actions(
                ['t1', 't2', 't1'], {}, {'action': 'start'},
            )
        self.assertEqual(payload['succeeded'], 1)
        self.assertEqual(payload['failed'], 1)
        self.assertEqual([item['id'] for item in payload['items']], ['t1', 't2'])
        self.assertTrue(payload['items'][0]['ok'])
        self.assertEqual(payload['items'][0]['ticket_number'], 'INC-t1')
        self.assertIn('工单已关闭', payload['items'][1]['message'])
        self.assertEqual(calls, [('t1', 'start'), ('t2', 'start')])

    def test_export_plan_pages_until_limit(self):
        calls = []

        def fake_list(user, **kwargs):
            calls.append(kwargs)
            page = kwargs['page']
            size = kwargs['page_size']
            start = (page - 1) * size
            total = 450
            return {
                'items': [
                    {'ticket_number': f'INC-{index}'}
                    for index in range(start, min(start + size, total))
                ],
                'total': total,
            }

        with patch.object(services, 'list_incident_tickets', side_effect=fake_list):
            rows, total, truncated = services.ticket_export_plan(
                {'status': 'open', 'search': '链路'}, {}, limit=450,
            )
            items = list(rows)
        self.assertEqual(len(items), 450)
        self.assertEqual(total, 450)
        self.assertFalse(truncated)
        self.assertEqual([call['page'] for call in calls], [1, 2, 3])
        self.assertTrue(all(call['status'] == 'open' for call in calls))

    def test_export_marking_and_csv_escaping(self):
        def fake_list(user, **kwargs):
            return {
                'items': [{
                    'ticket_number': 'INC-1',
                    'title': '=SUM(1,1)',
                    'status': 'open',
                    'priority_label': 'P1',
                }],
                'total': 2,
            }

        with patch.object(services, 'list_incident_tickets', side_effect=fake_list):
            rows, total, truncated = services.ticket_export_plan({}, {}, limit=1)
            items = list(rows)
        self.assertEqual(total, 2)
        self.assertTrue(truncated)
        self.assertEqual(len(items), 1)
        header = services.ticket_export_csv_header()
        self.assertIn('工单号', header)
        self.assertIn('责任组', header)
        row = services.ticket_export_csv_row(items[0])
        self.assertIn("'=SUM(1,1)", row)

    def test_batch_and_export_permissions(self):
        self.assertEqual(
            IncidentTicketViewSet().rbac_permissions['batch_actions'],
            'netops.ticket.manage',
        )
        self.assertEqual(
            IncidentTicketViewSet().rbac_permissions['export'],
            'netops.ticket.view',
        )




class SlaNotificationGateTests(SimpleTestCase):
    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, sql, params=()):
            class _Row:
                def fetchone(self):
                    return {
                        'enabled': True,
                        'updated_by': 'tester',
                        'updated_at': '2026-12-01T08:00:00+00:00',
                    }

            return _Row()

    def test_global_automatic_notifications_block_delivery(self):
        with patch.object(services, 'engine_connection', return_value=self._Conn()), \
                patch.object(services, '_automatic_notifications_enabled', return_value=False):
            payload = services.get_sla_notification_settings()
        self.assertTrue(payload['enabled'])
        self.assertFalse(payload['automatic_enabled'])
        self.assertFalse(payload['delivery_enabled'])
        self.assertIn('NEXORA_AUTOMATIC_NOTIFICATIONS_ENABLED', payload['blocked_reason'])

    def test_delivery_enabled_when_both_switches_on(self):
        with patch.object(services, 'engine_connection', return_value=self._Conn()), \
                patch.object(services, '_automatic_notifications_enabled', return_value=True):
            payload = services.get_sla_notification_settings()
        self.assertTrue(payload['delivery_enabled'])
        self.assertEqual(payload['blocked_reason'], '')


class ServiceRequestBatchExportTests(SimpleTestCase):
    def test_batch_validates_action_and_rejects_link_change_order(self):
        with self.assertRaisesMessage(ValueError, 'ids 必须是非空数组'):
            services.batch_service_request_actions([], {}, {'action': 'claim'})
        with self.assertRaisesMessage(ValueError, '不支持的服务申请操作'):
            services.batch_service_request_actions(
                ['r1'], {}, {'action': 'link_change_order'},
            )

    def test_batch_records_per_request_results(self):
        calls = []

        def fake_action(request_id, user, data):
            calls.append((request_id, data.get('action')))
            if request_id == 'r2':
                raise ValueError('申请状态不允许')
            return {'request_number': f'SR-{request_id}', 'status': 'in_progress'}

        with patch.object(services, 'perform_service_request_action', side_effect=fake_action):
            payload = services.batch_service_request_actions(
                ['r1', 'r2', 'r1'], {}, {'action': 'start'},
            )
        self.assertEqual(payload['succeeded'], 1)
        self.assertEqual(payload['failed'], 1)
        self.assertEqual([item['id'] for item in payload['items']], ['r1', 'r2'])
        self.assertEqual(payload['items'][0]['request_number'], 'SR-r1')
        self.assertIn('申请状态不允许', payload['items'][1]['message'])
        self.assertEqual(calls, [('r1', 'start'), ('r2', 'start')])

    def test_export_plan_pages_and_marks_truncation(self):
        calls = []

        def fake_list(user, **kwargs):
            calls.append(kwargs)
            page = kwargs['page']
            size = kwargs['page_size']
            start = (page - 1) * size
            total = 250
            return {
                'items': [
                    {'request_number': f'SR-{index}'}
                    for index in range(start, min(start + size, total))
                ],
                'total': total,
            }

        with patch.object(services, 'list_service_requests', side_effect=fake_list):
            rows, total, truncated = services.service_request_export_plan(
                {'status': 'accepted', 'my_todo': '1'}, {}, limit=200,
            )
            items = list(rows)
        self.assertEqual(len(items), 200)
        self.assertEqual(total, 250)
        self.assertTrue(truncated)
        self.assertEqual([call['page'] for call in calls], [1])
        self.assertTrue(all(call['status'] == 'accepted' for call in calls))
        self.assertTrue(all(call['my_todo'] is True for call in calls))

    def test_csv_header_and_formula_escaping(self):
        header = services.service_request_export_csv_header()
        self.assertIn('申请编号', header)
        self.assertIn('责任组', header)
        row = services.service_request_export_csv_row({
            'request_number': 'SR-1',
            'title': '=1+1',
            'status': 'accepted',
        })
        self.assertIn("'=1+1", row)

    def test_batch_and_export_permissions(self):
        self.assertEqual(
            ServiceRequestViewSet().rbac_permissions['batch_actions'],
            'netops.service.manage',
        )
        self.assertEqual(
            ServiceRequestViewSet().rbac_permissions['export'],
            'netops.service.view',
        )


class SlaExportTests(SimpleTestCase):
    def _report(self):
        return {
            'items': [{
                'source_type': 'incident',
                'kind': 'response',
                'status': 'breached',
                'source_number': 'INC-1',
                'source_title': '链路中断',
                'assignment_group_name': '网络组',
                'started_at': '2026-12-01T08:00:00+00:00',
                'deadline_at': '2026-12-01T09:00:00+00:00',
                'completed_at': '',
                'warning_sent_at': '',
                'policy_id': 'P1-RESPONSE',
                'priority': 'P1',
            }],
            'groups': [{
                'assignment_group_name': '网络组',
                'total': 1,
                'breached': 1,
                'running': 0,
                'met': 0,
                'paused': 0,
                'stopped': 0,
            }],
            'total': 1,
            'exported_at': '2026-12-01T10:00:00+00:00',
            'truncated': False,
        }

    def test_format_validation(self):
        self.assertEqual(sla_export.normalize_format('CSV'), 'csv')
        with self.assertRaisesMessage(ValueError, '导出格式仅支持'):
            sla_export.normalize_format('pdf')
        with self.assertRaisesMessage(ValueError, '导出格式仅支持'):
            services.export_sla_breaches({}, {'format': 'pdf'})

    def test_csv_contains_group_stats_and_detail(self):
        content = sla_export.render(self._report(), 'csv')
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        text = content.decode('utf-8-sig')
        self.assertIn('责任组统计', text)
        self.assertIn('违约明细', text)
        self.assertIn('网络组', text)
        self.assertIn('已违约', text)
        self.assertIn('INC-1', text)
        self.assertEqual(sla_export.filename('csv').split('.')[-1], 'csv')

    def test_html_escapes_content(self):
        report = self._report()
        report['items'][0]['source_title'] = '<script>alert(1)</script>'
        content = sla_export.render(report, 'html').decode('utf-8')
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', content)
        self.assertNotIn('<script>alert(1)</script>', content)
        self.assertIn('责任组统计', content)

    def test_json_preserves_report(self):
        content = sla_export.render(self._report(), 'json').decode('utf-8')
        payload = json.loads(content)
        self.assertEqual(payload['items'][0]['source_number'], 'INC-1')
        self.assertEqual(payload['groups'][0]['breached'], 1)

    def test_csv_escapes_formula_prefix(self):
        report = self._report()
        report['items'][0]['source_title'] = '=SUM(1,1)'
        text = sla_export.render(report, 'csv').decode('utf-8-sig')
        self.assertIn("'=SUM(1,1)", text)

    def test_export_fetches_rows_in_pages(self):
        class Cursor:
            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows

        class Connection:
            def __init__(self):
                self.calls = []

            def execute(self, sql, params=()):
                self.calls.append(list(params))
                size, offset = params[-2], params[-1]
                count = max(0, min(size, 2500 - offset))
                return Cursor([
                    {'id': f'r-{offset + index}'} for index in range(count)
                ])

        connection = Connection()
        rows = services._fetch_sla_export_rows(
            connection, ' FROM t WHERE 1 = 1', [], 2500, 2500, 1000,
        )
        self.assertEqual(len(rows), 2500)
        self.assertEqual([call[-2] for call in connection.calls], [1000, 1000, 500])
        self.assertEqual([call[-1] for call in connection.calls], [0, 1000, 2000])

    def test_truncated_report_is_marked(self):
        report = self._report()
        report['truncated'] = True
        csv_text = sla_export.render(report, 'csv').decode('utf-8-sig')
        self.assertIn('仅导出前', csv_text)
        html_text = sla_export.render(report, 'html').decode('utf-8')
        self.assertIn('仅导出前', html_text)
        self.assertEqual(sla_export.MAX_EXPORT_ROWS, 50000)


class _BatchConnection:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class TicketBatchRollbackTests(SimpleTestCase):
    def test_incident_batch_rolls_back_previous_items_on_failure(self):
        conn = _BatchConnection()
        calls = []

        def fake_action(ticket_id, user, data, conn=None):
            calls.append((ticket_id, conn is not None))
            if ticket_id == 't2':
                raise ValueError('工单已关闭')
            return {'ticket_number': f'INC-{ticket_id}', 'status': 'in_progress'}

        with patch.object(services, 'engine_connection', return_value=conn), patch.object(
            services, 'perform_incident_action', side_effect=fake_action,
        ):
            payload = services.batch_incident_actions(
                ['t1', 't2'], {}, {'action': 'start', 'rollback_on_failure': True},
            )
        self.assertTrue(payload['rolled_back'])
        self.assertEqual(payload['succeeded'], 0)
        self.assertEqual(payload['failed'], 2)
        self.assertTrue(payload['items'][0]['rolled_back'])
        self.assertIn('工单已关闭', payload['items'][1]['message'])
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)
        self.assertEqual(calls, [('t1', True), ('t2', True)])

    def test_incident_batch_commits_once_when_all_succeed(self):
        conn = _BatchConnection()

        def fake_action(ticket_id, user, data, conn=None):
            return {'ticket_number': f'INC-{ticket_id}', 'status': 'in_progress'}

        with patch.object(services, 'engine_connection', return_value=conn), patch.object(
            services, 'perform_incident_action', side_effect=fake_action,
        ):
            payload = services.batch_incident_actions(
                ['t1', 't2'], {}, {'action': 'start', 'rollback_on_failure': True},
            )
        self.assertFalse(payload['rolled_back'])
        self.assertEqual(payload['succeeded'], 2)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)

    def test_service_batch_rolls_back_on_failure(self):
        conn = _BatchConnection()

        def fake_action(request_id, user, data, conn=None):
            if request_id == 's2':
                raise ValueError('状态不允许')
            return {'request_number': f'REQ-{request_id}', 'status': 'approved'}

        with patch.object(services, 'engine_connection', return_value=conn), patch.object(
            services, 'perform_service_request_action', side_effect=fake_action,
        ):
            payload = services.batch_service_request_actions(
                ['s1', 's2'], {}, {'action': 'approve', 'rollback_on_failure': True},
            )
        self.assertTrue(payload['rolled_back'])
        self.assertEqual(payload['failed'], 2)
        self.assertTrue(payload['items'][0]['rolled_back'])
        self.assertEqual(conn.rollbacks, 1)
