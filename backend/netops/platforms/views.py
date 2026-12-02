"""平台注册与版本接口。"""
from __future__ import annotations

from rest_framework import status as http_status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsConflict, NetopsServiceViewSet, translate_engine_exception

from . import action_templates, librenms, services


class LibreNMSUnavailableAPI(APIException):
    status_code = http_status.HTTP_502_BAD_GATEWAY
    default_detail = 'LibreNMS 实例不可用。'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except librenms.LibreNMSUnavailable as exc:
        raise LibreNMSUnavailableAPI(str(exc)) from exc
    except services.PlatformDetectError as exc:
        raise _detect_api_error(exc) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if getattr(exc, 'status_code', None) == 409:
            raise NetopsConflict(str(exc)) from exc
        raise translate_engine_exception(exc) from exc


def _detect_api_error(exc):
    """保留识别错误的中文文案与状态码（含 502），不走通用引擎错误掩盖。"""
    error = APIException(str(exc) or '设备平台识别失败，请稍后重试')
    error.status_code = int(getattr(exc, 'status_code', 400) or 400)
    return error


def _require_manage(request):
    from rest_framework.exceptions import PermissionDenied

    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.platform.manage']):
        raise PermissionDenied('没有管理平台动作模板的权限。')


def _summary_text(payload, *keys):
    payload = payload if isinstance(payload, dict) else {}
    for key in keys:
        value = payload.get(key)
        if value:
            return str(value)
    return ''


