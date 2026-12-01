"""Wave 6 工单、服务申请与 SLA 接口。"""
from __future__ import annotations

from django.http import HttpResponse, StreamingHttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception
from rbac.permissions import build_rbac_permission

from . import services

# 申请人可自行执行的服务申请动作；其余动作需要服务台管理权限。
REQUESTER_ACTIONS = {'confirm_complete', 'return', 'cancel', 'link_change_order'}


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _paged(request, default_size=20):
    try:
        page = max(1, int(request.query_params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(
            request.query_params.get('page_size')
            or request.query_params.get('limit')
            or default_size
        )
    except (TypeError, ValueError):
        page_size = default_size
    return page, max(1, min(page_size, 200))


def _flag(value):
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def _summary_text(payload, *keys):
    for key in keys:
        value = payload.get(key) if isinstance(payload, dict) else None
        if value:
            return str(value)
    return ''


class TicketOverviewViewSet(NetopsServiceViewSet):
    """统一工单列表与统计摘要。"""

    netops_module = 'tickets'
    rbac_permissions = {
        'list': 'netops.ticket.view',
        'summary': 'netops.ticket.view',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_unified_tickets,
            self.netops_user(),
            page=page,
            page_size=page_size,
            source_type=request.query_params.get('source_type') or 'all',
            status=request.query_params.get('status') or '',
            search=request.query_params.get('search') or request.query_params.get('q') or '',
            my_todo=_flag(request.query_params.get('my_todo')),
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def summary(self, request):
        payload = _run(
            services.get_ticket_summary,
            self.netops_user(),
            from_date=request.query_params.get('from_date') or '',
            to_date=request.query_params.get('to_date') or '',
        )
        return Response(payload)


class IncidentTicketViewSet(NetopsServiceViewSet):
    """故障工单：列表、详情、状态动作与从告警建单。"""

    netops_module = 'tickets'
    rbac_permissions = {
        'list': 'netops.ticket.view',
        'retrieve': 'netops.ticket.view',
        'actions': 'netops.ticket.manage',
        'batch_actions': 'netops.ticket.manage',
        'export': 'netops.ticket.view',
        'from_incident': 'netops.ticket.manage',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_incident_tickets,
            self.netops_user(),
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            search=request.query_params.get('search') or request.query_params.get('q') or '',
            my_todo=_flag(request.query_params.get('my_todo')),
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_incident_ticket, pk, self.netops_user())
        if not payload:
            raise NotFound('故障工单不存在')
        return Response(payload)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'(?P<ticket_id>[^/.]+)/actions',
    )
    def actions(self, request, ticket_id=None):
        payload = _run(
            services.perform_incident_action,
            ticket_id,
            self.netops_user(),
            request.data or {},
        )
        action_name = str((request.data or {}).get('action') or '').strip().lower()
        mirror_event(
            request=request,
            action=f'ticket.incident.{action_name or "action"}',
            title=f'故障工单 {ticket_id} 执行 {action_name}',
            summary=_summary_text(payload, 'ticket_number', 'title'),
            resource_type='netops_incident_ticket',
            resource_id=ticket_id,
            resource_name=_summary_text(payload, 'ticket_number', 'title'),
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-actions')
    def batch_actions(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            services.batch_incident_actions,
            data.get('ids'),
            self.netops_user(),
            data,
        )
        mirror_event(
            request=request,
            action=f"ticket.incident.batch.{payload.get('action') or 'action'}",
            title=f"批量执行故障工单操作 {payload.get('action') or ''}".strip(),
            summary=f"成功 {payload['succeeded']} 张，失败 {payload['failed']} 张",
            resource_type='netops_incident_ticket',
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='export')
    def export(self, request):
        rows, total, truncated = _run(
            services.ticket_export_plan,
            request.query_params,
            self.netops_user(),
        )

        def stream():
            yield '\ufeff' + services.ticket_export_csv_header()
            for row in rows:
                yield services.ticket_export_csv_row(row)

        response = StreamingHttpResponse(
            stream(), content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = (
            'attachment; filename="netops-incident-tickets.csv"'
        )
        response['Cache-Control'] = 'no-store'
        response['X-Netops-Export-Rows'] = str(
            min(total, services.MAX_TICKET_EXPORT_ROWS)
        )
        response['X-Netops-Export-Truncated'] = '1' if truncated else '0'
        return response

    @action(
        detail=False,
        methods=['post'],
        url_path=r'from-incident/(?P<incident_id>[^/.]+)',
    )
    def from_incident(self, request, incident_id=None):
        payload = _run(
            services.create_ticket_from_incident, incident_id, self.netops_user()
        )
        ticket = payload.get('ticket') or {}
        mirror_event(
            request=request,
            action='ticket.incident.create_from_incident',
            title=f'从告警 {incident_id} 创建故障工单',
            summary=_summary_text(ticket, 'ticket_number', 'title'),
            resource_type='netops_incident_ticket',
            resource_id=str(ticket.get('id') or ''),
            resource_name=_summary_text(ticket, 'ticket_number', 'title'),
            metadata={'created': bool(payload.get('created'))},
        )
        return Response(
            payload,
            status=status.HTTP_201_CREATED if payload.get('created') else status.HTTP_200_OK,
        )


class AssignmentGroupViewSet(NetopsServiceViewSet):
    """责任组与成员维护。"""

    netops_module = 'tickets'
    # 引擎的责任组接口都按指派权限校验，Django 侧统一要求管理权限。
    rbac_permissions = {
        'list': 'netops.ticket.manage',
        'retrieve': 'netops.ticket.manage',
        'members': 'netops.ticket.manage',
        'create': 'netops.ticket.manage',
        'update': 'netops.ticket.manage',
        'partial_update': 'netops.ticket.manage',
        'destroy': 'netops.ticket.manage',
        'member_detail': 'netops.ticket.manage',
        'users': 'netops.ticket.manage',
    }

    def list(self, request):
        payload = _run(services.list_assignment_groups, self.netops_user())
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_assignment_group, pk, self.netops_user())
        if not payload:
            raise NotFound('责任组不存在')
        return Response(payload)

    def create(self, request):
        payload = _run(
            services.create_assignment_group, self.netops_user(), request.data or {}
        )
        mirror_event(
            request=request,
            action='ticket.group.create',
            title=f'创建责任组 {_summary_text(payload, "name")}',
            resource_type='netops_ticket_group',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        return self._update_group(request, pk, partial=False)

    def partial_update(self, request, pk=None):
        return self._update_group(request, pk, partial=True)

    def _update_group(self, request, group_id, *, partial):
        payload = _run(
            services.update_assignment_group, group_id, self.netops_user(), request.data or {}
        )
        mirror_event(
            request=request,
            action='ticket.group.update',
            title=f'更新责任组 {_summary_text(payload, "name") or group_id}',
            resource_type='netops_ticket_group',
            resource_id=group_id,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_assignment_group, pk, self.netops_user())
        mirror_event(
            request=request,
            action='ticket.group.delete',
            title=f'删除责任组 {pk}',
            resource_type='netops_ticket_group',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='users')
    def users(self, request):
        payload = _run(
            services.list_ticket_users,
            request.query_params.get('q') or request.query_params.get('search') or '',
            limit=request.query_params.get('limit') or 50,
        )
        return Response(payload)

    @action(detail=True, methods=['get', 'post'], url_path='members')
    def members(self, request, pk=None):
        if request.method == 'GET':
            payload = _run(
                services.list_assignment_group_members, pk, self.netops_user()
            )
            return Response(payload)
        data = request.data or {}
        payload = _run(
            services.add_assignment_group_member,
            pk,
            self.netops_user(),
            data.get('user_id'),
        )
        mirror_event(
            request=request,
            action='ticket.group.member.add',
            title=f'责任组 {pk} 增加成员',
            summary=str(data.get('user_id') or ''),
            resource_type='netops_ticket_group',
            resource_id=pk,
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=['delete'],
        url_path=r'members/(?P<user_id>[^/.]+)',
    )
    def member_detail(self, request, pk=None, user_id=None):
        payload = _run(
            services.remove_assignment_group_member, pk, self.netops_user(), user_id
        )
        mirror_event(
            request=request,
            action='ticket.group.member.remove',
            title=f'责任组 {pk} 移除成员',
            summary=str(user_id or ''),
            resource_type='netops_ticket_group',
            resource_id=pk,
        )
        return Response(payload)


class ServiceCatalogViewSet(NetopsServiceViewSet):
    """服务目录与服务目录版本。"""

    netops_module = 'tickets'
    rbac_permissions = {
        'list': 'netops.service.view',
        'retrieve': 'netops.service.view',
        'create': 'netops.service.manage',
        'versions': 'netops.service.manage',
        'deactivate': 'netops.service.manage',
        'activate': 'netops.service.manage',
        'destroy': 'netops.service.manage',
    }

    def list(self, request):
        payload = _run(
            services.list_service_catalog,
            self.netops_user(),
            include_inactive=_flag(request.query_params.get('include_inactive')),
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_catalog_item, pk, self.netops_user())
        if not payload:
            raise NotFound('服务目录项不存在')
        return Response(payload)

    def create(self, request):
        payload = _run(
            services.create_catalog_item, self.netops_user(), request.data or {}
        )
        mirror_event(
            request=request,
            action='service.catalog.create',
            title=f'创建服务目录项 {_summary_text(payload, "name")}',
            resource_type='netops_service_catalog',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'(?P<item_id>[^/.]+)/versions',
    )
    def versions(self, request, item_id=None):
        payload = _run(
            services.publish_catalog_version,
            item_id,
            self.netops_user(),
            request.data or {},
        )
        mirror_event(
            request=request,
            action='service.catalog.publish',
            title=f'发布服务目录版本 {item_id}',
            summary=f'版本 {payload.get("version")}',
            resource_type='netops_service_catalog',
            resource_id=item_id,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='deactivate')
    def deactivate(self, request, pk=None):
        payload = _run(
            services.set_catalog_item_active, pk, self.netops_user(), False,
        )
        mirror_event(
            request=request,
            action='service.catalog.deactivate',
            title=f'停用服务目录项 {_summary_text(payload, "name") or pk}',
            resource_type='netops_service_catalog',
            resource_id=pk,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='activate')
    def activate(self, request, pk=None):
        payload = _run(
            services.set_catalog_item_active, pk, self.netops_user(), True,
        )
        mirror_event(
            request=request,
            action='service.catalog.activate',
            title=f'启用服务目录项 {_summary_text(payload, "name") or pk}',
            resource_type='netops_service_catalog',
            resource_id=pk,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    def destroy(self, request, pk=None):
        payload = _run(
            services.delete_catalog_item, pk, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='service.catalog.delete',
            title=f'删除服务目录项 {pk}',
            resource_type='netops_service_catalog',
            resource_id=pk,
        )
        return Response(payload)


class ServiceRequestViewSet(NetopsServiceViewSet):
    """服务申请：申请、流转动作与变更单关联。"""

    netops_module = 'tickets'
    rbac_permissions = {
        'list': 'netops.service.view',
        'retrieve': 'netops.service.view',
        'create': 'netops.service.request',
        'actions': 'netops.service.manage',
        'batch_actions': 'netops.service.manage',
        'export': 'netops.service.view',
        'change_orders': 'netops.service.request',
    }

    def get_permissions(self):
        action_name = getattr(self, 'action', None)
        if action_name in {'actions', 'batch_actions'}:
            try:
                data = self.request.data or {}
            except Exception:  # noqa: BLE001 - 正文解析失败时按管理动作处理
                data = {}
            requested = str(data.get('action') or '').strip().lower()
            code = (
                'netops.service.request'
                if requested in REQUESTER_ACTIONS
                else 'netops.service.manage'
            )
            return [IsAuthenticated(), build_rbac_permission(code)()]
        return super().get_permissions()

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_service_requests,
            self.netops_user(),
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            search=request.query_params.get('search') or request.query_params.get('q') or '',
            my_todo=_flag(request.query_params.get('my_todo')),
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_service_request, pk, self.netops_user())
        if not payload:
            raise NotFound('服务申请不存在')
        return Response(payload)

    def create(self, request):
        payload = _run(
            services.create_service_request, self.netops_user(), request.data or {}
        )
        mirror_event(
            request=request,
            action='service.request.create',
            title=f'提交服务申请 {_summary_text(payload, "request_number", "title")}',
            summary=_summary_text(payload, 'title'),
            resource_type='netops_service_request',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'request_number', 'title'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'(?P<request_id>[^/.]+)/actions',
    )
    def actions(self, request, request_id=None):
        payload = _run(
            services.perform_service_request_action,
            request_id,
            self.netops_user(),
            request.data or {},
        )
        action_name = str((request.data or {}).get('action') or '').strip().lower()
        mirror_event(
            request=request,
            action=f'service.request.{action_name or "action"}',
            title=f'服务申请 {request_id} 执行 {action_name}',
            summary=_summary_text(payload, 'request_number', 'title'),
            resource_type='netops_service_request',
            resource_id=request_id,
            resource_name=_summary_text(payload, 'request_number', 'title'),
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-actions')
    def batch_actions(self, request):
        data = request.data or {}
        payload = _run(
            services.batch_service_request_actions,
            data.get('ids') or [],
            self.netops_user(),
            data,
        )
        action_name = str(data.get('action') or '').strip().lower()
        mirror_event(
            request=request,
            action=f'service.request.batch_{action_name or "action"}',
            title=f'批量执行服务申请操作 {action_name}',
            summary=(
                f"成功 {payload.get('succeeded') or 0} 个，"
                f"失败 {payload.get('failed') or 0} 个"
            ),
            resource_type='netops_service_request',
            metadata={
                'action': action_name,
                'ids': [item.get('id') for item in payload.get('items') or []],
                'succeeded': payload.get('succeeded') or 0,
                'failed': payload.get('failed') or 0,
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def export(self, request):
        rows, total, truncated = _run(
            services.service_request_export_plan,
            request.query_params,
            self.netops_user(),
        )

        def stream():
            yield '\ufeff' + services.service_request_export_csv_header()
            for row in rows:
                yield services.service_request_export_csv_row(row)

        response = StreamingHttpResponse(
            stream(), content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = (
            'attachment; filename="netops-service-requests.csv"'
        )
        response['Cache-Control'] = 'no-store'
        response['X-Netops-Export-Rows'] = str(
            min(total, services.MAX_TICKET_EXPORT_ROWS)
        )
        response['X-Netops-Export-Truncated'] = '1' if truncated else '0'
        return response

    @action(
        detail=False,
        methods=['post'],
        url_path=r'(?P<request_id>[^/.]+)/change-orders',
    )
    def change_orders(self, request, request_id=None):
        data = request.data or {}
        payload = _run(
            services.link_change_order,
            request_id,
            self.netops_user(),
            data.get('change_order_number'),
        )
        mirror_event(
            request=request,
            action='service.request.link_change_order',
            title=f'服务申请 {request_id} 关联变更单',
            summary=str(data.get('change_order_number') or ''),
            resource_type='netops_service_request',
            resource_id=request_id,
        )
        return Response(payload)


class SlaConfigViewSet(NetopsServiceViewSet):
    """工作日历与 SLA 策略。"""

    netops_module = 'tickets'
    rbac_permissions = {
        'work_calendars': 'netops.sla.view',
        'policies': 'netops.sla.view',
        'breaches': 'netops.sla.view',
        'breaches_export': 'netops.sla.view',
        'notification_settings': 'netops.sla.view',
    }

    def get_permissions(self):
        action_name = getattr(self, 'action', None)
        method = getattr(self.request, 'method', 'GET')
        if action_name in {'work_calendars', 'policies', 'notification_settings'} and method == 'POST':
            return [IsAuthenticated(), build_rbac_permission('netops.sla.manage')()]
        return super().get_permissions()

    @action(detail=False, methods=['get', 'post'], url_path='work-calendars')
    def work_calendars(self, request):
        if request.method == 'GET':
            payload = _run(services.list_work_calendars, self.netops_user())
            return Response(payload)
        payload = _run(
            services.create_or_version_work_calendar,
            self.netops_user(),
            request.data or {},
        )
        mirror_event(
            request=request,
            action='sla.calendar.save',
            title=f'保存工作日历 {_summary_text(payload, "name")}',
            resource_type='netops_work_calendar',
            resource_id=str(payload.get('calendar_id') or payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get', 'post'], url_path='policies')
    def policies(self, request):
        if request.method == 'GET':
            payload = _run(services.list_sla_policies, self.netops_user())
            return Response(payload)
        payload = _run(
            services.create_or_version_sla_policy,
            self.netops_user(),
            request.data or {},
        )
        mirror_event(
            request=request,
            action='sla.policy.save',
            title=f'保存 SLA 策略 {_summary_text(payload, "name")}',
            summary=f'{_summary_text(payload, "source_type")} {_summary_text(payload, "priority")}',
            resource_type='netops_sla_policy',
            resource_id=str(payload.get('policy_id') or payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'], url_path='breaches')
    def breaches(self, request):
        page, page_size = _paged(request, default_size=20)
        payload = _run(
            services.list_sla_breaches,
            self.netops_user(),
            page=page,
            page_size=page_size,
            source_type=request.query_params.get('source_type') or '',
            kind=request.query_params.get('kind') or '',
            status=request.query_params.get('status', 'breached'),
            from_date=request.query_params.get('from') or '',
            to_date=request.query_params.get('to') or '',
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='breaches/export')
    def breaches_export(self, request):
        payload = _run(
            services.export_sla_breaches,
            self.netops_user(),
            request.query_params,
        )
        mirror_event(
            request=request,
            action='sla.breaches.export',
            title=f'SLA 违约报表导出 {payload.get("filename") or ""}',
            summary=(
                f'明细 {payload.get("row_count", 0)} 条'
                + ('，已截断' if payload.get('truncated') else '')
            ),
            resource_type='netops_sla_report',
        )
        response = HttpResponse(
            payload.get('content') or b'',
            content_type=payload.get('content_type') or 'application/octet-stream',
        )
        response['Content-Disposition'] = (
            f'attachment; filename="{payload.get("filename") or "sla-breaches.csv"}"'
        )
        response['Content-Length'] = str(len(payload.get('content') or b''))
        response['X-SLA-Export-Rows'] = str(int(payload.get('row_count') or 0))
        response['X-SLA-Export-Truncated'] = 'true' if payload.get('truncated') else 'false'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=False, methods=['get', 'post'], url_path='notification-settings')
    def notification_settings(self, request):
        if request.method == 'GET':
            return Response(_run(services.get_sla_notification_settings))
        payload = _run(
            services.update_sla_notification_settings,
            self.netops_user(),
            request.data or {},
        )
        mirror_event(
            request=request,
            action='sla.notification_settings.save',
            title=f"SLA 违约通知{'开启' if payload.get('enabled') else '关闭'}",
            resource_type='netops_sla_settings',
            resource_id='default',
        )
        return Response(payload)