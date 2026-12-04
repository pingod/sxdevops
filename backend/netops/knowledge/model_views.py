"""AI 模型目录接口。

浏览引擎 ``ai_model`` 中已配置的模型与访问控制：目录、删除预检与语义嵌入
状态只读，访问控制条目的写入限定当前账号租户。不触达模型或提供商，
响应不含提供商地址、密钥或租户标识。
"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework.response import Response

from netops.core.audit import mirror_event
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
    required_write_permissions = ('aiops.config.manage',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.list_models,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)

    def post(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.create_model,
                conn, self.netops_user(), request.data or {},
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.create',
            title=f"新增 AI 模型 {payload.get('id') or ''}",
            summary=str(payload.get('model_code') or ''),
            severity='info',
            resource_type='aiops_model',
            resource_id=str(payload.get('id') or ''),
            metadata={
                'provider_id': str(payload.get('provider_id') or ''),
                'model_code': str(payload.get('model_code') or ''),
            },
        )
        return Response(payload, status=201)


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


class AiModelAccessView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def get(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.list_model_acl,
                conn, self.netops_user(), model_id,
            )
        return Response(payload)

    def post(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.set_model_acl,
                conn, self.netops_user(), model_id, request.data or {},
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.access.update',
            title=f'设置 AI 模型访问控制 {model_id}',
            summary=f"{payload.get('subject_type')}:{payload.get('subject_id')}",
            severity='info',
            resource_type='aiops_model',
            resource_id=str(payload.get('model_id') or model_id),
            metadata={
                'subject_type': payload.get('subject_type'),
                'subject_id': payload.get('subject_id'),
                'allow_access': payload.get('allow_access'),
            },
        )
        return Response(payload)

    def delete(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.delete_model_acl,
                conn, self.netops_user(), model_id, request.query_params,
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.access.delete',
            title=f'移除 AI 模型访问控制 {model_id}',
            summary=f"{payload.get('subject_type')}:{payload.get('subject_id')}",
            severity='info',
            resource_type='aiops_model',
            resource_id=str(payload.get('model_id') or model_id),
            metadata={
                'subject_type': payload.get('subject_type'),
                'subject_id': payload.get('subject_id'),
            },
        )
        return Response(payload)


class AiModelPreferenceView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.chat.view',)
    required_write_permissions = ('aiops.chat.analyze',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.get_model_preference,
                conn, self.netops_user(),
            )
        return Response(payload)

    def post(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.set_model_preference,
                conn, self.netops_user(), request.data or {},
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.preference.update',
            title=f"设置个人默认模型 {payload.get('model_id') or ''}",
            summary=str(payload.get('model_code') or ''),
            severity='info',
            resource_type='aiops_model_preference',
            resource_id=str(payload.get('model_id') or ''),
            metadata={'model_id': payload.get('model_id')},
        )
        return Response(payload)

    def delete(self, request):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.clear_model_preference,
                conn, self.netops_user(),
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.preference.clear',
            title='清除个人默认模型',
            summary=str(payload.get('model_id') or ''),
            severity='info',
            resource_type='aiops_model_preference',
            resource_id=str(payload.get('model_id') or ''),
            metadata={'model_id': payload.get('model_id')},
        )
        return Response(payload)


class AiModelUpdateView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.manage',)

    def put(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.update_model,
                conn, self.netops_user(), model_id, request.data or {},
            )
            conn.commit()
        fields = payload.get('updated_fields') or []
        mirror_event(
            request,
            action='aiops.model.update',
            title=f"更新 AI 模型 {payload.get('id') or model_id}",
            summary=','.join(fields),
            severity='info',
            resource_type='aiops_model',
            resource_id=str(payload.get('id') or model_id),
            metadata={'updated_fields': fields},
        )
        return Response(payload)

    def delete(self, request, model_id):
        with engine_connection() as conn:
            payload = _call(
                model_catalog_ops.delete_model, conn, model_id,
            )
            conn.commit()
        mirror_event(
            request,
            action='aiops.model.delete',
            title=f"删除 AI 模型 {payload.get('model_id') or model_id}",
            summary=str(payload.get('model_code') or ''),
            severity='warning',
            resource_type='aiops_model',
            resource_id=str(payload.get('model_id') or model_id),
            metadata={'model_code': payload.get('model_code') or ''},
        )
        return Response(payload)


class AiModelExportView(NetopsAPIView):
    netops_module = 'knowledge'
    required_permissions = ('aiops.config.view',)

    def get(self, request):
        with engine_connection() as conn:
            content = _call(
                model_catalog_ops.export_models,
                conn, self.netops_user(), request.query_params,
            )
        row_count = max(len(content.strip().splitlines()) - 1, 0)
        response = HttpResponse(
            ('\ufeff' + content).encode('utf-8'),
            content_type='text/csv; charset=utf-8',
        )
        response['Content-Disposition'] = 'attachment; filename="ai-models.csv"'
        response['X-Export-Limit'] = str(model_catalog_ops.MAX_PAGE_SIZE)
        response['X-Export-Rows'] = str(row_count)
        mirror_event(
            request,
            action='aiops.model.export',
            title='导出 AI 模型目录',
            summary=f'共 {row_count} 条',
            severity='info',
            resource_type='aiops_model',
            resource_id='export',
            metadata={
                'row_count': row_count,
                'provider_id': request.query_params.get('provider_id') or '',
                'model_type': request.query_params.get('model_type') or '',
            },
        )
        return response
