"""Wave 8 运行报表接口。"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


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