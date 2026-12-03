"""设备健康总览、历史与趋势的只读视图。"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import device_health_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class DeviceHealthOverviewView(NetopsAPIView):
    """设备健康总览：状态分布、平均分、可用性、采集异常与 Top 风险设备。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                device_health_ops.overview, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class DeviceHealthHistoryView(NetopsAPIView):
    """设备健康历史序列与告警/MTTR 汇总。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                device_health_ops.history, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class DeviceHealthDetailView(NetopsAPIView):
    """单设备健康详情与最近未恢复告警。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request, device_id):
        with engine_connection() as conn:
            payload = _run(
                device_health_ops.detail, conn, self.netops_user(), device_id,
            )
        return Response(payload)


class DeviceHealthTrendView(NetopsAPIView):
    """单设备健康趋势序列。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request, device_id):
        with engine_connection() as conn:
            payload = _run(
                device_health_ops.trend, conn, self.netops_user(), device_id,
                request.query_params,
            )
        return Response(payload)


class DeviceTrendView(NetopsAPIView):
    """单设备流量趋势序列（对齐上游 device trend 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request, device_id):
        from . import device_trend_ops

        with engine_connection() as conn:
            payload = _run(
                device_trend_ops.trend, conn, self.netops_user(), device_id,
                request.query_params,
            )
        return Response(payload)


class HealthDevicesView(NetopsAPIView):
    """监控指标下钻设备集（对齐上游 health-devices 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        from . import health_devices_ops

        with engine_connection() as conn:
            payload = _run(
                health_devices_ops.health_devices, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class DeviceRealtimeView(NetopsAPIView):
    """单设备实时流量与硬件状态（对齐上游 realtime 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request, device_id):
        from . import device_realtime_ops

        with engine_connection() as conn:
            payload = _run(
                device_realtime_ops.realtime, conn, self.netops_user(), device_id,
                request.query_params,
            )
        return Response(payload)
