"""故障事件处理流接口。

事件由引擎从告警投影生成；本接口提供列表、详情、状态流转、指派与建单，
并在 Django 侧执行显式状态机校验，非法流转返回 400。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet

from . import incident_aggregation, incident_service
from .views import _page_params, _require_permission, _run


def _require_manage(request):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.incident.manage']):
        raise PermissionDenied('没有管理故障事件聚合规则的权限。')


def _incidents():
    from netops.engine.services import monitoring_incident_service

    return monitoring_incident_service


def _get_or_404(conn, incident_id_value):
    incident = _run(_incidents().get_incident, conn, incident_id_value, sync=False)
    if not incident:
        raise NotFound('故障事件不存在')
    return incident


def _apply_status(conn, incident_id_value, target, actor):
    incident = _get_or_404(conn, incident_id_value)
    try:
        incident_service.ensure_transition(incident.get('status'), target)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    result = _run(
        _incidents().update_incident_status, conn, incident_id_value, target, actor,
    )
    if not result:
        raise NotFound('故障事件不存在')
    return result


class IncidentViewSet(NetopsServiceViewSet):
    """故障事件：投影列表、状态机、指派与工单关联。"""

    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.incident.view',
        'retrieve': 'netops.incident.view',
        'summary': 'netops.incident.view',
        'aggregation_rules': 'netops.incident.view',
        'sync': 'netops.incident.manage',
        'acknowledge': 'netops.incident.manage',
        'investigate': 'netops.incident.manage',
        'resolve': 'netops.incident.manage',
        'assign': 'netops.incident.manage',
        'create_ticket': 'netops.ticket.manage',
        'impact': 'netops.incident.view',
        'playbooks': 'netops.incident.view',
        'execute_playbook': 'netops.playbook.execute',
    }

    def list(self, request):
        page, page_size = _page_params(request)
        sync = str(request.query_params.get('sync') or '').lower() in ('1', 'true', 'yes')
        with engine_connection() as conn:
            payload = _run(
                _incidents().list_incidents, conn,
                status=request.query_params.get('status') or 'active',
                severity=request.query_params.get('severity') or 'all',
                site=request.query_params.get('site') or 'all',
                device_id=request.query_params.get('device_id') or None,
                page=page,
                page_size=page_size,
                sync=sync,
            )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            incident = _get_or_404(conn, pk)
            tickets = _run(incident_service.linked_tickets, conn, pk)
        return Response({'incident': incident, 'tickets': tickets})

    @action(detail=False, methods=['get'])
    def summary(self, request):
        with engine_connection() as conn:
            payload = _run(incident_service.summary, conn)
        return Response(payload)

    @action(detail=False, methods=['get', 'put'], url_path='aggregation-rules')
    def aggregation_rules(self, request):
        if request.method == 'GET':
            return Response(_run(incident_aggregation.get_rules))
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(
                incident_aggregation.save_rules,
                request.data or {}, request.user, conn,
            )
        mirror_event(
            request,
            action='netops.incident.aggregation.update',
            title='更新故障事件聚合规则',
            summary=(
                f'聚合维度：{"/".join(payload.get("group_by") or [])}；'
                f'新事件通知：{"开" if payload.get("notify_on_open") else "关"}'
            ),
            resource_type='netops.incident.aggregation',
            resource_id='platform',
            metadata={
                'group_by': payload.get('group_by') or [],
                'reachability_merge': bool(payload.get('reachability_merge')),
                'notify_channels': payload.get('notify_channels') or [],
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def sync(self, request):
        with engine_connection() as conn:
            result = _run(incident_service.sync_with_policy, conn)
            payload = _run(incident_service.summary, conn)
        mirror_event(
            request,
            action='netops.incident.sync',
            title='同步故障事件投影',
            summary=(
                f'活动事件 {payload.get("active_total", 0)} 个，'
                f'新开 {result.get("opened", 0)} 个，恢复 {result.get("resolved", 0)} 个'
            ),
            resource_type='netops.incident',
            metadata={
                'opened': result.get('opened', 0),
                'resolved': result.get('resolved', 0),
                'notified': result.get('notified', 0),
            },
        )
        return Response({**payload, **result})

    @action(detail=True, methods=['get'], url_path='impact')
    def impact(self, request, pk=None):
        sync = str(request.query_params.get('sync') or '').lower() in ('1', 'true', 'yes')
        with engine_connection() as conn:
            payload = _run(
                _incidents().get_incident_impact, conn, pk, sync=sync,
            )
        if payload is None:
            raise NotFound('故障事件不存在')
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='playbooks')
    def playbooks(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(_incidents().recommend_incident_playbooks, conn, pk)
        if payload is None:
            raise NotFound('故障事件不存在')
        policy = payload.get('policy') if isinstance(payload.get('policy'), dict) else {}
        payload['policy'] = {**policy, 'automatic_execution': False}
        return Response(payload)

    @action(detail=True, methods=['post'], url_path=r'playbooks/(?P<scenario_id>[^/.]+)/execute')
    def execute_playbook(self, request, pk=None, scenario_id=None):
        """把故障事件的只读建议转成受审批约束的 Playbook 执行。"""
        _require_permission(request, 'netops.playbook.execute', '没有发起 Playbook 执行的权限。')
        data = request.data if isinstance(request.data, dict) else {}
        if data.get('confirmed') is not True:
            raise ValidationError('请先确认执行影响。')
        reason = str(data.get('reason') or '').strip()
        if not reason:
            raise ValidationError('请填写执行说明。')
        change_order = str(data.get('change_order_id') or '').strip()
        if not change_order:
            raise ValidationError('故障事件联动执行必须关联实施中的配置变更工单。')
        with engine_connection() as conn:
            payload = _run(_incidents().recommend_incident_playbooks, conn, pk)
        if payload is None:
            raise NotFound('故障事件不存在')
        item = next(
            (entry for entry in payload.get('items') or []
             if str(entry.get('scenario_id')) == str(scenario_id)),
            None,
        )
        if item is None:
            raise ValidationError('该 Playbook 不在当前故障事件的建议列表中。')
        if not item.get('manual_execution_allowed'):
            raise ValidationError('该 Playbook 不允许手动执行。')
        device_id = str(item.get('device_id') or '').strip()
        if not device_id:
            raise ValidationError('故障事件缺少可执行的主设备。')
        from netops.automation import playbook_runs

        result = _run(
            playbook_runs.create_execution,
            {
                'scenario_id': str(scenario_id),
                'device_ids': [device_id],
                'variables': data.get('variables') or {},
                'concurrency': 1,
                'dry_run': bool(data.get('dry_run')),
                'change_order_id': change_order,
                'mfa_code': data.get('mfa_code') or '',
            },
            user=self.netops_user(),
            request_user=request.user,
        )
        mirror_event(
            request,
            action='netops.incident.playbook.execute',
            title=f"故障事件联动执行 {result.get('scenario_name') or scenario_id}",
            summary=f"{reason}；设备 {device_id}；变更单 {result.get('change_order_number') or change_order}",
            resource_type='netops_playbook_execution',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('scenario_name') or scenario_id),
            severity='warning',
            metadata={
                'incident_id': str(pk),
                'scenario_id': str(scenario_id),
                'change_order_id': result.get('change_order_id') or change_order,
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        with engine_connection() as conn:
            incident = _apply_status(conn, pk, 'acknowledged', request.user.username)
        mirror_event(
            request,
            action='netops.incident.acknowledge',
            title=f'确认故障事件 {incident.get("title", "")}',
            resource_type='netops.incident',
            resource_id=pk,
            resource_name=str(incident.get('title') or ''),
        )
        return Response(incident)

    @action(detail=True, methods=['post'])
    def investigate(self, request, pk=None):
        with engine_connection() as conn:
            incident = _apply_status(conn, pk, 'investigating', request.user.username)
        mirror_event(
            request,
            action='netops.incident.investigate',
            title=f'开始处理故障事件 {incident.get("title", "")}',
            resource_type='netops.incident',
            resource_id=pk,
            resource_name=str(incident.get('title') or ''),
        )
        return Response(incident)

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        with engine_connection() as conn:
            incident = _apply_status(conn, pk, 'resolved', request.user.username)
        mirror_event(
            request,
            action='netops.incident.resolve',
            title=f'解决故障事件 {incident.get("title", "")}',
            resource_type='netops.incident',
            resource_id=pk,
            resource_name=str(incident.get('title') or ''),
        )
        return Response(incident)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        assignee = str(request.data.get('assignee') or '').strip()
        if len(assignee) > 150:
            raise ValidationError('处理人长度不能超过 150 个字符')
        with engine_connection() as conn:
            incident = _get_or_404(conn, pk)
            try:
                incident_service.ensure_assignable(incident.get('status'))
            except ValueError as exc:
                raise ValidationError(str(exc)) from exc
            result = _run(
                _incidents().assign_incident, conn, pk, assignee,
            )
            if not result:
                raise NotFound('故障事件不存在')
        mirror_event(
            request,
            action='netops.incident.assign',
            title=f'指派故障事件 {result.get("title", "")}',
            summary=f'处理人：{assignee or "未指派"}',
            resource_type='netops.incident',
            resource_id=pk,
            resource_name=str(result.get('title') or ''),
        )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='ticket')
    def create_ticket(self, request, pk=None):
        from netops.tickets import services as ticket_services

        with engine_connection() as conn:
            _get_or_404(conn, pk)
        payload = _run(ticket_services.create_ticket_from_incident, pk, self.netops_user())
        ticket = payload.get('ticket') or {}
        mirror_event(
            request,
            action='netops.incident.create_ticket',
            title=f'从故障事件 {pk} 创建工单',
            summary=str(ticket.get('ticket_number') or ''),
            resource_type='netops_incident_ticket',
            resource_id=str(ticket.get('id') or ''),
            resource_name=str(ticket.get('ticket_number') or ticket.get('title') or ''),
            metadata={'created': bool(payload.get('created'))},
        )
        return Response(
            payload,
            status=status.HTTP_201_CREATED if payload.get('created') else status.HTTP_200_OK,
        )
