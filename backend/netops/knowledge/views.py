"""知识库、目录与文档治理接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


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