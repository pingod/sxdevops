"""服务器资产 Web 访问入口接口。

读取需 ``netops.device.view``，写入需 ``netops.device.manage`` 并镜像事件墙；
写入只维护 ``asset_web_access_profiles``，密码在落库前由引擎加密，响应只返回
是否已设置，不回传明文或密文。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception
from rbac.permissions import build_rbac_permission

from . import web_profile_ops

READ_PERMISSION = 'netops.device.view'
WRITE_PERMISSION = 'netops.device.manage'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _payload(request) -> dict:
    return dict(request.data) if isinstance(request.data, dict) else {}


class ServerWebProfileListView(NetopsAPIView):
    """列出或新增资产的 Web 访问入口。"""

    netops_module = 'inventory'
    required_permissions = (READ_PERMISSION,)

    def get_permissions(self):
        if str(getattr(self.request, 'method', 'GET')).upper() != 'GET':
            return [
                IsAuthenticated(),
                build_rbac_permission(WRITE_PERMISSION)(),
            ]
        return super().get_permissions()

    def get(self, request, asset_id):
        with engine_connection() as conn:
            payload = _run(
                web_profile_ops.list_profiles, conn, self.netops_user(), asset_id,
            )
        if payload is None:
            raise NotFound('服务器资产不存在。')
        return Response(payload)

    def post(self, request, asset_id):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                created = _run(
                    web_profile_ops.create_profile,
                    conn, self.netops_user(), asset_id, data,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.device.web_profile.create',
                title='新增服务器 Web 访问入口失败',
                error=str(exc) or '新增服务器 Web 访问入口失败。',
                resource_type='netops.device.web_profile',
                resource_id=str(asset_id or ''),
            )
            raise
        if created is None:
            raise NotFound('服务器资产不存在。')
        mirror_event(
            request,
            action='netops.device.web_profile.create',
            title=f"新增服务器 Web 访问入口 {created['profile_name']}",
            resource_type='netops.device.web_profile',
            resource_id=created['id'],
            resource_name=created['profile_name'],
            metadata={
                'asset_id': created['asset_id'],
                'scheme': created['scheme'],
                'port': created['port'],
            },
        )
        return Response(created, status=status.HTTP_201_CREATED)


class ServerWebProfileDetailView(NetopsAPIView):
    """更新或删除单条 Web 访问入口。"""

    netops_module = 'inventory'
    required_permissions = (WRITE_PERMISSION,)

    def put(self, request, asset_id, profile_id):
        return self._save(request, asset_id, profile_id)

    def patch(self, request, asset_id, profile_id):
        return self._save(request, asset_id, profile_id)

    def _save(self, request, asset_id, profile_id):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                updated = _run(
                    web_profile_ops.update_profile,
                    conn, self.netops_user(), asset_id, profile_id, data,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.device.web_profile.update',
                title='更新服务器 Web 访问入口失败',
                error=str(exc) or '更新服务器 Web 访问入口失败。',
                resource_type='netops.device.web_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        if updated is None:
            raise NotFound('Web 访问入口不存在。')
        mirror_event(
            request,
            action='netops.device.web_profile.update',
            title=f"更新服务器 Web 访问入口 {updated['profile_name']}",
            resource_type='netops.device.web_profile',
            resource_id=updated['id'],
            resource_name=updated['profile_name'],
            metadata={
                'asset_id': updated['asset_id'],
                'scheme': updated['scheme'],
                'port': updated['port'],
            },
        )
        return Response(updated)

    def delete(self, request, asset_id, profile_id):
        try:
            with engine_connection() as conn:
                removed = _run(
                    web_profile_ops.delete_profile,
                    conn, self.netops_user(), asset_id, profile_id,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.device.web_profile.delete',
                title='删除服务器 Web 访问入口失败',
                error=str(exc) or '删除服务器 Web 访问入口失败。',
                resource_type='netops.device.web_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        if removed is None:
            raise NotFound('服务器资产不存在。')
        if not removed:
            raise NotFound('Web 访问入口不存在。')
        mirror_event(
            request,
            action='netops.device.web_profile.delete',
            title='删除服务器 Web 访问入口',
            resource_type='netops.device.web_profile',
            resource_id=str(profile_id or ''),
            metadata={'asset_id': str(asset_id or '')},
        )
        return Response({'ok': True})
