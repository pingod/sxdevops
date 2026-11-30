"""Wave 7 PAM 会话审计与访问申请接口。"""
from __future__ import annotations

import csv
import io

from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import services


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _paged(request, default_size=20):
    try:
        page = max(1, int(request.query_params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(
            request.query_params.get('page_size')
            or request.query_params.get('limit')
            or default_size
        )
    except (TypeError, ValueError):
        page_size = default_size
    return page, max(1, min(page_size, 200))


def _summary(payload, *keys):
    for key in keys:
        value = payload.get(key) if isinstance(payload, dict) else None
        if value:
            return str(value)
    return ''


class PamSessionViewSet(NetopsServiceViewSet):
    """受控会话审计：列表、详情、命令流水、强制关闭与导出。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'commands': 'netops.pam.view',
        'export': 'netops.pam.view',
        'recording': 'netops.pam.view',
        'kill': 'netops.pam.operate',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            services.list_sessions,
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            requester_username=request.query_params.get('requester_username') or '',
            search=request.query_params.get('search') or request.query_params.get('q') or '',
            access_level=request.query_params.get('access_level') or '',
            connect_method=request.query_params.get('connect_method') or '',
            risk_level=request.query_params.get('risk_level') or '',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(services.get_session, pk)
        if not payload:
            raise NotFound('PAM 会话不存在')
        return Response(payload)

    @action(detail=True, methods=['get'])
    def commands(self, request, pk=None):
        return Response(_run(services.list_session_commands, pk))

    @action(detail=True, methods=['get'])
    def recording(self, request, pk=None):
        payload = _run(services.read_recording, pk)
        filename = payload['filename']
        mirror_event(
            request=request,
            action='pam.session.recording.download',
            title=f'下载 PAM 会话录像 {pk}',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        if payload.get('path'):
            response = FileResponse(
                open(payload['path'], 'rb'),
                as_attachment=True,
                filename=filename,
                content_type=payload['content_type'],
            )
        else:
            stream = payload['stream']

            def chunks():
                try:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    try:
                        stream.close()
                    except Exception:  # noqa: BLE001 - 关闭失败不影响响应
                        pass

            response = StreamingHttpResponse(
                chunks(), content_type=payload['content_type']
            )
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['post'])
    def kill(self, request, pk=None):
        payload = _run(
            services.kill_session, pk, actor_username=request.user.get_username()
        )
        mirror_event(
            request=request,
            action='pam.session.kill',
            title=f'强制关闭 PAM 会话 {pk}',
            summary='管理员终止受控会话',
            severity='warning',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=False, methods=['get'])
    def export(self, request):
        page, page_size = _paged(request, default_size=200)
        payload = _run(
            services.list_sessions,
            page=page,
            page_size=page_size,
            status=request.query_params.get('status') or '',
            requester_username=request.query_params.get('requester_username') or '',
            search=request.query_params.get('search') or '',
            access_level=request.query_params.get('access_level') or '',
            connect_method=request.query_params.get('connect_method') or '',
            risk_level=request.query_params.get('risk_level') or '',
        )
        buffer = io.StringIO()
        buffer.write('﻿')
        writer = csv.writer(buffer)
        writer.writerow(
            ['会话 ID', '资产', '目标 IP', '申请人', '访问级别', '接入方式', '状态',
             '风险', '命令数', '开始时间', '结束时间', '关闭原因']
        )
        for item in payload.get('items') or []:
            writer.writerow([
                item.get('id') or '',
                item.get('asset_hostname') or '',
                item.get('target_ip') or '',
                item.get('requester_username') or '',
                item.get('access_level') or '',
                item.get('connect_method') or '',
                item.get('status') or '',
                item.get('risk_level') or '',
                item.get('command_count') or 0,
                item.get('connected_at') or '',
                item.get('closed_at') or '',
                item.get('close_reason') or '',
            ])
        mirror_event(
            request=request,
            action='pam.session.export',
            title='导出 PAM 会话',
            summary=f'导出 {len(payload.get("items") or [])} 条会话记录',
            resource_type='netops_pam_session',
        )
        response = HttpResponse(buffer.getvalue(), content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="pam_sessions.csv"'
        return response


class PamAccessRequestViewSet(NetopsServiceViewSet):
    """PAM 访问申请与审批。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'create': 'netops.pam.request',
        'approve': 'netops.pam.operate',
        'reject': 'netops.pam.operate',
    }

    def list(self, request):
        user = self.netops_user()
        requester_scope = '' if user.get('role') == 'Administrator' else user.get('username')
        payload = _run(
            services.list_access_requests,
            status=request.query_params.get('status') or '',
            requester_username=request.query_params.get('requester_username') or '',
            limit=request.query_params.get('limit') or 50,
            requester_scope=requester_scope or '',
        )
        return Response(payload)

    def create(self, request):
        user = self.netops_user()
        data = request.data or {}
        payload = _run(
            services.create_access_request,
            asset_id=data.get('asset_id'),
            access_level=data.get('access_level') or 'normal',
            reason=data.get('reason') or '',
            requester_user_id=user.get('id') or '',
            requester_username=user.get('username') or '',
        )
        mirror_event(
            request=request,
            action='pam.access.request',
            title=f'提交 PAM 访问申请 {payload.get("request_id")}',
            summary=_summary(payload.get('asset') or {}, 'hostname', 'management_ip'),
            resource_type='netops_pam_access_request',
            resource_id=str(payload.get('request_id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        user = self.netops_user()
        data = request.data or {}
        payload = _run(
            services.approve_access_request,
            pk,
            reviewer_username=user.get('username') or '',
            reviewer_user_id=user.get('id') or '',
            comment=data.get('comment') or '',
            ttl_minutes=data.get('ttl_minutes') or 5,
        )
        mirror_event(
            request=request,
            action='pam.access.approve',
            title=f'审批 PAM 访问申请 {pk}',
            summary=f'状态 {payload.get("status")}',
            resource_type='netops_pam_access_request',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        user = self.netops_user()
        payload = _run(
            services.reject_access_request,
            pk,
            reviewer_username=user.get('username') or '',
            comment=(request.data or {}).get('comment') or '',
        )
        mirror_event(
            request=request,
            action='pam.access.reject',
            title=f'驳回 PAM 访问申请 {pk}',
            summary=str((request.data or {}).get('comment') or ''),
            severity='warning',
            resource_type='netops_pam_access_request',
            resource_id=pk,
        )
        return Response(payload)


class PamAssetViewSet(NetopsServiceViewSet):
    """访问申请使用的资产搜索。"""

    netops_module = 'pam'
    rbac_permissions = {'list': 'netops.pam.view'}

    def list(self, request):
        payload = _run(
            services.list_assets,
            search=request.query_params.get('search') or request.query_params.get('q') or '',
            limit=request.query_params.get('limit') or 50,
        )
        return Response(payload)