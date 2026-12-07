"""Wave 7 PAM 会话审计、访问申请与 JIT 临时授权接口。"""
from __future__ import annotations

import csv
import io

from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, NetopsServiceViewSet, translate_engine_exception

from . import (
    change_transaction_ops,
    control,
    jit,
    operations,
    remote_desktop,
    replay,
    risk,
    services,
    session_summary_ops,
    tacacs,
    terminal,
    transfers,
)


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


def _recording_http_response(payload, *, inline):
    """发送录像字节；inline 供浏览器画面回放，attachment 供下载。"""
    filename = payload['filename']
    content_type = payload['content_type']
    if payload.get('path'):
        response = FileResponse(
            open(payload['path'], 'rb'),
            as_attachment=not inline,
            filename=filename,
            content_type=content_type,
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

        response = StreamingHttpResponse(chunks(), content_type=content_type)
        disposition = 'inline' if inline else 'attachment'
        response['Content-Disposition'] = f'{disposition}; filename="{filename}"'
    response['Cache-Control'] = 'no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


class PamSessionViewSet(NetopsServiceViewSet):
    """受控会话审计：列表、详情、命令流水、强制关闭与导出。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'commands': 'netops.pam.view',
        'command_events': 'netops.pam.view',
        'export': 'netops.pam.view',
        'recording': 'netops.pam.view',
        'recording_stream': 'netops.pam.view',
        'replay': 'netops.pam.view',
        'interventions': 'netops.pam.view',
        'files': 'netops.pam.view',
        'transfers': 'netops.pam.view',
        'command_risk': 'netops.pam.view',
        'summary': 'netops.pam.view',
        'file_download': 'netops.pam.operate',
        'file_upload': 'netops.pam.operate',
        'file_upload_init': 'netops.pam.operate',
        'file_upload_chunk': 'netops.pam.operate',
        'file_upload_status': 'netops.pam.operate',
        'takeover': 'netops.pam.operate',
        'kill': 'netops.pam.operate',
        'create': 'netops.pam.request',
    }

    def get_permissions(self):
        # 干预记录可读；真正的实时干预动作需要操作权限。
        if getattr(self, 'action', '') == 'interventions' and self.request.method == 'POST':
            from rbac.permissions import build_rbac_permission
            from rest_framework.permissions import IsAuthenticated

            return [IsAuthenticated(), build_rbac_permission('netops.pam.operate')()]
        return super().get_permissions()

    def create(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        can_operate = _can_operate(request.user)
        if str(data.get('access_level') or 'normal').strip().lower() == 'admin':
            _verify_admin_mfa(request, data)
        payload = _run(
            terminal.create_terminal_session,
            data,
            requester_username=request.user.get_username(),
            requester_user_id=str(request.user.pk),
            can_operate=can_operate,
            tenant_id=str(self.netops_user().get('tenant_id') or terminal.DEFAULT_TENANT),
        )
        mirror_event(
            request=request,
            action='pam.terminal.session.create',
            title=f'发起 PAM 受控终端 {payload.get("session_id")}',
            summary=str((payload.get('asset') or {}).get('hostname') or ''),
            severity='warning' if payload.get('access_level') == 'admin' else 'info',
            resource_type='netops_pam_session',
            resource_id=str(payload.get('session_id') or ''),
            resource_name=str((payload.get('asset') or {}).get('hostname') or ''),
            metadata={'access_level': payload.get('access_level')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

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

    @action(detail=True, methods=['get'], url_path='command-events')
    def command_events(self, request, pk=None):
        """结构化命令事件：分页白名单投影，不返回原始击键。"""
        params = request.query_params
        return Response(_run(
            services.list_session_command_events,
            pk,
            limit=params.get('limit') or params.get('page_size') or 100,
            offset=params.get('offset') or 0,
        ))

    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        """确定性的会话操作摘要：命令计数、配置变更、高风险与阻断统计。"""
        with engine_connection() as conn:
            payload = _run(
                session_summary_ops.get_summary, conn, pk,
                tenant_id=str(self.netops_user().get('tenant_id') or ''),
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='command-risk')
    def command_risk(self, request, pk=None):
        """命令风险解释与行为分析：只读聚合，不改变会话状态。"""
        return Response(_run(risk.analyze_session, pk))

    @action(detail=True, methods=['get'])
    def recording(self, request, pk=None):
        payload = _run(services.read_recording, pk)
        mirror_event(
            request=request,
            action='pam.session.recording.download',
            title=f'下载 PAM 会话录像 {pk}',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        return _recording_http_response(payload, inline=False)

    @action(detail=True, methods=['get'], url_path='recording-stream')
    def recording_stream(self, request, pk=None):
        """回放画面加载录像原文：与下载同权限，单独审计，不连接目标主机。"""
        payload = _run(services.read_recording, pk)
        mirror_event(
            request=request,
            action='pam.session.recording.stream',
            title=f'加载 PAM 会话录像画面 {pk}',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        return _recording_http_response(payload, inline=True)

    @action(detail=True, methods=['get'])
    def replay(self, request, pk=None):
        """浏览器内回放时间线；不返回录像原文。"""
        payload = _run(replay.build_replay, pk)
        mirror_event(
            request=request,
            action='pam.session.replay',
            title=f'回放 PAM 会话 {pk}',
            summary=f'{payload.get("format")} / {payload.get("event_count")} 事件',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get', 'post'])
    def interventions(self, request, pk=None):
        if request.method == 'GET':
            return Response(_run(control.list_interventions, pk))
        data = request.data if isinstance(request.data, dict) else {}
        action_value = str(data.get('action') or '').strip().lower()
        message = str(data.get('message') or data.get('reason') or '').strip()
        payload = _run(
            control.intervene,
            session_id=pk,
            action=action_value,
            actor_id=request.user.get_username(),
            reason=message,
        )
        mirror_event(
            request=request,
            action=f'pam.session.intervene.{payload.get("action")}',
            title=f'会话干预 {payload.get("action")} · {pk}',
            summary=message or f'操作人 {request.user.get_username()}',
            severity='warning',
            resource_type='netops_pam_session',
            resource_id=pk,
            metadata={'intervention_id': payload.get('id')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def takeover(self, request, pk=None):
        payload = _run(control.issue_takeover, session_id=pk, user=request.user)
        mirror_event(
            request=request,
            action='pam.session.takeover',
            title=f'接管 PAM 会话 {pk}',
            summary=f'{request.user.get_username()} 进入实时接管',
            severity='warning',
            resource_type='netops_pam_session',
            resource_id=pk,
            metadata={'intervention_id': payload.get('intervention_id')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='files')
    def files(self, request, pk=None):
        return Response(_run(
            transfers.list_files, pk, path=request.query_params.get('path') or '/'
        ))

    @action(detail=True, methods=['get'], url_path='files/download')
    def file_download(self, request, pk=None):
        payload = _run(
            transfers.download_file,
            pk,
            request.query_params.get('path') or '',
            actor_id=request.user.get_username(),
            user=request.user,
            mfa_code=request.query_params.get('mfa_code') or '',
        )
        mirror_event(
            request=request,
            action='pam.transfer.download',
            title=f'PAM 会话文件下载 {payload.get("filename")}',
            summary=f'{payload.get("audit", {}).get("size_bytes", 0)} 字节',
            severity='warning',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        response = FileResponse(
            io.BytesIO(payload['content']),
            as_attachment=True,
            filename=payload['filename'],
            content_type='application/octet-stream',
        )
        response['Cache-Control'] = 'no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['post'], url_path='files/upload')
    def file_upload(self, request, pk=None):
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError('请选择要上传的文件')
        content = upload.read(transfers.MAX_UPLOAD_BYTES + 1)
        payload = _run(
            transfers.upload_file,
            pk,
            (request.data or {}).get('path') or '/',
            upload.name,
            content,
            actor_id=request.user.get_username(),
            user=request.user,
            mfa_code=(request.data or {}).get('mfa_code') or '',
        )
        mirror_event(
            request=request,
            action='pam.transfer.upload',
            title=f'PAM 会话文件上传 {payload.get("filename")}',
            summary=f'{payload.get("size_bytes", 0)} 字节',
            severity='warning',
            resource_type='netops_pam_session',
            resource_id=pk,
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='files/upload/init')
    def file_upload_init(self, request, pk=None):
        data = request.data or {}
        payload = _run(
            transfers.init_upload,
            pk,
            data.get('path') or '/',
            data.get('filename') or '',
            data.get('size'),
            actor_id=request.user.get_username(),
            user=request.user,
            mfa_code=data.get('mfa_code') or '',
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='files/upload/chunk')
    def file_upload_chunk(self, request, pk=None):
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError('缺少上传分片')
        content = upload.read(transfers.MAX_CHUNK_BYTES + 1)
        payload = _run(
            transfers.upload_chunk,
            pk,
            (request.data or {}).get('upload_id') or '',
            (request.data or {}).get('token') or '',
            (request.data or {}).get('offset') or 0,
            content,
            actor_id=request.user.get_username(),
            user=request.user,
            sha256=(request.data or {}).get('sha256') or '',
        )
        if payload.get('completed'):
            mirror_event(
                request=request,
                action='pam.transfer.upload',
                title=f'PAM 会话文件上传 {payload.get("file_name")}',
                summary=f'{payload.get("total_size", 0)} 字节（分片上传）',
                severity='warning',
                resource_type='netops_pam_session',
                resource_id=pk,
            )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='files/upload/status')
    def file_upload_status(self, request, pk=None):
        payload = _run(
            transfers.upload_status,
            pk,
            request.query_params.get('upload_id') or '',
            request.query_params.get('token') or '',
            actor_id=request.user.get_username(),
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def transfers(self, request, pk=None):
        return Response(_run(
            transfers.list_transfers, pk,
            limit=request.query_params.get('limit') or 100,
        ))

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

def _is_netops_admin(user):
    from rbac.services import user_has_permissions

    return bool(
        getattr(user, 'is_superuser', False)
        or user_has_permissions(user, ['netops.admin'])
    )


def _can_operate(user):
    """受控会话操作权限或超级管理员可直接发起会话。"""
    from rbac.services import user_has_permissions

    return bool(
        getattr(user, 'is_superuser', False)
        or user_has_permissions(user, ['netops.pam.operate'])
    )


def _verify_admin_mfa(request, data):
    from netops.core import mfa as mfa_service

    code = str((data or {}).get('mfa_code') or '').strip()
    if not code:
        raise ValidationError('特权访问需要提供 MFA 动态码')
    _run(mfa_service.verify, request.user, code)
    return True


class PamRemoteDesktopViewSet(NetopsServiceViewSet):
    """PAM 远程桌面：资产档案、会话创建与过期回收。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.view',)
    rbac_permissions = {
        'sessions': 'netops.pam.request',
        'profiles': 'netops.pam.view',
        'save_profile': 'netops.pam.operate',
        'recover': 'netops.pam.operate',
    }

    def list(self, request):
        page, page_size = _paged(request)
        return Response(_run(
            services.list_assets,
            search=request.query_params.get('search') or '',
            limit=page_size,
            offset=(page - 1) * page_size,
        ))

    @action(detail=False, methods=['post'], url_path='sessions')
    def sessions(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        if str(data.get('access_level') or 'normal').strip().lower() == 'admin':
            _verify_admin_mfa(request, data)
        payload = _run(
            remote_desktop.create_session,
            data,
            requester_username=request.user.get_username(),
            requester_user_id=str(request.user.pk),
            can_operate=_can_operate(request.user),
            mfa_verified=True,
            tenant_id=str(self.netops_user().get('tenant_id') or remote_desktop.DEFAULT_TENANT),
        )
        mirror_event(
            request=request,
            action='pam.remote_desktop.session.create',
            title=f'发起远程桌面 {payload.get("protocol", "").upper()} {payload.get("session_id")}',
            summary=str((payload.get('asset') or {}).get('hostname') or ''),
            severity='warning' if payload.get('access_level') == 'admin' else 'info',
            resource_type='netops_pam_session',
            resource_id=str(payload.get('session_id') or ''),
            resource_name=str((payload.get('asset') or {}).get('hostname') or ''),
            metadata={'protocol': payload.get('protocol')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=False,
        methods=['get'],
        url_path=r'profiles/(?P<asset_id>[^/.]+)',
    )
    def profiles(self, request, asset_id=None):
        return Response(_run(remote_desktop.list_profiles, asset_id))

    @action(
        detail=False,
        methods=['put'],
        url_path=r'profiles/(?P<asset_id>[^/.]+)/(?P<protocol>rdp|vnc)',
    )
    def save_profile(self, request, asset_id=None, protocol=None):
        payload = _run(
            remote_desktop.save_profile,
            asset_id,
            protocol,
            request.data or {},
            actor=request.user.get_username(),
        )
        mirror_event(
            request=request,
            action='pam.remote_desktop.profile.save',
            title=f'保存远程桌面档案 {asset_id}/{protocol}',
            summary=str(payload.get('profile_name') or ''),
            resource_type='netops_asset_remote_desktop_profile',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def recover(self, request):
        payload = _run(remote_desktop.recover_expired_sessions)
        mirror_event(
            request=request,
            action='pam.remote_desktop.recover',
            title='回收过期远程桌面会话',
            summary=f'处理 {payload.get("attempted", 0)}，关闭 {payload.get("closed", 0)}',
        )
        return Response(payload)


class PamRemoteDesktopProfileBatchView(NetopsAPIView):
    """批量读取当前账号可见资产的远程桌面档案。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.view',)

    def get(self, request):
        raw = request.query_params.get('asset_ids') or ''
        asset_ids = [part.strip() for part in str(raw).split(',') if part.strip()]
        payload = _run(
            remote_desktop.list_profiles_batch,
            asset_ids,
            self.netops_user(),
        )
        return Response(payload)


class PamCommandEventRiskExplanationView(NetopsAPIView):
    """单条命令事件的风险原因解释（只读，不返回原始命令）。"""

    netops_module = 'pam'
    required_permissions = ('netops.pam.view',)

    def get(self, request, command_event_id):
        payload = _run(risk.explain_command_event, command_event_id)
        return Response(payload)


class PamJitGrantViewSet(NetopsServiceViewSet):
    """PAM JIT 临时授权：列表、创建、校验、吊销与 break-glass 复核。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'create': 'netops.pam.operate',
        'revoke': 'netops.pam.operate',
        'check': 'netops.pam.view',
        'review': 'netops.pam.operate',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            jit.list_grants,
            page=page,
            page_size=page_size,
            state=request.query_params.get('state') or '',
            subject=request.query_params.get('subject') or '',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        return Response(_run(jit.get_grant, pk))

    def create(self, request):
        actor = self.netops_user()
        data = request.data if isinstance(request.data, dict) else {}
        mfa_verified = False
        if data.get('break_glass'):
            from netops.core import mfa as mfa_service

            code = str(data.get('mfa_code') or '').strip()
            if not code:
                raise ValidationError('break-glass 授权需要提供 MFA 动态码')
            _run(mfa_service.verify, request.user, code)
            mfa_verified = True
        payload = _run(
            jit.create_grant,
            data,
            user=actor,
            is_admin=_is_netops_admin(request.user),
            mfa_verified=mfa_verified,
        )
        mirror_event(
            request=request,
            action='pam.jit.create',
            title=f'创建 JIT 授权 {payload.get("id")}',
            summary=str(payload.get('subject_user_id') or ''),
            resource_type='netops_pam_jit_grant',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('subject_user_id') or ''),
            metadata={
                'allowed_actions': payload.get('allowed_actions') or [],
                'denied_actions': payload.get('denied_actions') or [],
            },
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        payload = _run(jit.revoke_grant, pk, user=self.netops_user())
        mirror_event(
            request=request,
            action='pam.jit.revoke',
            title=f'吊销 JIT 授权 {pk}',
            resource_type='netops_pam_jit_grant',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def check(self, request, pk=None):
        return Response(_run(
            jit.check_grant,
            pk,
            request.data or {},
            user=self.netops_user(),
            is_admin=_is_netops_admin(request.user),
        ))

    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        payload = _run(jit.review_break_glass, pk, request.data or {}, user=self.netops_user())
        mirror_event(
            request=request,
            action='pam.break_glass.review',
            title=f'复核 break-glass 授权 {pk}',
            summary=str((request.data or {}).get('note') or ''),
            resource_type='netops_pam_jit_grant',
            resource_id=str(pk),
            severity='warning',
        )
        return Response(payload)


class PamBatchOperationViewSet(NetopsServiceViewSet):
    """PAM 批量操作登记与进度收敛。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'create': 'netops.pam.operate',
        'progress': 'netops.pam.operate',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            operations.list_batch_operations,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            page=page,
            page_size=page_size,
            state=request.query_params.get('state') or '',
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        payload = _run(
            operations.list_batch_operations,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            page=1,
            page_size=200,
        )
        for item in payload.get('items') or []:
            if str(item.get('id')) == str(pk):
                return Response(item)
        raise NotFound('批量操作不存在')

    def create(self, request):
        user = self.netops_user()
        payload = _run(
            operations.create_batch,
            tenant_id=str(user.get('tenant_id') or ''),
            created_by=str(user.get('username') or request.user.get_username()),
            payload=request.data or {},
        )
        mirror_event(
            request=request,
            action='pam.batch.create',
            title=f'登记 PAM 批量操作 {payload.get("id")}',
            summary=f'{len(payload.get("target_ids") or [])} 个目标 / {payload.get("command_risk_level")}',
            severity='warning',
            resource_type='netops_pam_batch_operation',
            resource_id=str(payload.get('id') or ''),
            metadata={'blast_radius': payload.get('blast_radius')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def progress(self, request, pk=None):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            operations.update_batch,
            operation_id=pk,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            completed_count=data.get('completed_count') or 0,
            failed_count=data.get('failed_count') or 0,
        )
        mirror_event(
            request=request,
            action='pam.batch.progress',
            title=f'更新 PAM 批量操作进度 {pk}',
            summary=f'状态 {payload.get("state")} / 失败率 {payload.get("failure_rate")}',
            severity='warning' if payload.get('state') == 'stopped' else 'info',
            resource_type='netops_pam_batch_operation',
            resource_id=str(pk),
        )
        return Response(payload)


class PamTacacsViewSet(NetopsServiceViewSet):
    """TACACS 对账：平台动作与外部审计动作比对。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'records': 'netops.pam.view',
        'collector': 'netops.pam.view',
        'reconcile': 'netops.pam.operate',
        'collect': 'netops.pam.operate',
    }

    def list(self, request):
        page, page_size = _paged(request)
        payload = _run(
            operations.list_tacacs,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            page=page,
            page_size=page_size,
            matched=request.query_params.get('matched') or '',
            session_id=request.query_params.get('session_id') or '',
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def reconcile(self, request):
        payload = _run(
            operations.reconcile_tacacs,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            payload=request.data or {},
        )
        mirror_event(
            request=request,
            action='pam.tacacs.reconcile',
            title='TACACS 对账',
            summary=f'{payload.get("nexora_action")} / {payload.get("external_action")} '
                    f'{"一致" if payload.get("matched") else "不一致"}',
            severity='info' if payload.get('matched') else 'warning',
            resource_type='netops_pam_tacacs_reconciliation',
            resource_id=str(payload.get('id') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def collector(self, request):
        return Response(_run(tacacs.collector_status))

    @action(detail=False, methods=['get'])
    def records(self, request):
        page, page_size = _paged(request)
        payload = _run(
            tacacs.list_records,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            page=page,
            page_size=page_size,
            state=request.query_params.get('state') or '',
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def collect(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            tacacs.collect,
            tenant_id=str(self.netops_user().get('tenant_id') or ''),
            limit=data.get('limit') or tacacs.MAX_LINES_PER_RUN,
            dry_run=bool(data.get('dry_run')),
        )
        mirror_event(
            request=request,
            action='pam.tacacs.collect',
            title='TACACS 记账日志采集',
            summary=(
                f'导入 {payload.get("imported", 0)} 条 / 一致 {payload.get("matched", 0)} / '
                f'不一致 {payload.get("mismatch", 0)} / 未匹配 {payload.get("unmatched", 0)}'
            ),
            severity='info' if not (payload.get('mismatch') or payload.get('unmatched')) else 'warning',
            resource_type='netops_pam_tacacs_collection',
            resource_id=str(payload.get('source') or ''),
        )
        return Response(payload)


class PamChangeTransactionViewSet(NetopsServiceViewSet):
    """PAM 变更事务、回滚检查点与检查点健康校验。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'retrieve': 'netops.pam.view',
        'create': 'netops.pam.operate',
        'checkpoints': 'netops.pam.operate',
        'verify_checkpoint': 'netops.pam.operate',
    }

    def list(self, request):
        with engine_connection() as conn:
            payload = _run(
                change_transaction_ops.list_transactions, conn, request.query_params,
            )
        return Response(payload)

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            payload = _run(change_transaction_ops.load_transaction, conn, pk)
        return Response(payload)

    def create(self, request):
        user = self.netops_user()
        try:
            payload = _run(
                change_transaction_ops.create_transaction,
                request.data if isinstance(request.data, dict) else {},
                user.get('username') or '',
            )
        except Exception:
            mirror_failure(
                request,
                action='netops.pam.change_transaction.create',
                title='新建 PAM 变更事务',
                error='变更事务创建失败，请检查风险等级、变更说明与回滚计划。',
                resource_type='netops_pam_change_transaction',
                resource_id='',
            )
            raise
        mirror_event(
            request,
            action='netops.pam.change_transaction.create',
            title=f"新建 PAM 变更事务 {payload.get('id')}",
            summary=(
                f"目标 {payload.get('target_name') or payload.get('device_id') or '-'}"
                f" · 风险 {payload.get('risk_level')}"
            ),
            resource_type='netops_pam_change_transaction',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('target_name') or ''),
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='checkpoints')
    def checkpoints(self, request, pk=None):
        try:
            with engine_connection() as conn:
                payload = _run(
                    change_transaction_ops.create_checkpoint, conn, pk, request.data,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.pam.rollback_checkpoint.create',
                title=f'新增回滚检查点 {pk}',
                error='检查点创建失败，请确认变更事务存在且检查点类型合法。',
                resource_type='netops_pam_change_transaction',
                resource_id=str(pk or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.pam.rollback_checkpoint.create',
            title=f"新增回滚检查点 {payload.get('id')}",
            summary=f"类型 {payload.get('checkpoint_type')}",
            resource_type='netops_pam_change_transaction',
            resource_id=str(pk or ''),
            metadata={'checkpoint_id': payload.get('id')},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(
        detail=True, methods=['post'],
        url_path=r'checkpoints/(?P<checkpoint_id>[^/]+)/verify',
    )
    def verify_checkpoint(self, request, pk=None, checkpoint_id=None):
        try:
            with engine_connection() as conn:
                payload = _run(
                    change_transaction_ops.verify_checkpoint,
                    conn, pk, checkpoint_id, request.data,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.pam.rollback_checkpoint.verify',
                title=f'校验回滚检查点 {checkpoint_id}',
                error='检查点校验失败，请确认检查点归属与健康状态。',
                resource_type='netops_pam_change_transaction',
                resource_id=str(pk or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.pam.rollback_checkpoint.verify',
            title=f"校验回滚检查点 {payload.get('id')}",
            summary=(
                f"健康 {payload.get('health_state')} · "
                f"校验 {payload.get('verification_state')}"
            ),
            severity='info' if payload.get('verification_state') == 'passed' else 'warning',
            resource_type='netops_pam_change_transaction',
            resource_id=str(pk or ''),
            metadata={
                'checkpoint_id': payload.get('id'),
                'rollback_state': payload.get('rollback_state'),
            },
        )
        return Response(payload)
