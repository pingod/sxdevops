"""监控网络设备清单与选择器搜索的只读视图。"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import network_devices_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class NetworkDevicesView(NetopsAPIView):
    """网络设备服务端分页清单（对齐上游 network-devices 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                network_devices_ops.network_devices, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class NetworkDeviceSearchView(NetopsAPIView):
    """设备选择器搜索（对齐上游 network-device-search 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                network_devices_ops.network_device_search, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class SearchDevicesView(NetopsAPIView):
    """在线设备关键词搜索（对齐上游 search-devices 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                network_devices_ops.search_devices, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)
