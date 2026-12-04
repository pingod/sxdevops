"""AI 提供商目录与运行配置接口。

分页浏览引擎 ``ai_provider`` 的启用、健康与数据区域信息；提供非敏感运行
配置更新。所有响应都不返回地址、代理或密钥，也不触达提供商。
"""
from __future__ import annotations

from rest_framework.response import Response

from netops.core.audit import mirror_event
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


class AiProviderHealthView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request, provider_id):
        with engine_connection() as conn:
            payload = _call(provider_ops.provider_health, conn, provider_id)
        return Response(payload)


class AiProviderDeletePreviewView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def get(self, request, provider_id):
        with engine_connection() as conn:
            payload = _call(provider_ops.delete_preview, conn, provider_id)
        return Response(payload)


class AiProviderUpdateView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)
    required_write_permissions = ('aiops.config.manage',)

    def get(self, request, provider_id):
        with engine_connection() as conn:
            payload = _call(provider_ops.get_provider, conn, provider_id)
        return Response(payload)

    def _update(self, request, provider_id):
        with engine_connection() as conn:
            payload = _call(
                provider_ops.update_provider, conn, provider_id, request.data or {},
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.provider.update',
            title=f'更新 AI 提供商配置 {payload.get("name") or provider_id}',
            summary=', '.join(payload.get('updated_fields') or []),
            resource_type='aiops_provider',
            resource_id=str(payload.get('id') or provider_id),
            metadata={'fields': payload.get('updated_fields') or []},
        )
        return Response(payload)

    def put(self, request, provider_id):
        return self._update(request, provider_id)

    def patch(self, request, provider_id):
        return self._update(request, provider_id)
