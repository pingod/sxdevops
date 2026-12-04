"""AI 提供商目录接口。

只读分页浏览引擎 ``ai_provider`` 的启用、健康与数据区域信息，供模型目录
筛选与新增模型时选择提供商；不触达提供商，也不返回地址、代理或密钥。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import provider_ops


def _call(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiProviderListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(
                provider_ops.list_providers, conn, request.query_params,
            )
        return Response(payload)


class AiProviderKeyHistoryView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def get(self, request, provider_id):
        with engine_connection() as conn:
            payload = _call(provider_ops.key_history, conn, provider_id)
        return Response(payload)
