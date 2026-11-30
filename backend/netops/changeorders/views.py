"""变更工单接口。"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _label(payload, *keys):
    payload = payload if isinstance(payload, dict) else {}
    for key in keys:
        value = payload.get(key)
        if value:
            return str(value)
    return ''


class ChangeOrderViewSet(NetopsServiceViewSet):
    netops_module = 'changeorders'
    rbac_permissions = {
        'list': 'netops.change.view',
        'retrieve': 'netops.change.view',
        'summary': 'netops.change.view',
        'bookmarks': 'netops.change.view',
        'create': 'netops.change.manage',
        'update': 'netops.change.manage',
        'partial_update': 'netops.change.manage',
        'destroy': 'netops.change.manage',
        'transition': 'netops.change.manage',
        'bookmark': 'netops.change.manage',
    }

    def list(self, request):
        return Response(
            _run(services.list_orders, request.query_params, self.netops_user())
        )

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_order, pk, self.netops_user()))

    def create(self, request):
        payload = _run(services.create_order, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='change_order.create',
            title=f'创建变更工单 {_label(payload, "order_number", "title", "id")}',
            summary=_label(payload, 'title'),
            resource_type='netops_change_order',
            resource_id=str(payload.get('id') or ''),
            resource_name=_label(payload, 'title'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            services.update_order, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='change_order.update',
            title=f'更新变更工单 {_label(payload, "order_number") or pk}',
            resource_type='netops_change_order',
            resource_id=pk,
            resource_name=_label(payload, 'title'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_order, pk, self.netops_user())
        mirror_event(
            request=request,
            action='change_order.delete',
            title=f'删除变更工单 {pk}',
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response({'deleted': bool(payload)})

    @action(detail=False, methods=['get'], url_path='summary')
    def summary(self, request):
        return Response(_run(services.get_summary, self.netops_user()))

    @action(detail=True, methods=['post'], url_path='transition')
    def transition(self, request, pk=None):
        payload = _run(
            services.transition_order, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='change_order.transition',
            title=f'变更工单 {_label(payload, "order_number") or pk} 流转到 {_label(payload, "status")}',
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='bookmark')
    def bookmark(self, request, pk=None):
        return Response(_run(services.toggle_bookmark, pk, self.netops_user()))

    @action(detail=False, methods=['get'], url_path='bookmarks')
    def bookmarks(self, request):
        payload = _run(services.list_bookmarks, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})


class ChangeOrderTemplateViewSet(NetopsServiceViewSet):
    netops_module = 'changeorders'
    rbac_permissions = {
        'list': 'netops.change.view',
        'create': 'netops.change.manage',
        'destroy': 'netops.change.manage',
    }

    def list(self, request):
        payload = _run(services.list_templates, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})

    def create(self, request):
        payload = _run(
            services.create_template, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='change_order.template.create',
            title=f'创建变更模板 {_label(payload, "name", "id")}',
            resource_type='netops_change_template',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=201)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_template, pk, self.netops_user())
        return Response({'deleted': bool(payload)})