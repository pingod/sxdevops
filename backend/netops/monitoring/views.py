"""Wave 3 监控、告警、拓扑、WAN 与容量接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import alert_service, capacity_service, services


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _page_params(request, default_size=20):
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
    page_size = max(1, min(page_size, 200))
    return page, page_size


class MonitoringViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    rbac_permissions = {'history': 'netops.monitoring.view'}

    def list(self, request):
        with engine_connection() as conn:
            payload = _run(services.overview, conn)
        return Response(payload)

    def retrieve(self, request, pk=None):
        try:
            range_hours = int(request.query_params.get('range_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('range_hours 必须是整数')
        with engine_connection() as conn:
            payload = _run(services.device_detail, conn, pk, range_hours)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def history(self, request):
        try:
            range_hours = int(request.query_params.get('range_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('range_hours 必须是整数')
        with engine_connection() as conn:
            payload = _run(services.history, conn, range_hours)
        return Response(payload)


class AlertViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.alert.view',
        'retrieve': 'netops.alert.view',
        'summary': 'netops.alert.view',
        'activity': 'netops.alert.view',
        'acknowledge': 'netops.alert.operate',
        'assign': 'netops.alert.operate',
        'resolve': 'netops.alert.operate',
    }

    def list(self, request):
        page, page_size = _page_params(request)
        with engine_connection() as conn:
            items, total = _run(
                alert_service.list_alerts, conn, request.query_params,
                page, page_size,
            )
        return Response({
            'items': items,
            'total': total,
            'page': page,
            'page_size': page_size,
        })

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            alert = _run(alert_service.get_alert, conn, pk)
            flow = _run(alert_service.activity, conn, pk, 100)
        return Response({'alert': alert, 'activity': flow})

    @action(detail=False, methods=['get'])
    def summary(self, request):
        with engine_connection() as conn:
            payload = _run(alert_service.summary, conn)
        return Response(payload)

    @action(detail=True, methods=['get'])
    def activity(self, request, pk=None):
        with engine_connection() as conn:
            items = _run(alert_service.activity, conn, pk, 200)
        return Response({'items': items, 'total': len(items)})

    @action(detail=True, methods=['post'])
    def acknowledge(self, request, pk=None):
        note = str(request.data.get('note') or '')
        with engine_connection() as conn:
            alert = _run(
                alert_service.acknowledge, conn, pk, request.user.username, note,
            )
        mirror_event(
            request,
            action='netops.alert.acknowledge',
            title=f'确认网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        assignee = str(request.data.get('assignee') or '').strip()
        note = str(request.data.get('note') or '')
        with engine_connection() as conn:
            alert = _run(
                alert_service.assign, conn, pk, assignee,
                request.user.username, note,
            )
        mirror_event(
            request,
            action='netops.alert.assign',
            title=f'指派网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        note = str(request.data.get('note') or '')
        resolve_type = str(request.data.get('resolve_type') or 'manual')
        with engine_connection() as conn:
            alert = _run(
                alert_service.resolve, conn, pk, request.user.username,
                note, resolve_type,
            )
        mirror_event(
            request,
            action='netops.alert.resolve',
            title=f'恢复网络告警 {alert.get("title", "")}',
            resource_type='netops.alert',
            resource_id=pk,
            resource_name=str(alert.get('title') or ''),
        )
        return Response(alert)


class TopologyViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.topology.view',
        'layout': 'netops.topology.view',
    }

    def get_permissions(self):
        if getattr(self, 'action', None) == 'layout' and self.request.method == 'PUT':
            from rest_framework.permissions import IsAuthenticated

            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.topology.manage')(),
            ]
        return super().get_permissions()

    def list(self, request):
        params = request.query_params
        limit = params.get('limit')
        try:
            limit_value = int(limit) if limit not in (None, '') else 2000
        except (TypeError, ValueError):
            raise ValidationError('limit 必须是整数')

        def _graph():
            from netops.engine.services.topology_graph_service import get_graph

            return get_graph(
                tenant_id='tenant-default',
                view=str(params.get('view') or 'all'),
                site_id=str(params.get('site_id') or '') or None,
                limit=limit_value,
                include_stale=str(params.get('include_stale') or '').lower()
                in {'1', 'true', 'yes'},
            )

        return Response(_run(_graph))

    @action(detail=False, methods=['get', 'put'], url_path='layout')
    def layout(self, request):
        from . import topology_service

        user_id = request.user.get_username()
        if request.method == 'GET':
            with engine_connection() as conn:
                payload = _run(topology_service.load_layout, conn, user_id)
            return Response(payload)
        with engine_connection() as conn:
            payload = _run(
                topology_service.save_layout, conn, user_id, request.data,
            )
        mirror_event(
            request,
            action='netops.topology.layout.save',
            title='保存网络拓扑布局',
            resource_type='netops.topology.layout',
            resource_id=user_id,
        )
        return Response(payload)


class WanLinkViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.wan.view',
        'retrieve': 'netops.wan.view',
        'history': 'netops.wan.view',
    }

    def list(self, request):
        page, page_size = _page_params(request)
        params = request.query_params

        def _call():
            from netops.engine.services.wan_link_service import list_wan_links

            return list_wan_links(
                page=page,
                page_size=page_size,
                site_id=str(params.get('site_id') or ''),
                provider=str(params.get('provider') or ''),
                health_status=str(params.get('health_status') or ''),
                link_role=str(params.get('link_role') or ''),
                group_id=str(params.get('group_id') or ''),
                keyword=str(params.get('keyword') or ''),
                tenant_id='',
            )

        payload = _run(_call)
        if isinstance(payload, dict):
            payload.setdefault('page', page)
            payload.setdefault('page_size', page_size)
        return Response(payload)

    def retrieve(self, request, pk=None):
        def _call():
            from netops.engine.services.wan_link_service import get_wan_link

            return get_wan_link(pk, tenant_id='')

        payload = _run(_call)
        if payload is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('WAN 链路不存在')
        return Response(payload)

    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        try:
            hours = int(request.query_params.get('history_hours') or 24)
        except (TypeError, ValueError):
            raise ValidationError('history_hours 必须是整数')

        def _call():
            from netops.engine.services.wan_link_service import get_wan_link_history

            return get_wan_link_history(pk, history_hours=hours, tenant_id='')

        payload = _run(_call)
        if payload is None:
            from rest_framework.exceptions import NotFound

            raise NotFound('WAN 链路不存在')
        return Response(payload)


class CapacityViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    rbac_permissions = {
        'list': 'netops.capacity.view',
        'forecast': 'netops.capacity.view',
        'device_trend': 'netops.capacity.view',
    }

    def list(self, request):
        with engine_connection() as conn:
            payload = _run(capacity_service.overview, conn)
        return Response(payload)

    @action(detail=False, methods=['get'])
    def forecast(self, request):
        with engine_connection() as conn:
            payload = _run(capacity_service.forecast, conn)
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/trend',
    )
    def device_trend(self, request, device_id=None):
        try:
            days = int(request.query_params.get('days') or 30)
            top_n = int(request.query_params.get('top_n') or 5)
        except (TypeError, ValueError):
            raise ValidationError('days 与 top_n 必须是整数')
        with engine_connection() as conn:
            payload = _run(
                capacity_service.device_trend, conn, device_id, days, top_n,
            )
        return Response(payload)