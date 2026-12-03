"""IPAM 当前发现终端清单接口（只读）。

对齐上游 ``GET /api/ipam/endpoints`` 与 ``GET /api/ipam/endpoints/{id}``：
返回 ARP / NDP / FDB 当前代次的终端观测、分类与登记状态。读取需要
``netops.ipam.view``；不可见或不存在统一返回 404，不泄露范围外数据。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import ipam_endpoint_ops

PERMISSION = 'netops.ipam.view'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class IpamEndpointListView(NetopsAPIView):
    """当前发现终端清单：筛选、分页与取证汇总。"""

    netops_module = 'ipam'
    required_permissions = (PERMISSION,)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                ipam_endpoint_ops.list_endpoints, conn,
                self.netops_user(), request.query_params,
            )
        return Response(payload)


class IpamEndpointDetailView(NetopsAPIView):
    """单条当前发现终端与取证行。"""

    netops_module = 'ipam'
    required_permissions = (PERMISSION,)

    def get(self, request, observation_id):
        with engine_connection() as conn:
            payload = _run(
                ipam_endpoint_ops.get_endpoint, conn,
                self.netops_user(), observation_id,
            )
        return Response(payload)
