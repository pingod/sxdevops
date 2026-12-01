"""Wave 8 运行报表接口：大盘、导出与订阅。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import custom_reports, exports, services, subscriptions


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class ReportsViewSet(NetopsServiceViewSet):
    netops_module = 'reporting'
    rbac_permissions = {
        'list': 'netops.report.view',
        'dashboard': 'netops.report.view',
        'export': 'netops.report.view',
    }

    def _dashboard(self, request):
        time_range = (
            request.query_params.get('range')
            or request.query_params.get('time_range')
            or '7d'
        )
        return Response(_run(services.get_reports_dashboard, time_range))

    def list(self, request):
        return self._dashboard(request)

    @action(detail=False, methods=['get'])
    def dashboard(self, request):
        return self._dashboard(request)

    @action(detail=False, methods=['get'])
    def export(self, request):
        time_range = request.query_params.get('range') or '7d'
        fmt = request.query_params.get('format') or 'csv'
        payload = _run(exports.build_export, time_range, fmt)
        response = HttpResponse(payload['content'], content_type=payload['content_type'])
        response['Content-Disposition'] = f'attachment; filename="{payload["filename"]}"'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class CustomReportViewSet(NetopsServiceViewSet):
    """自定义报表：数据集目录、定义 CRUD、运行取数与导出。"""

    netops_module = 'reporting'
    rbac_permissions = {
        'list': 'netops.report.view',
        'retrieve': 'netops.report.view',
        'datasets': 'netops.report.view',
        'run': 'netops.report.view',
        'export': 'netops.report.view',
        'create': 'netops.report.manage',
        'update': 'netops.report.manage',
        'partial_update': 'netops.report.manage',
        'destroy': 'netops.report.manage',
    }

    def list(self, request):
        return Response(_run(custom_reports.list_definitions))

    def retrieve(self, request, pk=None):
        return Response(_run(custom_reports.get_definition, pk))

    def create(self, request):
        payload = _run(
            custom_reports.create_definition,
            request.data or {},
            owner_id=request.user.get_username(),
        )
        mirror_event(
            request=request,
            action='report.custom.create',
            title=f'新建自定义报表 {payload.get("name")}',
            summary=f'数据集 {payload.get("dataset_label")} / {len(payload.get("columns") or [])} 列',
            severity='info',
            resource_type='netops_custom_report',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=http_status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(custom_reports.update_definition, pk, request.data or {})
        mirror_event(
            request=request,
            action='report.custom.update',
            title=f'更新自定义报表 {payload.get("name")}',
            summary=f'数据集 {payload.get("dataset_label")}',
            severity='info',
            resource_type='netops_custom_report',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(custom_reports.delete_definition, pk)
        mirror_event(
            request=request,
            action='report.custom.delete',
            title='删除自定义报表',
            summary=str(pk),
            severity='warning',
            resource_type='netops_custom_report',
            resource_id=str(pk),
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def datasets(self, request):
        return Response(_run(custom_reports.catalog))

    @action(detail=True, methods=['post'])
    def run(self, request):
        payload = _run(custom_reports.run_definition, pk)
        mirror_event(
            request=request,
            action='report.custom.run',
            title=f'运行自定义报表 {payload["definition"].get("name")}',
            summary=f'{payload.get("total", 0)} 行'
                    f'{"（已截断）" if payload.get("truncated") else ""}',
            severity='info',
            resource_type='netops_custom_report',
            resource_id=str(pk),
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def export(self, request, pk=None):
        fmt = request.query_params.get('format') or 'csv'
        payload = _run(custom_reports.export_definition, pk, fmt)
        response = HttpResponse(payload['content'], content_type=payload['content_type'])
        response['Content-Disposition'] = f'attachment; filename="{payload["filename"]}"'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class ReportSubscriptionViewSet(NetopsServiceViewSet):
    netops_module = 'reporting'
    rbac_permissions = {
        'list': 'netops.report.view',
        'retrieve': 'netops.report.view',
        'runs': 'netops.report.view',
        'recipients': 'netops.report.view',
        'create': 'netops.report.manage',
        'update': 'netops.report.manage',
        'partial_update': 'netops.report.manage',
        'destroy': 'netops.report.manage',
        'run': 'netops.report.manage',
        'retry': 'netops.report.manage',
    }

    def list(self, request):
        return Response(_run(subscriptions.list_subscriptions))

    def retrieve(self, request, pk=None):
        return Response(_run(subscriptions.get_subscription, pk))

    def create(self, request):
        payload = _run(subscriptions.create_subscription, request.user, request.data or {})
        mirror_event(
            request=request,
            action='report.subscription.create',
            title=f'创建报表订阅 {payload.get("name") or payload.get("id")}',
            resource_type='netops_report_subscription',
            resource_id=payload.get('id') or '',
            resource_name=payload.get('name') or '',
        )
        return Response(payload, status=http_status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        payload = _run(subscriptions.update_subscription, pk, request.data or {})
        mirror_event(
            request=request,
            action='report.subscription.update',
            title=f'更新报表订阅 {payload.get("name") or pk}',
            resource_type='netops_report_subscription',
            resource_id=payload.get('id') or str(pk),
            resource_name=payload.get('name') or '',
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(subscriptions.delete_subscription, pk)
        mirror_event(
            request=request,
            action='report.subscription.delete',
            title=f'删除报表订阅 {payload.get("name") or pk}',
            resource_type='netops_report_subscription',
            resource_id=payload.get('id') or str(pk),
            resource_name=payload.get('name') or '',
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def runs(self, request, pk=None):
        params = request.query_params
        return Response(_run(
            subscriptions.list_runs,
            pk,
            page=params.get('page') or 1,
            page_size=params.get('page_size') or 20,
        ))

    @action(detail=True, methods=['post'])
    def run(self, request, pk=None):
        payload = _run(subscriptions.run_now, pk, request.user)
        mirror_event(
            request=request,
            action='report.subscription.run',
            title=f'立即执行报表订阅 {pk}',
            resource_type='netops_report_subscription',
            resource_id=str(pk),
            metadata={'status': payload.get('status'), 'error': payload.get('error') or ''},
        )
        return Response(payload)

    @action(
        detail=True,
        methods=['post'],
        url_path=r'runs/(?P<run_id>[^/.]+)/retry',
    )
    def retry(self, request, pk=None, run_id=None):
        payload = _run(subscriptions.retry_run, pk, run_id)
        mirror_event(
            request=request,
            action='report.subscription.retry',
            title=f'重试报表订阅执行 {run_id}',
            resource_type='netops_report_subscription_run',
            resource_id=str(run_id),
            resource_name=payload.get('subscription_name') or '',
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def recipients(self, request):
        params = request.query_params
        return Response(_run(
            subscriptions.list_recipient_options,
            params.get('q') or params.get('search') or '',
            params.get('limit') or 50,
        ))
