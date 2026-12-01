"""网络运维审计事件接口。

引擎审计表 ``nexora.audit_events`` 记录配置备份、Playbook、PAM、IPAM 等
内部动作；这里提供只读的分页检索、详情、统计、筛选选项与 CSV 导出，
不修改审计数据。
"""
from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from . import audit_ops
from .db import engine_connection
from .views import NetopsServiceViewSet, translate_engine_exception

FILTER_KEYS = ('category', 'severity', 'status', 'time_range', 'search')


class NetopsAuditEventViewSet(NetopsServiceViewSet):
    """审计事件只读接口。"""

    netops_module = 'core'
    rbac_permissions = {
        'list': 'netops.audit.view',
        'retrieve': 'netops.audit.view',
        'summary': 'netops.audit.view',
        'options': 'netops.audit.view',
        'export': 'netops.audit.view',
    }

    def _filters(self, request):
        try:
            return audit_ops.normalize_filters(request.query_params)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def _with_connection(self, function):
        try:
            with engine_connection() as conn:
                return function(conn)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc

    def list(self, request):
        filters = self._filters(request)
        data = self.call_service(
            'audit_service',
            'list_audit_events',
            category=filters['category'],
            severity=filters['severity'],
            status=filters['status'],
            time_range=filters['time_range'],
            search=filters['search'],
            page=filters['page'],
            page_size=filters['page_size'],
        )
        return Response(data)

    def retrieve(self, request, pk=None):
        item = self.call_service('audit_service', 'get_audit_event', pk)
        if not item:
            raise NotFound('审计事件不存在。')
        return Response(item)

    @action(detail=False, methods=['get'], url_path='summary')
    def summary(self, request):
        return Response(self._with_connection(audit_ops.summarize))

    @action(detail=False, methods=['get'], url_path='options')
    def options(self, request):
        return Response(self._with_connection(audit_ops.list_options))

    @action(detail=False, methods=['get'], url_path='export')
    def export(self, request):
        filters = self._filters(request)
        base = {key: filters[key] for key in FILTER_KEYS}
        items = []
        total = 0
        page = 1
        while len(items) < audit_ops.MAX_EXPORT_ROWS:
            data = self.call_service(
                'audit_service',
                'list_audit_events',
                **base,
                page=page,
                page_size=audit_ops.EXPORT_PAGE_SIZE,
            )
            batch = list(data.get('items') or [])
            total = int(data.get('total') or 0)
            items.extend(batch)
            if not batch or len(items) >= total:
                break
            page += 1
        items = items[:audit_ops.MAX_EXPORT_ROWS]
        content = '\ufeff' + audit_ops.export_csv(items)
        response = HttpResponse(
            content.encode('utf-8'), content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="netops-audit-events.csv"'
        response['X-Total-Count'] = str(total)
        response['X-Export-Limit'] = str(audit_ops.MAX_EXPORT_ROWS)
        return response