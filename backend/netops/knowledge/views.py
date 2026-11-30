"""知识库、目录与文档治理接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import assistant, catalog, services, sources


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _summary_text(payload, *keys):
    payload = payload if isinstance(payload, dict) else {}
    for key in keys:
        value = payload.get(key)
        if value:
            return str(value)
    return ''


class KnowledgeOverviewViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {'stats': 'netops.knowledge.view'}

    @action(detail=False, methods=['get'])
    def stats(self, request):
        return Response(_run(services.get_stats))


class KnowledgeBaseViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
    }

    def list(self, request):
        payload = _run(services.list_bases)
        return Response({'items': payload, 'total': len(payload)})

    def create(self, request):
        payload = _run(services.create_base, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.base.create',
            title=f'创建知识库 {_summary_text(payload, "name", "id")}',
            summary=_summary_text(payload, 'description'),
            resource_type='netops_knowledge_base',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=201)


class KnowledgeDirectoryViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(_run(services.list_directories, self.netops_user()))

    def create(self, request):
        payload = _run(
            services.create_directory, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.directory.create',
            title=f'创建知识目录 {_summary_text(payload, "name", "id")}',
            summary=_summary_text(payload, 'path'),
            resource_type='netops_knowledge_directory',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            services.rename_directory, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.directory.rename',
            title=f'重命名知识目录 {pk}',
            summary=_summary_text(payload, 'path'),
            resource_type='netops_knowledge_directory',
            resource_id=pk,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_directory, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.directory.delete',
            title=f'删除知识目录 {pk}',
            summary='目录子树已删除，文档保留',
            resource_type='netops_knowledge_directory',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeSourceViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
        'validate': 'netops.knowledge.manage',
        'enable': 'netops.knowledge.manage',
        'disable': 'netops.knowledge.manage',
    }

    def list(self, request):
        payload = _run(
            sources.list_sources, request.query_params, self.netops_user()
        )
        return Response({'items': payload, 'total': len(payload)})

    def retrieve(self, request, pk=None):
        return Response(_run(sources.get_source, pk, self.netops_user()))

    def create(self, request):
        payload = _run(sources.create_source, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.source.create',
            title=f'创建知识来源 {_summary_text(payload, "name", "canonical_url", "id")}',
            summary=_summary_text(payload, 'canonical_url'),
            resource_type='netops_knowledge_source',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            sources.update_source, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.source.update',
            title=f'更新知识来源 {pk}',
            summary=_summary_text(payload, 'canonical_url'),
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(sources.delete_source, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.source.delete',
            title=f'停用知识来源 {pk}',
            summary='来源被停用，文档保留',
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='validate')
    def validate(self, request, pk=None):
        payload = _run(sources.validate_source, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.source.validate',
            title=f'校验知识来源 {pk}',
            summary='通过' if payload.get('valid') else '未通过',
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='enable')
    def enable(self, request, pk=None):
        payload = _run(sources.enable_source, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.source.enable',
            title=f'启用知识来源 {pk}',
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='disable')
    def disable(self, request, pk=None):
        payload = _run(
            sources.disable_source, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.source.disable',
            title=f'停用知识来源 {pk}',
            summary=_summary_text(request.data or {}, 'reason'),
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeCatalogViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'aliases': 'netops.knowledge.view',
        'resolve': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(
            _run(catalog.list_catalog, request.query_params, self.netops_user())
        )

    def create(self, request):
        payload = _run(
            catalog.create_custom_model, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.catalog.create',
            title=f'新增产品型号 {_summary_text(payload, "display_name", "model_code", "product_model_id")}',
            resource_type='netops_knowledge_catalog_model',
            resource_id=str(payload.get('product_model_id') or ''),
            resource_name=_summary_text(payload, 'display_name', 'model_code'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            catalog.update_custom_model, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.catalog.update',
            title=f'更新产品型号 {_summary_text(payload, "display_name", "model_code", "product_model_id")}',
            resource_type='netops_knowledge_catalog_model',
            resource_id=str(payload.get('product_model_id') or pk or ''),
            resource_name=_summary_text(payload, 'display_name', 'model_code'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(
            catalog.delete_custom_model, pk, request.query_params, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.catalog.delete',
            title=f'归档产品型号 {_summary_text(payload, "display_name", "model_code", "product_model_id")}',
            resource_type='netops_knowledge_catalog_model',
            resource_id=str(payload.get('product_model_id') or pk or ''),
            resource_name=_summary_text(payload, 'display_name', 'model_code'),
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='aliases')
    def aliases(self, request):
        return Response(
            _run(catalog.list_aliases, request.query_params, self.netops_user())
        )

    @action(detail=False, methods=['get'], url_path='resolve')
    def resolve(self, request):
        return Response(
            _run(catalog.resolve_alias, request.query_params, self.netops_user())
        )


class KnowledgeConversationViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(
            _run(assistant.list_conversations, request.query_params, self.netops_user())
        )

    def retrieve(self, request, pk=None):
        return Response(
            _run(assistant.get_conversation, pk, self.netops_user())
        )

    def create(self, request):
        payload = _run(
            assistant.create_conversation, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.assistant.conversation.create',
            title=f'创建 AI 对话 {_summary_text(payload, "title", "id")}',
            resource_type='netops_knowledge_conversation',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            assistant.rename_conversation, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.assistant.conversation.rename',
            title=f'重命名 AI 对话 {pk}',
            resource_type='netops_knowledge_conversation',
            resource_id=pk,
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        data = request.data or {}
        if 'archived' in data:
            payload = _run(
                assistant.archive_conversation, pk, data, self.netops_user()
            )
        else:
            payload = _run(
                assistant.rename_conversation, pk, data, self.netops_user()
            )
        return Response(payload)

    def destroy(self, request, pk=None):
        payload = _run(assistant.delete_conversation, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.assistant.conversation.delete',
            title=f'删除 AI 对话 {pk}',
            resource_type='netops_knowledge_conversation',
            resource_id=pk,
        )
        return Response({'deleted': bool(payload)})


class KnowledgeAssistantViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {'chat': 'netops.knowledge.manage'}

    @action(detail=False, methods=['post'], url_path='chat')
    def chat(self, request):
        payload = _run(assistant.chat, request.data or {}, self.netops_user())
        return Response(payload)


class KnowledgeReindexJobViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {'retrieve': 'netops.knowledge.view'}

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_reindex_job, pk))


class KnowledgeDocumentViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'impact': 'netops.knowledge.view',
        'actions': 'netops.knowledge.manage',
        'batch_delete': 'netops.knowledge.manage',
        'export': 'netops.knowledge.manage',
        'import_bundle': 'netops.knowledge.manage',
        'reindex': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(_run(services.list_documents, request.query_params))

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_document, pk))

    @action(detail=False, methods=['post'], url_path='import', url_name='import')
    def import_bundle(self, request):
        payload = _run(
            services.import_bundle,
            request.FILES.get('file'),
            self.netops_user(),
            request.data.get('knowledge_base_id'),
        )
        mirror_event(
            request=request,
            action='knowledge.document.import',
            title=f'导入知识文档 {payload.get("document_count", 0)} 个',
            summary=f'来源 {payload.get("schema_version", "-")}，官方声明已降级为用户文档',
            resource_type='netops_knowledge_document',
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='reindex')
    def reindex(self, request, pk=None):
        payload = _run(
            services.create_reindex_job, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.document.reindex',
            title=f'知识文档 {pk} 启动 {payload.get("operation") or "reindex"}',
            summary=f'任务 {payload.get("id") or ""}，共 {payload.get("total", 0)} 篇',
            resource_type='netops_knowledge_document',
            resource_id=pk,
        )
        return Response(payload, status=202)

    @action(detail=False, methods=['get'], url_path='export')
    def export(self, request):
        payload = _run(services.export_documents, request.query_params)
        document_count = int(payload.get('document_count') or 0)
        mirror_event(
            request=request,
            action='knowledge.document.export',
            title=f'导出知识文档 {document_count} 个',
            summary=f'包体 {int(payload.get("content_bytes") or 0)} 字节，不含向量与 ACL',
            resource_type='netops_knowledge_document',
        )
        response = HttpResponse(payload.get('content') or b'', content_type='application/zip')
        response['Content-Disposition'] = f'attachment; filename="{payload.get("filename") or "knowledge-export.zip"}"'
        response['Content-Length'] = str(len(payload.get('content') or b''))
        response['X-Knowledge-Export-Documents'] = str(document_count)
        response['X-Knowledge-Export-Content-Bytes'] = str(int(payload.get('content_bytes') or 0))
        response['X-Knowledge-Export-Embeddings'] = 'false'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['get'], url_path='impact')
    def impact(self, request, pk=None):
        return Response(_run(services.document_impact, pk))

    @action(detail=True, methods=['post'], url_path='actions')
    def actions(self, request, pk=None):
        payload = _run(
            services.document_action, pk, request.data or {}, self.netops_user()
        )
        action_name = str((request.data or {}).get('action') or '').strip().lower()
        mirror_event(
            request=request,
            action=f'knowledge.document.{action_name or "action"}',
            title=f'知识文档 {pk} 执行 {action_name}',
            summary=_summary_text(payload, 'name', 'document_id'),
            resource_type='netops_knowledge_document',
            resource_id=pk,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='batch-delete')
    def batch_delete(self, request):
        payload = _run(
            services.batch_delete, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.document.batch_delete',
            title=f'批量删除知识文档 {payload.get("deleted_count", 0)} 个',
            summary=f'请求 {payload.get("requested", 0)} 个',
            resource_type='netops_knowledge_document',
        )
        return Response(payload)