class PlatformRegistryViewSet(NetopsServiceViewSet):
    """注册表级只读接口与动作预览。"""

    netops_module = 'platforms'
    rbac_permissions = {
        'capabilities': 'netops.platform.view',
        'migration_preview': 'netops.platform.view',
        'identification_conflicts': 'netops.platform.view',
        'action_preview': 'netops.platform.manage',
        'action_execute': 'netops.platform.manage',
        'action_batch_execute': 'netops.platform.manage',
        'action_templates': 'netops.platform.view',
        'action_template_detail': 'netops.platform.view',
        'device_action_runs': 'netops.platform.view',
        'identify': 'netops.platform.view',
        'device_identify': 'netops.platform.view',
        'device_platform_detect': 'netops.platform.view',
        'device_bind': 'netops.platform.manage',
    }

    @action(detail=False, methods=['get'])
    def capabilities(self, request):
        return Response(_run(services.capabilities))

    @action(detail=False, methods=['get'], url_path='migration-preview')
    def migration_preview(self, request):
        return Response(
            _run(services.preview_platform_migration, self.netops_user())
        )

    @action(detail=False, methods=['get'], url_path='identification-conflicts')
    def identification_conflicts(self, request):
        status = _run(services.conflict_status, request.query_params.get('status'))
        limit = _run(services.conflict_limit, request.query_params.get('limit'))
        payload = _run(
            services.list_identification_conflicts,
            self.netops_user(),
            status,
            limit,
        )
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=False, methods=['post'], url_path='actions/preview')
    def action_preview(self, request):
        payload = _run(
            services.preview_platform_action, request.data or {}, self.netops_user()
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='actions/execute')
    def action_execute(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(services.execute_action, data, self.netops_user())
        mirror_event(
            request=request,
            action='platform.action.execute',
            title=f'执行平台动作 {data.get("action_code") or ""}',
            summary='成功' if payload.get('success') else str(payload.get('error') or '失败'),
            resource_type='netops_device',
            resource_id=str(data.get('device_id') or ''),
            severity='warning',
            metadata={
                'action_code': data.get('action_code'),
                'record_count': len(payload.get('records') or []),
                'parse_status': payload.get('parse_status'),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='action-templates')
    def action_templates(self, request):
        if request.method == 'POST':
            _require_manage(request)
            result = _run(
                action_templates.create_template,
                self.netops_user(),
                request.data or {},
            )
            mirror_event(
                request=request,
                action='platform.action_template.add',
                title=f'新增动作参数模板 {result.get("name")}',
                resource_type='netops_platform_action_template',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
            )
            return Response(result, status=http_status.HTTP_201_CREATED)
        payload = _run(
            action_templates.list_templates,
            request.query_params.get('search') or '',
            request.query_params.get('action_code') or '',
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['get', 'put', 'patch', 'delete'],
        url_path=r'action-templates/(?P<template_id>[^/]+)',
    )
    def action_template_detail(self, request, template_id=None):
        if request.method == 'GET':
            result = _run(action_templates.get_template, template_id)
            if not result:
                from rest_framework.exceptions import NotFound

                raise NotFound('参数模板不存在。')
            return Response(result)
        _require_manage(request)
        if request.method == 'DELETE':
            result = _run(action_templates.delete_template, template_id, self.netops_user())
            mirror_event(
                request=request,
                action='platform.action_template.del',
                title=f'删除动作参数模板 {result.get("id")}',
                resource_type='netops_platform_action_template',
                resource_id=template_id,
            )
            return Response(result)
        result = _run(
            action_templates.update_template,
            template_id,
            self.netops_user(),
            request.data or {},
        )
        mirror_event(
            request=request,
            action='platform.action_template.edit',
            title=f'更新动作参数模板 {result.get("name")}',
            resource_type='netops_platform_action_template',
            resource_id=template_id,
            resource_name=result.get('name', ''),
        )
        return Response(result)

    @action(detail=False, methods=['post'], url_path='actions/batch')
    def action_batch_execute(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        payload = _run(
            action_templates.batch_execute, data, self.netops_user(),
        )
        mirror_event(
            request=request,
            action='platform.action.batch_execute',
            title=f'批量执行平台动作 {payload.get("action_code")}',
            summary=f"成功 {payload['succeeded']} 台，失败 {payload['failed']} 台",
            resource_type='netops_platform_action_template'
            if payload.get('template_id') else 'netops_device',
            resource_id=str(payload.get('template_id') or ''),
            severity='warning',
            metadata={
                'action_code': payload.get('action_code'),
                'device_count': len(payload.get('items') or []),
            },
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['get'],
        url_path=r'devices/(?P<device_id>[^/.]+)/action-runs',
    )
    def device_action_runs(self, request, device_id=None):
        limit = request.query_params.get('limit') or 20
        return Response(
            _run(
                services.action_runs,
                device_id,
                self.netops_user(),
                limit=limit,
            )
        )

    @action(detail=False, methods=['post'])
    def identify(self, request):
        payload = _run(
            services.identify_observations, request.data or {}, self.netops_user()
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'devices/(?P<device_id>[^/.]+)/identify',
    )
    def device_identify(self, request, device_id=None):
        payload = _run(
            services.identify_device, device_id, request.data or {}, self.netops_user()
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'devices/(?P<device_id>[^/.]+)/platform-detect',
    )
    def device_platform_detect(self, request, device_id=None):
        payload = _run(
            services.detect_platform_device,
            device_id,
            request.data or {},
            self.netops_user(),
        )
        return Response(payload)

    @action(
        detail=False,
        methods=['post'],
        url_path=r'devices/(?P<device_id>[^/.]+)/bind',
    )
    def device_bind(self, request, device_id=None):
        payload = _run(
            services.bind_device, device_id, request.data or {}, self.netops_user()
        )
        profile = payload.get('platform_profile') or {}
        profile_id = str(profile.get('id') or payload.get('platform_profile_id') or '')
        mirror_event(
            request=request,
            action='platform.device.bind',
            title=f'绑定设备平台档案 {device_id}',
            summary=profile_id,
            resource_type='netops_device',
            resource_id=str(device_id),
            resource_name=str(payload.get('hostname') or device_id),
            metadata={'platform_profile_id': profile_id},
        )
        return Response(payload)


class PlatformProfileViewSet(NetopsServiceViewSet):
    netops_module = 'platforms'
    rbac_permissions = {
        'list': 'netops.platform.view',
        'retrieve': 'netops.platform.view',
        'create': 'netops.platform.manage',
        'update': 'netops.platform.manage',
        'partial_update': 'netops.platform.manage',
        'destroy': 'netops.platform.manage',
        'actions': 'netops.platform.view',
        'health': 'netops.platform.view',
        'releases': 'netops.platform.manage',
        'rollback': 'netops.platform.publish',
    }

    def list(self, request):
        payload = _run(services.list_profiles, self.netops_user())
        return Response({'items': payload, 'total': len(payload)})

    def retrieve(self, request, pk=None):
        return Response(_run(services.get_profile, pk, self.netops_user()))

    def create(self, request):
        payload = _run(services.create_profile, request.data or {}, self.netops_user())
        mirror_event(
            request=request,
            action='platform.profile.create',
            title=f'创建平台档案 {_summary_text(payload, "platform_code", "id")}',
            summary=_summary_text(payload, 'name_zh', 'name_en'),
            resource_type='netops_platform_profile',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'platform_code'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(
            services.update_profile, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.profile.update',
            title=f'更新平台档案 {_summary_text(payload, "platform_code", "id")}',
            summary=_summary_text(payload, 'name_zh', 'name_en'),
            resource_type='netops_platform_profile',
            resource_id=pk,
            resource_name=_summary_text(payload, 'platform_code'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        payload = _run(services.delete_profile, pk, self.netops_user())
        mirror_event(
            request=request,
            action='platform.profile.archive',
            title=f'归档平台档案 {pk}',
            summary='平台档案已归档',
            resource_type='netops_platform_profile',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='health')
    def health(self, request, pk=None):
        hours = _run(services.range_hours, request.query_params.get('range_hours'))
        return Response(_run(services.get_profile_health, pk, self.netops_user(), hours))

    @action(detail=True, methods=['get'], url_path='actions')
    def actions(self, request, pk=None):
        payload = _run(
            services.list_release_actions,
            pk,
            self.netops_user(),
            request.query_params.get('release_id'),
        )
        return Response({'items': payload, 'total': len(payload)})

    @action(detail=True, methods=['post'], url_path='releases')
    def releases(self, request, pk=None):
        payload = _run(
            services.create_release, pk, request.data or {}, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.release.create',
            title=f'平台 {pk} 创建草稿版本',
            summary=f'版本号 {_summary_text(payload, "release_number")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )
        return Response(payload, status=201)

    @action(detail=True, methods=['post'], url_path='rollback')
    def rollback(self, request, pk=None):
        release_id = str((request.data or {}).get('release_id') or '').strip()
        payload = _run(
            services.rollback_profile, pk, release_id, self.netops_user()
        )
        mirror_event(
            request=request,
            action='platform.release.rollback',
            title=f'平台 {pk} 回滚版本',
            summary=f'目标版本 {_summary_text(payload, "release_number", "id")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )
        return Response(payload)


class PlatformReleaseViewSet(NetopsServiceViewSet):
    netops_module = 'platforms'
    rbac_permissions = {
        'destroy': 'netops.platform.manage',
        'validate': 'netops.platform.manage',
        'submit': 'netops.platform.manage',
        'withdraw': 'netops.platform.manage',
        'approve': 'netops.platform.publish',
        'reject': 'netops.platform.publish',
        'publish': 'netops.platform.publish',
        'update_action': 'netops.platform.manage',
    }

    def _mirror(self, request, action_code, title, payload):
        mirror_event(
            request=request,
            action=f'platform.release.{action_code}',
            title=title,
            summary=f'版本 {_summary_text(payload, "release_number", "id")}',
            resource_type='netops_platform_release',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'release_number'),
        )

    def destroy(self, request, pk=None):
        payload = _run(services.delete_release, pk, self.netops_user())
        self._mirror(request, 'delete', f'删除平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def validate(self, request, pk=None):
        payload = _run(services.validate_release, pk, self.netops_user())
        mirror_event(
            request=request,
            action='platform.release.validate',
            title=f'校验平台版本 {pk}',
            summary='校验通过' if payload.get('valid') else '校验未通过',
            result='success' if payload.get('valid') else 'failure',
            resource_type='netops_platform_release',
            resource_id=pk,
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'submit', self.netops_user()
        )
        self._mirror(request, 'submit', f'提交平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def withdraw(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'withdraw', self.netops_user()
        )
        self._mirror(request, 'withdraw', f'撤回平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'approve', self.netops_user()
        )
        self._mirror(request, 'approve', f'批准平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        reason = _run(services.reject_reason, request.data or {})
        payload = _run(
            services.transition_release, pk, 'reject', self.netops_user(), reason
        )
        self._mirror(request, 'reject', f'驳回平台版本 {pk}', payload)
        return Response(payload)

    @action(detail=True, methods=['post'])
    def publish(self, request, pk=None):
        payload = _run(
            services.transition_release, pk, 'publish', self.netops_user()
        )
        self._mirror(request, 'publish', f'发布平台版本 {pk}', payload)
        return Response(payload)

    @action(
        detail=True,
        methods=['put'],
        url_path=r'actions/(?P<action_code>[^/.]+)',
    )
    def update_action(self, request, pk=None, action_code=None):
        payload = _run(
            services.update_release_action,
            pk,
            action_code,
            request.data or {},
            self.netops_user(),
        )
        mirror_event(
            request=request,
            action='platform.release.action.update',
            title=f'平台版本 {pk} 更新动作 {action_code}',
            summary=_summary_text(payload, 'command'),
            resource_type='netops_platform_release',
            resource_id=pk,
            resource_name=action_code,
        )
        return Response(payload)

class LibreNMSInstanceViewSet(NetopsServiceViewSet):
    """LibreNMS 原生实例管理。"""

    netops_module = 'platforms'
    rbac_permissions = {
        'list': 'netops.platform.view',
        'retrieve': 'netops.platform.view',
        'devices': 'netops.platform.view',
        'alerts': 'netops.platform.view',
        'sync_alerts': 'netops.platform.manage',
        'health': 'netops.platform.manage',
        'wireless': 'netops.platform.view',
        'sync_wireless': 'netops.platform.manage',
        'create': 'netops.platform.manage',
        'update': 'netops.platform.manage',
        'partial_update': 'netops.platform.manage',
        'destroy': 'netops.platform.manage',
    }

    def list(self, request):
        return Response(_run(librenms.list_instances))

    def retrieve(self, request, pk=None):
        return Response(_run(librenms.get_instance, pk))

    def create(self, request):
        payload = _run(librenms.create_instance, request.data or {})
        mirror_event(
            request=request,
            action='librenms.instance.create',
            title=f'创建 LibreNMS 实例 {_summary_text(payload, "display_name", "id")}',
            resource_type='netops_librenms_instance',
            resource_id=str(payload.get('id') or ''),
            resource_name=_summary_text(payload, 'display_name'),
        )
        return Response(payload, status=201)

    def update(self, request, pk=None):
        payload = _run(librenms.update_instance, pk, request.data or {})
        mirror_event(
            request=request,
            action='librenms.instance.update',
            title=f'更新 LibreNMS 实例 {_summary_text(payload, "display_name", "id")}',
            resource_type='netops_librenms_instance',
            resource_id=str(payload.get('id') or pk or ''),
            resource_name=_summary_text(payload, 'display_name'),
        )
        return Response(payload)

    def partial_update(self, request, pk=None):
        return self.update(request, pk=pk)

    def destroy(self, request, pk=None):
        force = request.query_params.get('force')
        if force is None and isinstance(request.data, dict):
            force = request.data.get('force')
        payload = _run(librenms.delete_instance, pk, force=force)
        mirror_event(
            request=request,
            action='librenms.instance.delete',
            title=f'删除 LibreNMS 实例 {pk}',
            summary=f'同时删除 {payload.get("bindings_deleted", 0)} 个设备绑定',
            resource_type='netops_librenms_instance',
            resource_id=str(pk),
            severity='warning',
            metadata={'bindings_deleted': payload.get('bindings_deleted', 0)},
        )
        return Response(payload)

    @action(detail=True, methods=['get'], url_path='wireless')
    def wireless(self, request, pk=None):
        return Response(
            _run(librenms.list_wireless_controllers, pk, request.query_params)
        )

    @action(detail=True, methods=['post'], url_path='wireless/sync')
    def sync_wireless(self, request, pk=None):
        payload = _run(librenms.sync_wireless_controllers, pk)
        mirror_event(
            request=request,
            action='librenms.wireless.sync',
            title=f'同步 LibreNMS 无线控制器 {payload.get("display_name") or pk}',
            summary=(
                f'控制器 {payload.get("controllers", 0)}，新增 {payload.get("created", 0)}，'
                f'移除 {payload.get("removed", 0)}'
            ),
            resource_type='netops_librenms_instance',
            resource_id=str(pk),
            resource_name=str(payload.get('display_name') or ''),
            metadata={
                'controllers': payload.get('controllers', 0),
                'created': payload.get('created', 0),
                'removed': payload.get('removed', 0),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['post'], url_path='health')
    def health(self, request, pk=None):
        payload = _run(librenms.check_instance_health, pk)
        instance = payload.get('instance') or {}
        mirror_event(
            request=request,
            action='librenms.instance.health_check',
            title=f'LibreNMS 健康检查 {_summary_text(instance, "display_name")}',
            summary=str(payload.get('state') or ''),
            resource_type='netops_librenms_instance',
            resource_id=str(instance.get('id') or pk or ''),
            resource_name=_summary_text(instance, 'display_name'),
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def devices(self, request, pk=None):
        return Response(
            _run(librenms.list_native_devices, pk, request.query_params)
        )

    @action(detail=True, methods=['get'])
    def alerts(self, request, pk=None):
        return Response(
            _run(
                librenms.list_instance_alerts,
                pk,
                page=request.query_params.get('page') or 1,
                page_size=request.query_params.get('page_size') or 20,
                status=request.query_params.get('status') or '',
            )
        )

    @action(detail=True, methods=['post'], url_path='alerts/sync')
    def sync_alerts(self, request, pk=None):
        payload = _run(librenms.sync_alerts, pk, self.netops_user())
        mirror_event(
            request=request,
            action='librenms.alerts.sync',
            title=f'同步 LibreNMS 告警 {_summary_text(payload, "display_name", "instance_id")}',
            summary=f'活动 {payload.get("active", 0)}，新增 {payload.get("created", 0)}，恢复 {payload.get("resolved", 0)}',
            resource_type='netops_librenms_instance',
            resource_id=str(pk or ''),
            resource_name=_summary_text(payload, 'display_name'),
        )
        return Response(payload)


class LibreNMSBindingViewSet(NetopsServiceViewSet):
    """LibreNMS 设备绑定。"""

    netops_module = 'platforms'
    rbac_permissions = {
        'list': 'netops.platform.view',
        'upsert': 'netops.platform.manage',
        'disable': 'netops.platform.manage',
        'bulk': 'netops.platform.manage',
        'bulk_disable': 'netops.platform.manage',
    }

    def list(self, request):
        return Response(_run(librenms.list_bindings, request.query_params))

    @action(detail=False, methods=['post'])
    def upsert(self, request):
        data = request.data or {}
        device_id = str(data.get('device_id') or '').strip()
        if not device_id:
            raise ValidationError('device_id 必填')
        payload = _run(librenms.upsert_binding, device_id, data)
        mirror_event(
            request=request,
            action='librenms.binding.upsert',
            title=f'绑定 LibreNMS 设备 {device_id}',
            summary=str(payload.get('librenms_device_id') or ''),
            resource_type='netops_librenms_binding',
            resource_id=str(payload.get('id') or ''),
            resource_name=str(payload.get('librenms_hostname') or ''),
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def disable(self, request):
        device_id = str((request.data or {}).get('device_id') or '').strip()
        if not device_id:
            raise ValidationError('device_id 必填')
        payload = _run(librenms.disable_binding, device_id)
        mirror_event(
            request=request,
            action='librenms.binding.disable',
            title=f'停用 LibreNMS 绑定 {device_id}',
            resource_type='netops_librenms_binding',
            resource_id=device_id,
        )
        return Response(payload)

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        payload = _run(librenms.bulk_upsert_bindings, request.data or {})
        mirror_event(
            request=request,
            action='librenms.binding.bulk',
            title='批量绑定 LibreNMS 设备',
            summary=(
                f'成功 {payload.get("succeeded", 0)}，失败 {payload.get("failed", 0)}'
            ),
            resource_type='netops_librenms_binding',
            resource_id='bulk',
            severity='warning' if payload.get('failed') else 'info',
            metadata={
                'total': payload.get('total', 0),
                'succeeded': payload.get('succeeded', 0),
                'failed': payload.get('failed', 0),
            },
        )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='bulk/disable')
    def bulk_disable(self, request):
        payload = _run(librenms.bulk_disable_bindings, request.data or {})
        mirror_event(
            request=request,
            action='librenms.binding.bulk_disable',
            title='批量停用 LibreNMS 绑定',
            summary=(
                f'成功 {payload.get("succeeded", 0)}，失败 {payload.get("failed", 0)}'
            ),
            resource_type='netops_librenms_binding',
            resource_id='bulk',
            severity='warning' if payload.get('failed') else 'info',
            metadata={
                'total': payload.get('total', 0),
                'succeeded': payload.get('succeeded', 0),
                'failed': payload.get('failed', 0),
            },
        )
        return Response(payload)

class LibreNMSRuleViewSet(NetopsServiceViewSet):
    """LibreNMS 设备识别规则同步与查询。"""

    netops_module = 'platforms'
    rbac_permissions = {
        'list': 'netops.platform.view',
        'status': 'netops.platform.view',
        'sync': 'netops.platform.manage',
    }

    def list(self, request):
        return Response(
            _run(
                librenms.list_rules,
                page=request.query_params.get('page') or 1,
                page_size=request.query_params.get('page_size') or 20,
                search=request.query_params.get('search') or request.query_params.get('q') or '',
                status=request.query_params.get('status') or '',
                vendor=request.query_params.get('vendor') or '',
            )
        )

    @action(detail=False, methods=['get'])
    def status(self, request):
        return Response(_run(librenms.rules_status))

    @action(detail=False, methods=['post'])
    def sync(self, request):
        payload = _run(librenms.sync_rules)
        mirror_event(
            request=request,
            action='librenms.rules.sync',
            title='同步 LibreNMS 设备识别规则',
            summary=f'导入 {payload.get("imported", 0)} 条，提交 {payload.get("source_commit", "")}',
            resource_type='netops_librenms_rules',
            resource_id=str(payload.get('source_commit') or ''),
        )
        return Response(payload)
