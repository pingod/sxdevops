"""告警邮件通道（SMTP）配置档案接口。

上游对应 ``/alerts/notification-channels/email/profiles`` 一组端点；
本仓库把档案挂在 ``/api/netops/alert-email-profiles/``，避免与既有
``notification-channels``（Webhook 渠道）的语义混用。连通性测试与测试发信
只由管理员显式触发，且不在 GET 请求里产生任何外发。
"""
from __future__ import annotations

from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import email_profile_ops


class EmailTestFailed(APIException):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = '邮件通道测试失败，请检查服务器地址、端口与凭据。'
    default_code = 'email_channel_test_failed'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except APIException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _payload(request):
    return dict(request.data) if isinstance(request.data, dict) else {}


def _actor(request):
    return {'username': getattr(request.user, 'username', '') or 'system'}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _test_result(result, label):
    result = result if isinstance(result, dict) else {}
    if result.get('success'):
        return result
    code = str(result.get('error_code') or 'smtp_error')
    raise EmailTestFailed(f'{label}失败（{code}）。')


class AlertEmailProfileViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.alert.view',)
    required_write_permissions = ('netops.alert.manage',)
    rbac_permissions = {
        'list': 'netops.alert.view',
        'retrieve': 'netops.alert.view',
        'recipients': 'netops.alert.manage',
        'create': 'netops.alert.manage',
        'update': 'netops.alert.manage',
        'partial_update': 'netops.alert.manage',
        'destroy': 'netops.alert.manage',
        'enabled': 'netops.alert.manage',
        'test_connection': 'netops.alert.manage',
        'test_email': 'netops.alert.manage',
    }

    def list(self, request):
        with engine_connection() as conn:
            return Response(_run(email_profile_ops.list_profiles, conn))

    def retrieve(self, request, pk=None):
        with engine_connection() as conn:
            return Response(_run(email_profile_ops.get_profile, conn, pk))

    def create(self, request):
        with engine_connection() as conn:
            result = _run(
                email_profile_ops.save_profile, conn, _payload(request), user=_actor(request),
            )
        mirror_event(
            request,
            action='netops.alert.email_profile.create',
            title=f"新建邮件通道 {result.get('display_name') or ''}",
            resource_type='netops.alert.email_profile',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('display_name') or ''),
            metadata={'enabled': bool(result.get('enabled'))},
        )
        return Response(result, status=status.HTTP_201_CREATED)

    def update(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(
                email_profile_ops.save_profile,
                conn, _payload(request), profile_id=pk, user=_actor(request),
            )
        mirror_event(
            request,
            action='netops.alert.email_profile.update',
            title=f"更新邮件通道 {result.get('display_name') or ''}",
            resource_type='netops.alert.email_profile',
            resource_id=str(result.get('id') or pk or ''),
            resource_name=str(result.get('display_name') or ''),
            metadata={'enabled': bool(result.get('enabled'))},
        )
        return Response(result)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        with engine_connection() as conn:
            result = _run(email_profile_ops.delete_profile, conn, pk)
        mirror_event(
            request,
            action='netops.alert.email_profile.delete',
            title=f"删除邮件通道 {result.get('display_name') or ''}",
            resource_type='netops.alert.email_profile',
            resource_id=str(result.get('id') or pk or ''),
            resource_name=str(result.get('display_name') or ''),
        )
        return Response(result)

    @action(
        detail=True, methods=['post'], url_path='enabled',
    )
    def enabled(self, request, pk=None):
        payload = _payload(request)
        if not isinstance(payload.get('enabled'), bool):
            raise ValidationError('enabled 必须是布尔值。')
        with engine_connection() as conn:
            result = _run(
                email_profile_ops.set_enabled,
                conn, pk, payload['enabled'], user=_actor(request),
            )
        mirror_event(
            request,
            action='netops.alert.email_profile.enabled',
            title=(
                f"{'启用' if payload['enabled'] else '停用'}邮件通道 "
                f"{result.get('display_name') or ''}"
            ),
            resource_type='netops.alert.email_profile',
            resource_id=str(result.get('id') or pk or ''),
            resource_name=str(result.get('display_name') or ''),
            metadata={'enabled': payload['enabled']},
        )
        return Response(result)

    @action(detail=True, methods=['post'], url_path='test-connection')
    def test_connection(self, request, pk=None):
        from netops.engine.services import notification_service

        with engine_connection() as conn:
            row = _run(email_profile_ops.get_raw_profile, conn, pk)
        result = _test_result(
            _run(notification_service.test_smtp_connection, row),
            '邮件通道连通性测试',
        )
        return Response({
            'success': True,
            'connected': bool(result.get('connected')),
            'authenticated': bool(result.get('authenticated')),
        })

    @action(detail=True, methods=['post'], url_path='test')
    def test_email(self, request, pk=None):
        from netops.engine.services import notification_service

        payload = _payload(request)
        recipient = str(payload.get('recipient') or '').strip()
        if recipient and not email_profile_ops.EMAIL_RE.fullmatch(recipient):
            raise ValidationError('recipient 必须是合法邮箱。')
        if not recipient:
            recipient = str(getattr(request.user, 'email', '') or '').strip()
        if not email_profile_ops.EMAIL_RE.fullmatch(recipient):
            raise ValidationError('当前账号未配置邮箱，请填写 recipient。')

        with engine_connection() as conn:
            row = _run(email_profile_ops.get_raw_profile, conn, pk)
        alert = {
            'title': '网络运维邮件通道测试',
            'message': (
                f'用户 {getattr(request.user, "username", "") or "operator"} '
                '触发了 SMTP 配置测试。'
            ),
            'first_occurrence': _now(),
            'last_occurrence': _now(),
        }
        result = _test_result(
            _run(notification_service.send_email, row, [recipient], alert, test_mode=True),
            '邮件通道测试发信',
        )
        mirror_event(
            request,
            action='netops.alert.email_profile.test',
            title='测试发送邮件通道',
            resource_type='netops.alert.email_profile',
            resource_id=str(pk or ''),
            metadata={'recipient_count': int(result.get('recipient_count') or 1)},
        )
        return Response({
            'success': True,
            'recipient_count': int(result.get('recipient_count') or 1),
        })

    @action(detail=False, methods=['get'], url_path='recipients')
    def recipients(self, request):
        with engine_connection() as conn:
            return Response(_run(email_profile_ops.list_recipients, conn))
