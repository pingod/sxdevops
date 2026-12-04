"""AI 用量总览与预算接口。

只读 ``ai_request_log`` / ``ai_usage_daily``，不写库、不触达模型或提供商；
预算取引擎配置，未配置时不做预算告警。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import usage_overview_ops


class AIUsageSummaryView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)

    def get(self, request):
        try:
            with engine_connection() as conn:
                payload = usage_overview_ops.overview(conn)
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            raise translate_engine_exception(exc) from exc
        return Response(payload)
