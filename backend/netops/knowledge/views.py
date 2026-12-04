"""知识库、目录与文档治理接口。"""
from __future__ import annotations

from django.http import HttpResponse, StreamingHttpResponse
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import (
    ai_config,
    assistant,
    catalog,
    catalog_versions,
    collections,
    diagnostics,
    document_lifecycle_ops,
    ingestion,
    official_source_ops,
    services,
    source_collect_ops,
    sources,
    traces,
    uat,
)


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


def _require_manage(request):
    """版本登记等写操作要求知识库管理权限（RBAC 之外的二次确认）。"""
    from rest_framework.exceptions import PermissionDenied

    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.knowledge.manage']):
        raise PermissionDenied('没有管理知识来源版本的权限。')


class KnowledgeOverviewViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'stats': 'netops.knowledge.view',
        'options': 'netops.knowledge.view',
    }

    @action(detail=False, methods=['get'])
    def stats(self, request):
        return Response(_run(services.get_stats))

    @action(detail=False, methods=['get'])
    def options(self, request):
        return Response(_run(services.list_asset_options))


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
        'versions': 'netops.knowledge.view',
        'fetch': 'netops.knowledge.manage',
        'refresh_observations': 'netops.knowledge.view',
        'refresh_status': 'netops.knowledge.view',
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

    @action(detail=True, methods=['get', 'post'], url_path='versions')
    def versions(self, request, pk=None):
        if request.method == 'GET':
            payload = _run(
                sources.list_versions, pk, request.query_params, self.netops_user()
            )
            return Response(payload)
        _require_manage(request)
        payload = _run(
            source_collect_ops.register_version, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.source.version.register',
            title=f'登记知识来源版本 {pk}',
            summary=(
                f'版本 {payload.get("id") or ""}，'
                f'{"内容未变化（幂等重放）" if payload.get("deduplicated") else "新版本"}'
            ),
            resource_type='netops_knowledge_source_version',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'content_hash'),
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='fetch')
    def fetch(self, request, pk=None):
        payload = _run(
            source_collect_ops.collect_source, pk, request.data or {}, self.netops_user()
        )
        refresh = payload.get('refresh') or {}
        version = payload.get('version') or {}
        mirror_event(
            request=request,
            action='knowledge.source.fetch',
            title=f'抓取知识来源 {pk}',
            summary=(
                f'结果 {refresh.get("outcome") or "-"}'
                f'，版本 {version.get("id") or "-"}'
            ),
            resource_type='netops_knowledge_source',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='refresh-observations')
    def refresh_observations(self, request, pk=None):
        payload = _run(
            sources.list_refresh_observations,
            pk,
            request.query_params,
            self.netops_user(),
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='refresh-status')
    def refresh_status(self, request, pk=None):
        return Response(_run(sources.refresh_status, pk, self.netops_user()))


class KnowledgeIngestionJobViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'errors': 'netops.knowledge.view',
        'cancel': 'netops.knowledge.manage',
        'retry': 'netops.knowledge.manage',
    }
    lookup_value_regex = '[^/]+'

    def list(self, request):
        return Response(_run(ingestion.list_jobs, request.query_params, self.netops_user()))

    def retrieve(self, request, pk=None):
        return Response(_run(ingestion.get_job, pk, self.netops_user()))

    @action(detail=True, methods=['get'], url_path='errors')
    def errors(self, request, pk=None):
        return Response(_run(ingestion.list_errors, pk, self.netops_user()))

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        payload = _run(ingestion.cancel_job, pk, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.ingestion.cancel',
            title=f'取消导入作业 {pk}',
            summary=_summary_text(request.data or {}, 'reason') or '已提交取消请求',
            resource_type='netops_knowledge_ingestion_job',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='retry')
    def retry(self, request, pk=None):
        payload = _run(ingestion.retry_job, pk, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.ingestion.retry',
            title=f'重试导入作业 {pk}',
            summary=f'新作业 {payload.get("id") or ""}',
            resource_type='netops_knowledge_ingestion_job',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeIngestionImportViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'enterprise_sop': 'netops.knowledge.manage',
        'official_file': 'netops.knowledge.manage',
        'official_url': 'netops.knowledge.manage',
        'official_source_suggestions': 'netops.knowledge.view',
        'official_source_suggestion_review': 'netops.knowledge.manage',
        'official_seed_batch': 'netops.knowledge.manage',
        'official_site_alerts': 'netops.knowledge.view',
    }

    @action(detail=False, methods=['post'], url_path='enterprise-sop', url_name='enterprise-sop')
    def enterprise_sop(self, request):
        payload = _run(
            ingestion.import_enterprise_sop,
            request.FILES.get('file'),
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.ingestion.enterprise_sop',
            title=f'导入企业 SOP {_summary_text(request.data or {}, "title") or "-"}',
            summary=f'作业 {payload.get("job", {}).get("id") or ""}，分类 INTERNAL',
            resource_type='netops_knowledge_ingestion_job',
            resource_id=str(payload.get('job', {}).get('id') or ''),
            resource_name=_summary_text(request.data or {}, 'title'),
        )
        return Response(payload, status=202 if payload.get('continuation_required') else 200)

    @action(detail=False, methods=['post'], url_path='official-file', url_name='official-file')
    def official_file(self, request):
        payload = _run(
            ingestion.import_official_file,
            request.FILES.get('file'),
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.ingestion.official_file',
            title=f'导入本地官方文件 {_summary_text(request.data or {}, "name") or "-"}',
            summary=f'作业 {payload.get("job", {}).get("id") or ""}',
            resource_type='netops_knowledge_ingestion_job',
            resource_id=str(payload.get('job', {}).get('id') or ''),
            resource_name=_summary_text(request.data or {}, 'name'),
        )
        return Response(payload, status=202 if payload.get('continuation_required') else 200)

    @action(
        detail=False,
        methods=['post'],
        url_path='official-url',
        url_name='official-url',
    )
    def official_url(self, request):
        payload = _run(
            ingestion.import_official_url, request.data or {}, self.netops_user()
        )
        job = payload.get('job') or {}
        source = payload.get('source') or {}
        publication = payload.get('publication') or {}
        mirror_event(
            request=request,
            action='knowledge.ingestion.official_url',
            title=f'导入官方 URL {_summary_text(source, "canonical_url") or "-"}',
            summary=(
                f'作业 {job.get("id") or ""}，'
                f'{"已发布" if payload.get("published") else "仅登记版本"}'
                + (f'，分块 {publication.get("chunk_count") or 0}' if payload.get('published') else '')
            ),
            resource_type='netops_knowledge_ingestion_job',
            resource_id=str(job.get('id') or ''),
            resource_name=_summary_text(source, 'name', 'canonical_url'),
            result='success' if payload.get('success') else 'failure',
            severity='info' if payload.get('success') else 'warning',
        )
        if not payload.get('success'):
            return Response(payload, status=502)
        return Response(
            payload, status=202 if payload.get('continuation_required') else 200
        )

    @action(
        detail=False,
        methods=['get'],
        url_path='official-source-suggestions',
        url_name='official-source-suggestions',
    )
    def official_source_suggestions(self, request):
        return Response(
            _run(official_source_ops.list_suggestions, request.query_params, self.netops_user())
        )

    @action(
        detail=False,
        methods=['post'],
        url_path=r'official-source-suggestions/(?P<suggestion_id>[^/]+)/review',
        url_name='official-source-suggestion-review',
    )
    def official_source_suggestion_review(self, request, suggestion_id=None):
        payload = _run(
            official_source_ops.review_suggestion,
            suggestion_id,
            request.data or {},
            self.netops_user(),
        )
        decision = str((request.data or {}).get('decision') or '').strip().lower()
        mirror_event(
            request=request,
            action='knowledge.ingestion.official_suggestion_review',
            title=f'复核官方来源建议 {suggestion_id}',
            summary='通过并导入' if decision == 'approve' else '驳回',
            resource_type='netops_knowledge_official_suggestion',
            resource_id=str(suggestion_id or ''),
            resource_name=_summary_text(payload, 'vendor', 'product_model', 'suggested_url'),
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['post'],
        url_path='official-seed-batch',
        url_name='official-seed-batch',
    )
    def official_seed_batch(self, request):
        payload = _run(
            official_source_ops.submit_seed_batch, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.ingestion.official_seed_batch',
            title=f'批量采集官方 Seed {payload.get("batch_id") or ""}',
            summary=(
                f'共 {payload.get("item_count") or 0} 条，成功 {payload.get("succeeded_count") or 0} 条，'
                f'失败 {payload.get("failed_count") or 0} 条'
            ),
            resource_type='netops_knowledge_official_seed_batch',
            resource_id=str(payload.get('batch_id') or ''),
        )
        return Response(payload, status=202)

    @action(
        detail=False,
        methods=['get'],
        url_path='official-site-alerts',
        url_name='official-site-alerts',
    )
    def official_site_alerts(self, request):
        return Response(
            _run(official_source_ops.list_site_alerts, request.query_params, self.netops_user())
        )


class KnowledgeCatalogViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'aliases': 'netops.knowledge.view',
        'resolve': 'netops.knowledge.view',
        'versions': 'netops.knowledge.view',
        'version_preview': 'netops.knowledge.view',
        'version_import': 'netops.knowledge.manage',
        'version_rollback': 'netops.knowledge.manage',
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

    def _version_writer(self, request):
        def writer(operation, details):
            details = details if isinstance(details, dict) else {}
            event = mirror_event(
                request=request,
                action=f'knowledge.catalog.version.{operation}',
                title=f'目录版本 {operation} {details.get("after_version_id") or ""}'.strip(),
                summary=(
                    f'{details.get("before_version_id") or "-"} → '
                    f'{details.get("after_version_id") or "-"}'
                ),
                resource_type='netops_knowledge_catalog_version',
                resource_id=str(details.get('after_version_id') or ''),
                metadata={
                    'total_changes': details.get('total_changes'),
                    'persistence_status': details.get('persistence_status'),
                },
            )
            return str(getattr(event, 'id', '') or '')

        return writer

    @action(detail=False, methods=['get'], url_path='versions')
    def versions(self, request):
        return Response(_run(catalog_versions.list_versions, self.netops_user()))

    @action(detail=False, methods=['post'], url_path='versions/preview')
    def version_preview(self, request):
        return Response(
            _run(
                catalog_versions.preview_version,
                request.data or {},
                self.netops_user(),
            )
        )

    @action(detail=False, methods=['post'], url_path='versions/import')
    def version_import(self, request):
        payload = _run(
            catalog_versions.import_version,
            request.data or {},
            self.netops_user(),
            audit_writer=self._version_writer(request),
        )
        return Response(payload, status=201)

    @action(
        detail=False, methods=['post'],
        url_path=r'versions/(?P<version_id>[^/]+)/rollback',
    )
    def version_rollback(self, request, version_id=None):
        payload = _run(
            catalog_versions.rollback_version,
            version_id,
            request.data or {},
            self.netops_user(),
            audit_writer=self._version_writer(request),
        )
        return Response(payload)


class KnowledgeCollectionViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'boundary': 'netops.knowledge.view',
        'list': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'archive': 'netops.knowledge.manage',
    }
    lookup_value_regex = '[^/]+'

    def _audit_writer(self, request):
        def writer(operation, details):
            details = details if isinstance(details, dict) else {}
            event = mirror_event(
                request=request,
                action=f'knowledge.collection.{operation}',
                title=f'自定义集合 {operation} {details.get("collection_id") or ""}'.strip(),
                summary=f'状态 {details.get("before_status") or "-"} → {details.get("after_status") or "-"}',
                resource_type='netops_knowledge_collection',
                resource_id=str(details.get('collection_id') or ''),
                metadata={
                    'collection_kind': details.get('collection_kind'),
                    'persistence_status': details.get('persistence_status'),
                },
            )
            return str(getattr(event, 'id', '') or '')

        return writer

    @action(detail=False, methods=['get'], url_path='boundary')
    def boundary(self, request):
        return Response(_run(collections.boundary))

    def list(self, request):
        payload = _run(
            collections.list_collections, request.query_params, self.netops_user()
        )
        return Response(payload)

    def create(self, request):
        payload = _run(
            collections.create_collection,
            request.data or {},
            self.netops_user(),
            audit_writer=self._audit_writer(request),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        return self.partial_update(request, pk=pk)

    def partial_update(self, request, pk=None):
        payload = _run(
            collections.update_collection,
            pk,
            request.data or {},
            self.netops_user(),
            audit_writer=self._audit_writer(request),
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='archive')
    def archive(self, request, pk=None):
        payload = _run(
            collections.archive_collection,
            pk,
            request.data or {},
            self.netops_user(),
            audit_writer=self._audit_writer(request),
        )
        return Response(payload)


class KnowledgeConversationViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
        'feedback': 'netops.knowledge.manage',
        'model': 'netops.knowledge.manage',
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

    @action(detail=True, methods=['get', 'post'], url_path='feedback')
    def feedback(self, request, pk=None):
        if request.method.upper() == 'GET':
            return Response(
                _run(assistant.list_feedback, pk, self.netops_user())
            )
        payload = _run(
            assistant.submit_feedback, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.assistant.feedback.submit',
            title=f'提交 AI 回答反馈（{payload.get("rating") or "-"}）',
            resource_type='netops_knowledge_conversation',
            resource_id=pk,
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='model')
    def model(self, request, pk=None):
        payload = _run(
            assistant.set_model, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.assistant.conversation.model',
            title=f'切换 AI 对话模型 {pk}',
            summary=f'模型 {payload.get("selected_model_id") or "默认"}',
            resource_type='netops_knowledge_conversation',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeAssistantViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'status': 'netops.knowledge.view',
        'models': 'netops.knowledge.view',
        'chat': 'netops.knowledge.manage',
        'stream': 'netops.knowledge.manage',
    }

    @action(detail=False, methods=['get'], url_path='status')
    def status(self, request):
        return Response(_run(assistant.get_status))

    @action(detail=False, methods=['get'], url_path='models')
    def models(self, request):
        return Response(_run(assistant.list_models))

    @action(detail=False, methods=['post'], url_path='chat')
    def chat(self, request):
        payload = _run(assistant.chat, request.data or {}, self.netops_user())
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='stream')
    def stream(self, request):
        payload = _run(assistant.stream_chat, request.data or {}, self.netops_user())
        response = StreamingHttpResponse(
            payload['events'], content_type='text/event-stream; charset=utf-8'
        )
        response['Cache-Control'] = 'no-cache, no-transform'
        response['X-Accel-Buffering'] = 'no'
        response['X-AI-Stream-Id'] = payload.get('stream_id') or ''
        if payload.get('conversation_id'):
            response['X-AI-Conversation-Id'] = payload['conversation_id']
        return response


class KnowledgeDiagnosticCaseViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(
            _run(diagnostics.list_cases, request.query_params, self.netops_user())
        )

    def retrieve(self, request, pk=None):
        return Response(_run(diagnostics.get_case, pk, self.netops_user()))

    def create(self, request):
        payload = _run(
            diagnostics.create_case, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.diagnostic.create',
            title=f'创建 AI 诊断案例 {_summary_text(payload, "title", "id")}',
            summary=_summary_text(payload, 'conversation_id'),
            resource_type='netops_diagnostic_case',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'title'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            diagnostics.update_case, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.diagnostic.update',
            title=f'更新 AI 诊断案例 {_summary_text(payload, "title", "id")}',
            summary=f'状态 {payload.get("status") or "-"}',
            resource_type='netops_diagnostic_case',
            resource_id=pk,
            resource_name=_summary_text(payload, 'title'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)


class KnowledgeProviderViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.manage',
        'retrieve': 'netops.knowledge.manage',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
        'security': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(
            _run(ai_config.list_providers, request.query_params, self.netops_user())
        )

    def retrieve(self, request, pk=None):
        return Response(_run(ai_config.get_provider, pk, self.netops_user()))

    def create(self, request):
        payload = _run(
            ai_config.create_provider, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.ai.provider.create',
            title=f'新增 AI Provider {_summary_text(payload, "name", "id")}',
            summary=f'类型 {payload.get("provider_type") or "-"}，默认关闭',
            resource_type='netops_ai_provider',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            ai_config.update_provider, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.ai.provider.update',
            title=f'更新 AI Provider {_summary_text(payload, "name", "id")}',
            summary=f'启用 {bool(payload.get("enabled"))}',
            resource_type='netops_ai_provider',
            resource_id=pk,
            resource_name=_summary_text(payload, 'name'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(ai_config.delete_provider, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.ai.provider.delete',
            title=f'删除 AI Provider {pk}',
            resource_type='netops_ai_provider',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get', 'put'], url_path='security')
    def security(self, request, pk=None):
        if request.method.upper() == 'GET':
            payload = _run(ai_config.get_provider, pk, self.netops_user())
            return Response(payload.get('security') or {})
        payload = _run(
            ai_config.save_security_evaluation, pk, request.data or {}, self.netops_user()
        )
        security = payload.get('security') or {}
        mirror_event(
            request=request,
            action='knowledge.ai.provider.security',
            title=f'记录 AI Provider 安全评估 {pk}',
            summary='完成' if security.get('complete') else '待补充：' + '、'.join(security.get('missing') or []),
            resource_type='netops_ai_provider',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeModelViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.manage',
        'create': 'netops.knowledge.manage',
        'update': 'netops.knowledge.manage',
        'partial_update': 'netops.knowledge.manage',
        'destroy': 'netops.knowledge.manage',
    }

    def list(self, request):
        return Response(
            _run(ai_config.list_models, request.query_params, self.netops_user())
        )

    def create(self, request):
        payload = _run(ai_config.create_model, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.ai.model.create',
            title=f'新增 AI 模型 {_summary_text(payload, "display_name", "model_code", "id")}',
            summary='默认关闭',
            resource_type='netops_ai_model',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'display_name', 'model_code'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            ai_config.update_model, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='knowledge.ai.model.update',
            title=f'更新 AI 模型 {_summary_text(payload, "display_name", "model_code", "id")}',
            summary=f'启用 {bool(payload.get("enabled"))}',
            resource_type='netops_ai_model',
            resource_id=pk,
            resource_name=_summary_text(payload, 'display_name', 'model_code'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(ai_config.delete_model, pk, self.netops_user())
        mirror_event(
            request=request,
            action='knowledge.ai.model.delete',
            title=f'删除 AI 模型 {pk}',
            resource_type='netops_ai_model',
            resource_id=pk,
        )
        return Response(payload)


class KnowledgeUatViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
        'sign': 'netops.knowledge.manage',
        'history': 'netops.knowledge.view',
    }
    lookup_value_regex = '[^/]+'

    def list(self, request):
        return Response(
            _run(uat.list_cases, request.query_params, self.netops_user())
        )

    def retrieve(self, request, pk=None):
        return Response(_run(uat.case_detail, pk, self.netops_user()))

    @action(detail=True, methods=['post'], url_path='sign')
    def sign(self, request, pk=None):
        payload = _run(
            uat.sign_case, pk, request.data or {}, self.netops_user()
        )
        item = payload.get('item') or {}
        mirror_event(
            request=request,
            action='knowledge.uat.sign',
            title=f'UAT 用例 {pk} 签署 {item.get("signoff_status") or "-"}',
            summary=_summary_text(item, 'case_id', 'suite'),
            resource_type='netops_uat_case',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='history')
    def history(self, request, pk=None):
        return Response(_run(uat.case_history, pk, self.netops_user()))


class KnowledgeRetrievalTraceViewSet(NetopsServiceViewSet):
    netops_module = 'knowledge'
    rbac_permissions = {
        'list': 'netops.knowledge.view',
        'retrieve': 'netops.knowledge.view',
    }
    lookup_value_regex = '[^/]+'

    def list(self, request):
        return Response(_run(traces.list_traces, request.query_params))

    def retrieve(self, request, pk=None):
        return Response(_run(traces.get_trace, pk))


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
        'lifecycle': 'netops.knowledge.view',
        'lifecycle_transition': 'netops.knowledge.manage',
        'versions': 'netops.knowledge.view',
        'versions_compare': 'netops.knowledge.view',
        'publish_version': 'netops.knowledge.manage',
        'supersede_version': 'netops.knowledge.manage',
        'rollback_version': 'netops.knowledge.manage',
        'actions': 'netops.knowledge.manage',
        'batch_delete': 'netops.knowledge.manage',
        'export': 'netops.knowledge.manage',
        'import_bundle': 'netops.knowledge.manage',
        'upload': 'netops.knowledge.manage',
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

    @action(detail=False, methods=['post'], url_path='upload')
    def upload(self, request):
        payload = _run(
            services.upload_document,
            request.FILES.get('file'),
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.document.upload',
            title=f'上传知识文档 {_summary_text(payload, "name")}',
            summary=f'知识库 {payload.get("knowledge_base_id") or "-"}，{payload.get("chunk_count", 0)} 个分块',
            resource_type='netops_knowledge_document',
            resource_id=str(payload.get('document_id') or ''),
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

    @action(detail=True, methods=['get'], url_path='lifecycle')
    def lifecycle(self, request, pk=None):
        """读取文档当前生命周期、当前版本与最近事件。"""
        return Response(_run(
            document_lifecycle_ops.get_lifecycle, pk, self.netops_user(),
        ))

    @action(detail=True, methods=['post'], url_path='lifecycle')
    def lifecycle_transition(self, request, pk=None):
        """执行一次生命周期状态流转（允许状态由引擎状态机裁决）。"""
        payload = _run(
            document_lifecycle_ops.transition, pk, request.data or {}, self.netops_user(),
        )
        target = str((request.data or {}).get('target_status') or '')
        mirror_event(
            request=request,
            action='knowledge.document.lifecycle',
            title=f'知识文档 {pk} 生命周期流转为 {target}',
            summary=_summary_text(payload.get('document') or {}, 'name', 'document_id'),
            resource_type='netops_knowledge_document',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='versions')
    def versions(self, request, pk=None):
        """文档修订历史（最新在前）。"""
        return Response(_run(
            document_lifecycle_ops.list_versions, pk, self.netops_user(),
        ))

    @action(detail=True, methods=['get'], url_path='versions/compare')
    def versions_compare(self, request, pk=None):
        """对比两个修订版本（哈希、解析器、字节数与正文差异行数）。"""
        return Response(_run(
            document_lifecycle_ops.compare, pk, request.query_params, self.netops_user(),
        ))

    @action(detail=True, methods=['post'], url_path=r'versions/(?P<version_id>[^/.]+)/publish')
    def publish_version(self, request, pk=None, version_id=None):
        payload = _run(
            document_lifecycle_ops.publish,
            pk, version_id, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.document.version.publish',
            title=f'知识文档 {pk} 发布版本 {version_id}',
            resource_type='netops_knowledge_document',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path=r'versions/(?P<version_id>[^/.]+)/supersede')
    def supersede_version(self, request, pk=None, version_id=None):
        payload = _run(
            document_lifecycle_ops.supersede,
            pk, version_id, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.document.version.supersede',
            title=f'知识文档 {pk} 取代版本 {version_id}',
            resource_type='netops_knowledge_document',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path=r'versions/(?P<version_id>[^/.]+)/rollback')
    def rollback_version(self, request, pk=None, version_id=None):
        payload = _run(
            document_lifecycle_ops.rollback,
            pk, version_id, request.data or {}, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='knowledge.document.version.rollback',
            title=f'知识文档 {pk} 回滚到版本 {version_id}',
            resource_type='netops_knowledge_document',
            resource_id=pk,
        )
        return Response(payload)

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