"""对象存储状态与配置快照浏览接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import audit, migrations, services


class StorageUnavailableAPI(APIException):
    status_code = http_status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '对象存储不可用。'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except services.StorageUnavailable as exc:
        raise StorageUnavailableAPI(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class StorageViewSet(NetopsServiceViewSet):
    netops_module = 'storage'
    rbac_permissions = {
        'status': 'netops.storage.view',
        'objects': 'netops.storage.manage',
        'content': 'netops.storage.manage',
        'upload': 'netops.storage.manage',
        'delete_object': 'netops.storage.manage',
    }

    @action(detail=False, methods=['get'])
    def status(self, request):
        return Response(_run(services.get_storage_status))

    @action(detail=False, methods=['get'])
    def objects(self, request):
        params = request.query_params
        payload = _run(
            services.list_objects,
            params.get('provider_id'),
            params.get('prefix'),
            params.get('delimiter'),
            params.get('continuation_token'),
            params.get('page_size'),
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='objects/content')
    def content(self, request):
        params = request.query_params
        payload = _run(
            services.read_object,
            params.get('provider_id'),
            params.get('object_key'),
        )
        response = HttpResponse(
            payload['content'], content_type='text/plain; charset=utf-8'
        )
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        download = str(params.get('download') or '').strip().lower()
        if download in {'1', 'true', 'yes', 'on'}:
            response['Content-Disposition'] = (
                f'attachment; filename="{payload["filename"]}"'
            )
        return response

    @action(detail=False, methods=['post'])
    def upload(self, request):
        payload = _run(
            services.upload_object,
            request.data.get('provider_id') or None,
            request.FILES.get('file'),
            request.data.get('content_type') or '',
            request.data.get('object_key') or '',
        )
        return Response(payload, status=http_status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='objects/delete')
    def delete_object(self, request):
        payload = _run(
            services.delete_object,
            request.data.get('provider_id') or None,
            request.data.get('object_key') or '',
        )
        return Response(payload)


class StorageUsageViewSet(NetopsServiceViewSet):
    """存储用途路由（配置备份、PAM 录像）。"""

    netops_module = 'storage'
    rbac_permissions = {
        'list': 'netops.storage.view',
        'update': 'netops.storage.manage',
        'partial_update': 'netops.storage.manage',
        'test': 'netops.storage.manage',
        'bulk': 'netops.storage.manage',
        'audit': 'netops.storage.manage',
    }

    def list(self, request):
        return Response(_run(services.list_usages))

    @action(detail=False, methods=['post'], url_path='bulk')
    def bulk(self, request):
        payload = _run(
            services.bulk_save_usages, request.data or {}, request.user,
        )
        mirror_event(
            request=request,
            action='storage.usage.bulk_switch',
            title='批量切换存储用途路由',
            summary=(
                f"更新 {payload.get('updated') or 0} 个用途，"
                f"创建 {payload.get('migrations_created') or 0} 个迁移任务"
            ),
            resource_type='netops_storage_usage',
            metadata={
                'purposes': [item.get('purpose') for item in payload.get('items') or []],
                'migrations_created': payload.get('migrations_created') or 0,
            },
        )
        return Response(payload)

    def update(self, request, pk=None):
        return Response(_run(services.save_usage, pk, request.data or {}))

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    @action(detail=True, methods=['post'])
    def test(self, request, pk=None):
        return Response(_run(services.test_usage, pk, request.data or {}))

    @action(detail=True, methods=['post'])
    def audit(self, request, pk=None):
        payload = _run(audit.audit_usage, pk, request.data or {})
        summary = payload.get('summary') or {}
        mirror_event(
            request=request,
            action='storage.usage.audit',
            title='存储用途历史对象盘点',
            summary=(
                f"{(payload.get('label') or pk)}：对象 {summary.get('objects') or 0} 个，"
                f"异常 {summary.get('issue_count') or 0} 项"
            ),
            resource_type='netops_storage_usage',
            metadata={
                'purpose': payload.get('purpose') or pk,
                'objects': summary.get('objects') or 0,
                'issue_count': summary.get('issue_count') or 0,
                'orphan': summary.get('orphan') or 0,
                'missing': summary.get('missing') or 0,
                'stale_route': summary.get('stale_route') or 0,
            },
        )
        return Response(payload)


class StorageProviderViewSet(NetopsServiceViewSet):
    """数据库存储 Provider 的浏览与管理员维护。"""

    netops_module = 'storage'
    rbac_permissions = {
        'list': 'netops.storage.view',
        'retrieve': 'netops.storage.view',
        'test_saved': 'netops.storage.manage',
        'create': 'netops.storage.manage',
        'update': 'netops.storage.manage',
        'partial_update': 'netops.storage.manage',
        'destroy': 'netops.storage.manage',
        'test': 'netops.storage.manage',
    }

    def list(self, request):
        return Response(_run(services.list_providers))

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_provider, pk))

    def create(self, request):
        return Response(
            _run(services.create_provider, request.data or {}),
            status=http_status.HTTP_201_CREATED,
        )

    def update(self, request, pk=None):
        return Response(_run(services.update_provider, pk, request.data or {}))

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        return Response(_run(services.delete_provider, pk))

    @action(detail=False, methods=['post'])
    def test(self, request):
        return Response(_run(services.test_provider, request.data or {}))

    @action(detail=True, methods=['post'], url_path='test')
    def test_saved(self, request, pk=None):
        return Response(_run(services.test_saved_provider, pk))


class StorageMigrationViewSet(NetopsServiceViewSet):
    """Provider 之间的对象迁移任务：创建、列表、进度与校验结果。"""

    netops_module = 'storage'
    rbac_permissions = {
        'list': 'netops.storage.view',
        'retrieve': 'netops.storage.view',
        'create': 'netops.storage.manage',
    }

    def list(self, request):
        return Response(_run(
            migrations.list_migrations, request.query_params.get('limit') or 50,
        ))

    def retrieve(self, request, pk=None):
        return Response(_run(migrations.get_migration, pk))

    def create(self, request):
        payload = _run(migrations.create_migration, request.user, request.data or {})
        mirror_event(
            request=request,
            action='storage.migration.create',
            title=f'创建对象迁移 {payload.get("name") or payload.get("id")}',
            resource_type='netops_storage_migration',
            resource_id=payload.get('id') or '',
            resource_name=payload.get('name') or '',
            metadata={
                'source_provider_id': payload.get('source_provider_id') or '',
                'target_provider_id': payload.get('target_provider_id') or '',
                'prefix': payload.get('prefix') or '',
            },
        )
        return Response(payload, status=http_status.HTTP_202_ACCEPTED)
