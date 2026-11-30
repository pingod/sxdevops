"""对象存储状态与配置快照浏览接口。"""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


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