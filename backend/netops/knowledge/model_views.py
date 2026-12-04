"""AI 模型目录接口。

只读浏览引擎 ``ai_model`` 中已配置的模型；不写库、不触达模型或提供商，
响应不含提供商地址、密钥或租户标识。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import model_catalog_ops, semantic_embedding_ops


def _call(function, *args):
    try:
        return function(*args)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class AiModelListView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.list_models,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)


class AiModelDeletePreviewView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def get(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(model_catalog_ops.delete_preview, conn, model_id)
        return Response(payload)


class AiSemanticEmbeddingStatusView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(semantic_embedding_ops.embedding_status, conn)
        return Response(payload)
