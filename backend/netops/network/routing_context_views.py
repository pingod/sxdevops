"""IPAM 路由上下文映射与候选确认视图。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import routing_context_ops


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _metadata(result):
    return {
        'device_id': result.get('device_id'),
        'context_source': result.get('context_source'),
        'context_type': result.get('context_type'),
        'local_context_key': result.get('local_context_key'),
        'address_space_id': result.get('address_space_id'),
        'revision': result.get('revision'),
    }


class IpamRoutingContextViewSet(NetopsServiceViewSet):
    """IPAM 路由上下文：列表、候选汇总、创建与版本化更新。"""

    netops_module = 'network'
    required_permissions = ('netops.ipam.view',)
    required_write_permissions = ('netops.ipam.manage',)
    rbac_permissions = {
        'list': 'netops.ipam.view',
        'candidates': 'netops.ipam.view',
        'create': 'netops.ipam.manage',
        'update': 'netops.ipam.manage',
        'partial_update': 'netops.ipam.manage',
    }

    def list(self, request):
        payload = _run(
            routing_context_ops.list_contexts,
            self.netops_user(), request.query_params,
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='candidates')
    def candidates(self, request):
        payload = _run(
            routing_context_ops.candidates,
            self.netops_user(), request.query_params,
        )
        return Response(payload)

    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            result = _run(
                routing_context_ops.create, self.netops_user(), data,
            )
        except Exception:
            mirror_failure(
                request,
                action='netops.ipam.routing_context.create',
                title='新增 IPAM 路由上下文映射',
                error='路由上下文映射创建失败，请检查设备与地址空间。',
                resource_type='netops.ipam.routing_context',
                resource_id=str(data.get('device_id') or ''),
                metadata=_metadata(data),
            )
            raise
        mirror_event(
            request,
            action='netops.ipam.routing_context.create',
            title='新增 IPAM 路由上下文映射',
            summary=f"{result.get('device_name') or result.get('device_id')} · "
                    f"{result.get('local_context_key')} → "
                    f"{result.get('address_space_name') or result.get('address_space_id')}",
            resource_type='netops.ipam.routing_context',
            resource_id=result.get('id'),
            resource_name=result.get('local_context_key'),
            metadata=_metadata(result),
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        return self._update(request, pk)

    def partial_update(self, request, pk=None):
        return self._update(request, pk)

    def _update(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            result = _run(
                routing_context_ops.update, self.netops_user(), pk, data,
            )
        except Exception:
            mirror_failure(
                request,
                action='netops.ipam.routing_context.update',
                title='更新 IPAM 路由上下文映射',
                error='路由上下文映射更新失败，请刷新后重试。',
                resource_type='netops.ipam.routing_context',
                resource_id=str(pk or ''),
                metadata={'expected_revision': data.get('expected_revision')},
            )
            raise
        mirror_event(
            request,
            action='netops.ipam.routing_context.update',
            title='更新 IPAM 路由上下文映射',
            summary=f"{result.get('device_name') or result.get('device_id')} · "
                    f"{result.get('local_context_key')} revision "
                    f"{result.get('revision')}",
            resource_type='netops.ipam.routing_context',
            resource_id=result.get('id'),
            resource_name=result.get('local_context_key'),
            metadata=_metadata(result),
        )
        return Response(result)
