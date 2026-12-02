"""变更工单接口。"""
from __future__ import annotations

from django.http import FileResponse, StreamingHttpResponse
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import collaboration, services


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
        'assignment_options': 'netops.change.view',
        'validate_ticket': 'netops.change.view',
        'timeline': 'netops.change.view',
        'create': 'netops.change.manage',
        'update': 'netops.change.manage',
        'partial_update': 'netops.change.manage',
        'destroy': 'netops.change.manage',
        'transition': 'netops.change.manage',
        'bookmark': 'netops.change.manage',
        'assignment': 'netops.change.manage',
        'verification': 'netops.change.manage',
        'control_sheet': 'netops.change.manage',
        'emergency_review': 'netops.change.manage',
        'attachments': 'netops.change.view',
        'attachment_detail': 'netops.change.view',
        'attachment_preview': 'netops.change.view',
        'comments': 'netops.change.view',
        'result_review': 'netops.change.manage',
        'reminders': 'netops.change.view',
        'bulk_transition': 'netops.change.manage',
        'export': 'netops.change.view',
    }

    def get_permissions(self):
        action_name = getattr(self, 'action', None)
        method = getattr(self.request, 'method', 'GET')
        write_actions = {
            'attachments': 'POST',
            'attachment_detail': 'DELETE',
            'comments': 'POST',
        }
        if action_name in write_actions and method == write_actions[action_name]:
            from rest_framework.permissions import IsAuthenticated
            from rbac.permissions import build_rbac_permission

            return [
                IsAuthenticated(),
                build_rbac_permission('netops.change.manage')(),
            ]
        return super().get_permissions()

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

    @action(detail=False, methods=['get'], url_path='assignment-options')
    def assignment_options(self, request):
        payload = _run(services.assignment_options, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})

    @action(
        detail=False, methods=['get'],
        url_path=r'validate-ticket/(?P<order_number>[^/.]+)',
    )
    def validate_ticket(self, request, order_number=None):
        return Response(
            _run(services.validate_ticket, order_number, self.netops_user())
        )

    @action(detail=True, methods=['get'], url_path='timeline')
    def timeline(self, request, pk=None):
        payload = _run(services.get_timeline, pk, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=True, methods=['post'], url_path='assignment')
    def assignment(self, request, pk=None):
        payload = _run(
            services.assign_implementer, pk, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='change_order.assignment',
            title=f'变更工单 {_label(payload, "order_number") or pk} 更新实施人',
            summary=_label(payload, 'status'),
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='verification')
    def verification(self, request, pk=None):
        payload = _run(
            services.record_verification, pk, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='change_order.verification',
            title=f'变更工单 {_label(payload, "order_number") or pk} 记录验证',
            summary=_label((request.data or {}), 'kind'),
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='control-sheet')
    def control_sheet(self, request, pk=None):
        payload = _run(
            collaboration.upload_control_sheet,
            pk, request.FILES.get('file'), self.netops_user(),
            (request.data or {}).get('note', ''),
        )
        mirror_event(
            request=request,
            action='change_order.control_sheet.upload',
            title=f'变更工单 {pk} 上传控制表',
            summary=str(payload.get('file_name') or ''),
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='emergency-review')
    def emergency_review(self, request, pk=None):
        payload = _run(
            services.record_emergency_review, pk, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='change_order.emergency_review',
            title=f'紧急变更 {_label(payload, "order_number") or pk} 事后复核',
            summary=_label(payload, 'emergency_review_status'),
            resource_type='netops_change_order',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='transition')
    def transition(self, request, pk=None):
        payload = _run(
            services.transition_order, pk, request.data or {},
            self.netops_user(), request.user,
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

    @action(detail=True, methods=['get', 'post'], url_path='attachments')
    def attachments(self, request, pk=None):
        user = self.netops_user()
        if request.method == 'POST':
            payload = _run(
                collaboration.save_attachment, pk, request.FILES.get('file'), user,
            )
            mirror_event(
                request=request, action='change_order.attachment.add',
                title=f'变更工单 {pk} 上传附件',
                summary=str(payload.get('file_name') or ''),
                resource_type='netops_change_order', resource_id=pk,
            )
            return Response(payload, status=201)
        return Response({'items': _run(collaboration.list_attachments, pk, user)})

    @action(
        detail=True, methods=['get', 'delete'],
        url_path=r'attachments/(?P<attachment_id>[^/.]+)',
    )
    def attachment_detail(self, request, pk=None, attachment_id=None):
        user = self.netops_user()
        if request.method == 'DELETE':
            payload = _run(
                collaboration.delete_attachment, pk, attachment_id, user,
            )
            mirror_event(
                request=request, action='change_order.attachment.delete',
                title=f'变更工单 {pk} 删除附件',
                resource_type='netops_change_order', resource_id=pk,
            )
            del payload
            return Response(status=204)
        path, file_name = _run(
            collaboration.get_attachment_file, pk, attachment_id, user,
        )
        return FileResponse(
            open(path, 'rb'), as_attachment=True, filename=file_name,
        )

    @action(
        detail=True, methods=['get'],
        url_path=r'attachments/(?P<attachment_id>[^/.]+)/preview',
    )
    def attachment_preview(self, request, pk=None, attachment_id=None):
        path, file_name, content_type = _run(
            collaboration.get_attachment_preview,
            pk, attachment_id, self.netops_user(),
        )
        response = FileResponse(
            open(path, 'rb'),
            as_attachment=False,
            filename=file_name,
            content_type=content_type,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = 'sandbox'
        response['Cache-Control'] = 'private, no-store'
        return response

    @action(detail=True, methods=['get', 'post'], url_path='comments')
    def comments(self, request, pk=None):
        user = self.netops_user()
        if request.method == 'POST':
            payload = _run(
                collaboration.add_comment, pk, request.data or {}, user,
            )
            mirror_event(
                request=request, action='change_order.comment.add',
                title=f'变更工单 {pk} 添加意见',
                resource_type='netops_change_order', resource_id=pk,
            )
            return Response(payload, status=201)
        return Response({'items': _run(collaboration.list_comments, pk, user)})

    @action(detail=True, methods=['post'], url_path='result-review')
    def result_review(self, request, pk=None):
        payload = _run(
            collaboration.result_review, pk, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request, action='change_order.result_review',
            title=f'变更工单 {_label(payload, "order_number") or pk} 实施复核',
            summary=_label(payload, 'result_summary'),
            resource_type='netops_change_order', resource_id=pk,
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='reminders')
    def reminders(self, request):
        return Response(_run(collaboration.reminders, self.netops_user()))

    @action(detail=False, methods=['post'], url_path='bulk-transition')
    def bulk_transition(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            collaboration.bulk_transition,
            data.get('ids'), data.get('status'), self.netops_user(),
        )
        mirror_event(
            request=request, action='change_order.bulk_transition',
            title='批量流转变更工单',
            summary=f"成功 {payload['succeeded']} 条，失败 {payload['failed']} 条",
            resource_type='netops_change_order',
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='export')
    def export(self, request):
        rows, total, truncated = _run(
            collaboration.export_plan, request.query_params, self.netops_user(),
        )

        def stream():
            yield '\ufeff' + collaboration.export_csv_header()
            for row in rows:
                yield collaboration.export_csv_row(row)

        response = StreamingHttpResponse(
            stream(), content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = (
            'attachment; filename="netops-change-orders.csv"'
        )
        response['Cache-Control'] = 'no-store'
        response['X-Netops-Export-Rows'] = str(
            min(total, collaboration.MAX_EXPORT_ROWS)
        )
        response['X-Netops-Export-Truncated'] = '1' if truncated else '0'
        return response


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