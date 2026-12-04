"""AI 运行时指标接口。

只读引擎进程内的低基数计数与队列水位，不写库、不触达模型或提供商；
响应不含提示词、请求体、提供商地址或凭据。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.views import NetopsAPIView, translate_engine_exception

from . import metrics_ops


class AiRuntimeMetricsView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request):
        try:
            payload = metrics_ops.snapshot()
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)
