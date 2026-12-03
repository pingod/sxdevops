"""告警规则、通知静默与维护窗口接口。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core import notification_settings
from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import alert_config_service, alert_rule_insights, notification_channels


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        if isinstance(exc, ValueError) and 'not found' in message.lower():
            raise NotFound(message) from exc
        raise translate_engine_exception(exc) from exc


def _page(request, default_size=20):
    try:
        page = max(1, int(request.query_params.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(request.query_params.get('page_size') or default_size)
    except (TypeError, ValueError):
        page_size = default_size
    return page, max(1, min(page_size, 100))


def _require_manage(request):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.alert.manage']):
        raise PermissionDenied('没有管理网络告警配置的权限。')


def _rules_service():
    from netops.engine.services import alert_rule_service

    return alert_rule_service


def _ensure_rule_settings():
    with engine_connection() as conn:
        alert_config_service.ensure_rule_settings(conn)


def _windows_service():
    from netops.engine.services import alert_maintenance_service

    return alert_maintenance_service


class NotificationChannelViewSet(NetopsServiceViewSet):
    """全局通知渠道配置：飞书、钉钉、企业微信 Webhook。"""

    netops_module = 'monitoring'
    lookup_field = 'platform'
    lookup_value_regex = r'[a-z0-9_-]+'
    rbac_permissions = {
        'list': 'netops.monitoring.view',
        'retrieve': 'netops.monitoring.view',
        'create': 'netops.monitoring.manage',
        'update': 'netops.monitoring.manage',
        'partial_update': 'netops.monitoring.manage',
        'destroy': 'netops.monitoring.manage',
    }

    def list(self, request):
        return Response(_run(notification_channels.list_channels))

    def retrieve(self, request, platform=None):
        return Response(_run(notification_channels.get_channel, platform))

    def create(self, request):
        platform = (request.data or {}).get('platform')
        payload = _run(
            notification_channels.save_channel,
            platform, request.data or {}, request.user,
        )
        mirror_event(
            request,
            action='notification.channel.save',
            title=f"保存通知渠道 {payload.get('label') or platform}",
            resource_type='netops_notification_channel',
            resource_id=str(payload.get('platform') or ''),
            metadata={'enabled': bool(payload.get('enabled'))},
        )
        return Response(payload, status=status.HTTP_201_CREATED)

    def update(self, request, platform=None):
        payload = _run(
            notification_channels.save_channel,
            platform, request.data or {}, request.user,
        )
        mirror_event(
            request,
            action='notification.channel.save',
            title=f"保存通知渠道 {payload.get('label') or platform}",
            resource_type='netops_notification_channel',
            resource_id=str(payload.get('platform') or ''),
            metadata={'enabled': bool(payload.get('enabled'))},
        )
        return Response(payload)

    def partial_update(self, request, platform=None):
        return self.update(request, platform=platform)

    def destroy(self, request, platform=None):
        _run(notification_channels.delete_channel, platform)
        mirror_event(
            request,
            action='notification.channel.delete',
            title=f'删除通知渠道 {platform}',
            resource_type='netops_notification_channel',
            resource_id=str(platform or ''),
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class AlertConfigViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.alert.view',)

    # ----- 告警规则 -----

    @action(detail=False, methods=['get', 'post'], url_path='rules')
    def rules(self, request):
        service = _rules_service()
        if request.method == 'POST':
            _require_manage(request)
            payload = dict(request.data)
            payload.setdefault('created_by', request.user.username)
            if not payload.get('notification_channels'):
                host_rule = str(payload.get('metric_type') or '').startswith('host_')
                payload['notification_channels'] = ['workspace'] if host_rule else ['feishu']
            _ensure_rule_settings()
            result = _run(service.create_rule, payload, alert_config_service.DEFAULT_TENANT_ID)
            mirror_event(
                request,
                action='netops.alert.rule.create',
                title=f"新增告警规则 {result.get('name')}",
                resource_type='netops.alert.rule',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        page, page_size = _page(request)
        result = _run(
            service.list_rules_paginated,
            search=str(request.query_params.get('search') or ''),
            enabled=str(request.query_params.get('enabled') or 'all'),
            metric_type=str(request.query_params.get('metric_type') or 'all'),
            category=str(request.query_params.get('category') or 'all'),
            page=page,
            page_size=page_size,
            tenant_id=alert_config_service.DEFAULT_TENANT_ID,
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='rule-catalog')
    def rule_catalog(self, request):
        service = _rules_service()
        return Response(_run(service.list_alert_metric_collections))

    @action(detail=False, methods=['get', 'put'], url_path='notification-settings')
    def notification_settings(self, request):
        if request.method == 'GET':
            return Response(_run(notification_settings.get_notification_settings))
        _require_manage(request)
        payload = _run(
            notification_settings.save_notification_settings,
            request.data or {}, request.user,
        )
        mirror_event(
            request,
            action='netops.notification.settings.update',
            title='更新全局自动通知开关',
            resource_type='netops.notification.settings',
            resource_id='platform',
            metadata={'automatic_enabled': bool(payload.get('automatic_enabled'))},
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='rules/batch-toggle')
    def batch_toggle(self, request):
        from . import alert_rule_batch_ops

        _require_manage(request)
        payload = request.data if isinstance(request.data, dict) else {}
        if not isinstance(payload.get('enabled'), bool):
            raise ValidationError('enabled 必须是布尔值。')
        result = _run(
            alert_rule_batch_ops.batch_toggle,
            payload.get('rule_ids'),
            payload['enabled'],
            request.user.username,
        )
        mirror_event(
            request,
            action='netops.alert.rule.batch_toggle',
            title=f"{'批量启用' if payload['enabled'] else '批量停用'}告警规则",
            resource_type='netops.alert.rule',
            resource_id='batch',
            metadata={
                'updated_count': result.get('updated_count'),
                'unchanged_count': result.get('unchanged_count'),
                'skipped_count': result.get('skipped_count'),
            },
        )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='rules/batch-delete')
    def batch_delete(self, request):
        from . import alert_rule_batch_ops

        _require_manage(request)
        payload = request.data if isinstance(request.data, dict) else {}
        result = _run(
            alert_rule_batch_ops.batch_delete, payload.get('rule_ids'),
        )
        mirror_event(
            request,
            action='netops.alert.rule.batch_delete',
            title='批量删除告警规则',
            resource_type='netops.alert.rule',
            resource_id='batch',
            metadata={
                'deleted_count': result.get('deleted_count'),
                'skipped_count': result.get('skipped_count'),
            },
        )
        return Response(result)

    @action(
        detail=False, methods=['get', 'put', 'patch', 'delete'],
        url_path=r'rules/(?P<rule_id>(?!batch-)[^/]+)',
    )
    def rule_detail(self, request, rule_id=None):
        service = _rules_service()
        if request.method == 'GET':
            result = _run(
                service.get_rule, rule_id, alert_config_service.DEFAULT_TENANT_ID,
            )
            if not result:
                raise NotFound('告警规则不存在。')
            return Response(result)
        _require_manage(request)
        if request.method == 'DELETE':
            _run(service.delete_rule, rule_id, alert_config_service.DEFAULT_TENANT_ID)
            mirror_event(
                request,
                action='netops.alert.rule.delete',
                title='删除告警规则',
                resource_type='netops.alert.rule',
                resource_id=rule_id,
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        payload = dict(request.data)
        payload.setdefault('updated_by', request.user.username)
        _ensure_rule_settings()
        result = _run(
            service.update_rule, rule_id, payload,
            alert_config_service.DEFAULT_TENANT_ID,
        )
        mirror_event(
            request,
            action='netops.alert.rule.update',
            title=f"更新告警规则 {result.get('name')}",
            resource_type='netops.alert.rule',
            resource_id=rule_id,
            resource_name=result.get('name', ''),
        )
        return Response(result)

    # ----- 通知静默 -----

    @action(detail=False, methods=['get', 'post'], url_path='silences')
    def silences(self, request):
        if request.method == 'POST':
            _require_manage(request)
            with engine_connection() as conn:
                try:
                    result = alert_config_service.create_silence(
                        conn, request.data, request.user.username,
                    )
                except Exception as exc:  # noqa: BLE001
                    raise translate_engine_exception(exc) from exc
            mirror_event(
                request,
                action='netops.alert.silence.create',
                title=f"新增告警静默 {result.get('reason')}",
                resource_type='netops.alert.silence',
                resource_id=result.get('id', ''),
                resource_name=result.get('reason', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        try:
            limit = max(1, min(int(request.query_params.get('limit') or 100), 500))
        except (TypeError, ValueError):
            limit = 100
        with engine_connection() as conn:
            try:
                result = alert_config_service.list_silences(
                    conn, str(request.query_params.get('status') or 'active'), limit,
                )
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(result)

    @action(detail=False, methods=['post'], url_path='silences/evaluate')
    def evaluate_silence(self, request):
        with engine_connection() as conn:
            try:
                result = alert_config_service.evaluate_silence(conn, request.data.get('alert'))
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'silences/(?P<silence_id>[^/]+)/expire',
    )
    def expire_silence(self, request, silence_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            try:
                result = alert_config_service.expire_silence(conn, silence_id)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.alert.silence.expire',
            title='结束告警静默',
            resource_type='netops.alert.silence',
            resource_id=silence_id,
        )
        return Response(result)

    # ----- 维护窗口 -----

    @action(detail=False, methods=['get', 'post'], url_path='maintenance-windows')
    def maintenance_windows(self, request):
        service = _windows_service()
        if request.method == 'POST':
            _require_manage(request)
            payload = dict(request.data)
            payload.setdefault('created_by', request.user.username)
            result = _run(service.create_window, payload)
            mirror_event(
                request,
                action='netops.alert.window.create',
                title=f"新增维护窗口 {result.get('name')}",
                resource_type='netops.alert.maintenance_window',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        page, page_size = _page(request)
        result = _run(
            service.list_windows_paginated,
            status=str(request.query_params.get('status') or 'all'),
            search=str(request.query_params.get('search') or ''),
            page=page,
            page_size=page_size,
        )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='maintenance-window-preview')
    def preview_window(self, request):
        result = _run(_windows_service().preview_matches, request.data)
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'maintenance-windows/(?P<window_id>[^/]+)/cancel',
    )
    def cancel_window(self, request, window_id=None):
        _require_manage(request)
        _run(_windows_service().cancel_window, window_id)
        mirror_event(
            request,
            action='netops.alert.window.cancel',
            title='取消维护窗口',
            resource_type='netops.alert.maintenance_window',
            resource_id=window_id,
        )
        return Response({'success': True})

    @action(
        detail=False, methods=['delete'],
        url_path=r'maintenance-windows/(?P<window_id>[^/]+)',
    )
    def delete_window(self, request, window_id=None):
        _require_manage(request)
        _run(_windows_service().delete_window, window_id)
        mirror_event(
            request,
            action='netops.alert.window.delete',
            title='删除维护窗口',
            resource_type='netops.alert.maintenance_window',
            resource_id=window_id,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ----- 规则洞察（只读） -----

    def _insights_tenant(self):
        from netops.engine.core.tenant_policy import tenant_scope_for_user

        return tenant_scope_for_user(self.netops_user())

    @action(detail=False, methods=['get'], url_path='notification-groups')
    def notification_groups(self, request):
        payload = _run(
            alert_rule_insights.load_notification_groups, self._insights_tenant(),
        )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='scope-catalog')
    def scope_catalog(self, request):
        search = _run(alert_rule_insights.normalize_search, request.query_params.get('search'))
        device_ids = _run(
            alert_rule_insights.parse_device_ids, request.query_params.get('device_ids'),
        )
        with engine_connection() as conn:
            payload = _run(
                alert_rule_insights.load_scope_catalog,
                conn, self.netops_user(), search=search, device_ids=device_ids,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='rule-preview')
    def rule_preview(self, request):
        return Response(_run(alert_rule_insights.load_rule_preview))

    @action(detail=False, methods=['get'], url_path='rule-history')
    def rule_history(self, request):
        limit = _run(alert_rule_insights.parse_limit, request.query_params.get('limit'))
        rule_id = _run(alert_rule_insights.normalize_rule_id, request.query_params.get('rule_id'))
        payload = _run(
            alert_rule_insights.load_rule_history,
            limit=limit, rule_id=rule_id, tenant_id=self._insights_tenant(),
        )
        return Response(payload)
