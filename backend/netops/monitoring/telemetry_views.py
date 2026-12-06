"""Telemetry 与 SNMP 采集配置接口：查询、模板/订阅/采集器写入与计划预览。"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import (
    collector_compile_service,
    metric_profile_ops,
    oid_catalog_ops,
    plan_compile_test,
    snmp_module_ops,
    snmp_service,
    telemetry_publish_service,
    telemetry_simulate_ops,
)


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _payload(model_name, data):
    """把请求体交给引擎的 pydantic 校验模型，错误转成 DRF 400。"""
    from pydantic import ValidationError as PydanticValidationError

    from netops.engine.schemas import telemetry as telemetry_schemas

    model = getattr(telemetry_schemas, model_name)
    try:
        return model.model_validate(data)
    except PydanticValidationError as exc:
        messages = []
        for item in exc.errors(include_url=False):
            location = '.'.join(str(part) for part in item.get('loc') or ())
            messages.append(f'{location}: {item.get("msg")}' if location else item.get('msg'))
        raise ValidationError(messages or ['请求参数不合法。']) from exc


def _require_manage(request):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.monitoring.manage']):
        raise PermissionDenied('没有管理网络监控配置的权限。')


def _collector_endpoint_payload(payload):
    """端点校验只透出固定白名单字段，丢弃引擎可能追加的其他键。"""
    data = payload if isinstance(payload, dict) else {}
    raw_port = data.get('grpc_port')
    try:
        port = int(raw_port) if raw_port is not None else None
    except (TypeError, ValueError):
        port = None
    return {
        'collector_id': str(data.get('collector_id') or ''),
        'valid': bool(data.get('valid')),
        'target_address': str(data.get('target_address') or ''),
        'grpc_port': port,
        'endpoint_configured': bool(data.get('endpoint_configured')),
        'error_code': str(data.get('error_code') or ''),
        'message': str(data.get('message') or ''),
    }


def _publish_job_payload(payload):
    """发布任务详情只透出白名单字段，丢弃租户、幂等键与租约信息。"""
    data = payload if isinstance(payload, dict) else {}

    def _int(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    return {
        'id': str(data.get('id') or ''),
        'collector_id': str(data.get('collector_id') or ''),
        'device_config_id': str(data.get('device_config_id') or ''),
        'subscription_id': str(data.get('subscription_id') or ''),
        'action': str(data.get('action') or ''),
        'desired_version': _int(data.get('desired_version')),
        'state': str(data.get('state') or ''),
        'attempt': _int(data.get('attempt')),
        'error_code': str(data.get('error_code') or ''),
        'created_at': data.get('created_at') or '',
        'updated_at': data.get('updated_at') or '',
    }


def _device_validation_payload(payload):
    """设备配置预校验只透出白名单字段，丢弃引擎内部键。"""
    data = payload if isinstance(payload, dict) else {}

    def _int(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _num(value):
        try:
            number = float(value or 0)
        except (TypeError, ValueError):
            return 0
        return int(number) if number.is_integer() else number

    raw_fields = data.get('profile_match_fields')
    fields = [str(item) for item in raw_fields] if isinstance(raw_fields, list) else []
    raw_port = data.get('grpc_port')
    try:
        port = int(raw_port) if raw_port is not None else None
    except (TypeError, ValueError):
        port = None
    return {
        'valid': bool(data.get('valid')),
        'device_id': str(data.get('device_id') or ''),
        'profile_id': str(data.get('profile_id') or ''),
        'support_status': str(data.get('support_status') or ''),
        'estimated_series': _int(data.get('estimated_series')),
        'estimated_samples_per_second': _num(
            data.get('estimated_samples_per_second'),
        ),
        'allowed_source_count': _int(data.get('allowed_source_count')),
        'ready_to_collect': bool(data.get('ready_to_collect')),
        'state': str(data.get('state') or ''),
        'profile_match_state': str(data.get('profile_match_state') or ''),
        'profile_match_fields': fields,
        'version_confirmation_required': bool(
            data.get('version_confirmation_required'),
        ),
        'profile_match_message': str(data.get('profile_match_message') or ''),
        'device_source_address': str(data.get('device_source_address') or ''),
        'target_address': str(data.get('target_address') or ''),
        'grpc_port': port,
        'endpoint_configured': bool(data.get('endpoint_configured')),
    }


def _page(request, default_size=20):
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
    return page, max(1, min(page_size, 100))


class TelemetryViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    rbac_permissions = {
        'destroy': 'netops.monitoring.manage',
        'simulate': 'netops.monitoring.manage',
        'collector_endpoint_validate': 'netops.monitoring.manage',
        'device_validate': 'netops.monitoring.manage',
    }

    def _service(self):
        from netops.engine.services import telemetry_config_service

        return telemetry_config_service

    # ----- Telemetry 订阅 -----

    def list(self, request):
        page, page_size = _page(request)
        service = self._service()
        payload = _run(
            service.list_subscriptions, self.netops_user(), page, page_size,
        )
        return Response(payload)

    def retrieve(self, request, pk=None):
        service = self._service()
        payload = _run(
            service.list_subscriptions, self.netops_user(), 1, 1,
            subscription_id=pk,
        )
        items = payload.get('items') or []
        if not items:
            raise NotFound('Telemetry 订阅不存在')
        item = items[0]
        return Response({
            'subscription': item,
            'runtime': item.get('runtime') or {},
        })

    def destroy(self, request, pk=None):
        result = _run(
            self._service().delete_subscription, pk, self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.telemetry.sub.delete',
            title='删除 Telemetry 订阅',
            resource_type='netops.telemetry.subscription',
            resource_id=pk,
            metadata={'job_id': result.get('job_id', '')},
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)

    @action(detail=False, methods=['post'], url_path='subscriptions')
    def create_subscription(self, request):
        _require_manage(request)
        data = dict(request.data)
        device_id = str(data.pop('device_id', '') or '').strip()
        reuse_identical = bool(data.pop('reuse_identical', False))
        if not device_id:
            raise ValidationError('device_id 不能为空。')
        payload = _payload('TelemetrySubscriptionCreate', data)
        result = _run(
            self._service().create_subscription,
            device_id, payload, self.netops_user(),
            reuse_identical=reuse_identical,
        )
        mirror_event(
            request,
            action='netops.telemetry.sub.create',
            title=f'新增 Telemetry 订阅 {payload.name}',
            resource_type='netops.telemetry.subscription',
            resource_id=result.get('id', ''),
            resource_name=payload.name,
            metadata={'device_id': device_id, 'template_id': payload.template_id},
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def enable(self, request, pk=None):
        return self._toggle_subscription(request, pk, True)

    @action(detail=True, methods=['post'])
    def disable(self, request, pk=None):
        return self._toggle_subscription(request, pk, False)

    def _toggle_subscription(self, request, pk, enabled):
        _require_manage(request)
        result = _run(
            self._service().set_subscription_enabled,
            pk, enabled, self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.telemetry.sub.enable' if enabled else 'netops.telemetry.sub.disable',
            title='启用 Telemetry 订阅' if enabled else '停用 Telemetry 订阅',
            resource_type='netops.telemetry.subscription',
            resource_id=pk,
            metadata={'job_id': result.get('job_id', '')},
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'])
    def retry(self, request, pk=None):
        _require_manage(request)
        result = _run(
            self._service().retry_subscription, pk, self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.telemetry.sub.retry',
            title='重试 Telemetry 订阅',
            resource_type='netops.telemetry.subscription',
            resource_id=pk,
            metadata={'job_id': result.get('job_id', '')},
        )
        return Response(result, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=['post'])
    def simulate(self, request, pk=None):
        try:
            result = telemetry_simulate_ops.simulate(pk, self.netops_user())
        except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
            mirror_failure(
                request,
                action='netops.telemetry.sub.simulate',
                title='模拟推送 Telemetry 订阅',
                resource_type='netops.telemetry.subscription',
                resource_id=pk or '',
                error=str(exc),
            )
            raise translate_engine_exception(exc) from exc
        mirror_event(
            request,
            action='netops.telemetry.sub.simulate',
            title=f"模拟推送 Telemetry 订阅 {result.get('hostname') or ''}".strip(),
            resource_type='netops.telemetry.subscription',
            resource_id=pk or '',
            metadata={
                'wire_format': result.get('wire_format', ''),
                'active_series': result.get('active_series', 0),
                'metrics_written_to_vm': result.get('metrics_written_to_vm', False),
            },
        )
        return Response(result)

    # ----- 协议档案与模板 -----

    @action(detail=False, methods=['get'])
    def profiles(self, request):
        payload = _run(self._service().list_profiles)
        return Response(payload)

    @action(detail=False, methods=['get', 'post'])
    def templates(self, request):
        if request.method == 'POST':
            _require_manage(request)
            payload = _payload('TelemetrySubscriptionTemplateCreate', request.data)
            result = _run(
                self._service().create_template, payload, self.netops_user(),
            )
            mirror_event(
                request,
                action='netops.telemetry.tpl.create',
                title=f'新增 Telemetry 模板 {payload.template_key}',
                resource_type='netops.telemetry.template',
                resource_id=result.get('id', ''),
                resource_name=payload.template_key,
            )
            return Response(result, status=status.HTTP_201_CREATED)
        page, page_size = _page(request, 50)
        payload = _run(
            self._service().list_templates, self.netops_user(), page, page_size,
        )
        return Response(payload)

    @action(
        detail=False, methods=['get', 'patch', 'put'],
        url_path=r'templates/(?P<template_id>[^/]+)',
    )
    def template_detail(self, request, template_id=None):
        if request.method in {'PATCH', 'PUT'}:
            _require_manage(request)
            payload = _payload('TelemetrySubscriptionTemplateDraftUpdate', request.data)
            result = _run(
                self._service().update_template_draft,
                template_id, payload, self.netops_user(),
            )
            mirror_event(
                request,
                action='netops.telemetry.tpl.update',
                title='更新 Telemetry 模板草稿',
                resource_type='netops.telemetry.template',
                resource_id=template_id,
            )
            return Response(result)
        payload = _run(
            self._service().get_template, template_id, self.netops_user(),
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'templates/(?P<template_id>[^/]+)/publish',
    )
    def publish_template(self, request, template_id=None):
        _require_manage(request)
        result = _run(
            self._service().publish_template, template_id, self.netops_user(),
        )
        mirror_event(
            request,
            action='netops.telemetry.tpl.publish',
            title='发布 Telemetry 模板',
            resource_type='netops.telemetry.template',
            resource_id=template_id,
        )
        return Response(result)

    @action(detail=False, methods=['get', 'post'], url_path='tls-profiles')
    def tls_profiles(self, request):
        if request.method == 'POST':
            _require_manage(request)
            payload = _payload('TelemetryTLSProfileInput', request.data)
            result = _run(
                self._service().create_tls_profile, payload, self.netops_user(),
            )
            mirror_event(
                request,
                action='netops.telemetry.tls.create',
                title=f'新增 Telemetry TLS 档案 {payload.name}',
                resource_type='netops.telemetry.tls_profile',
                resource_id=result.get('id', ''),
                resource_name=payload.name,
            )
            return Response(result, status=status.HTTP_201_CREATED)
        payload = _run(
            self._service().list_tls_profiles, self.netops_user(),
        )
        return Response(payload)

    # ----- 设备 Telemetry 配置 -----

    @action(
        detail=False, methods=['get', 'put', 'patch'],
        url_path=r'devices/(?P<device_id>[^/.]+)/config',
    )
    def device_config(self, request, device_id=None):
        if request.method in {'PUT', 'PATCH'}:
            _require_manage(request)
            payload = _payload('TelemetryDeviceConfigUpsert', request.data)
            result = _run(
                self._service().upsert_device_config,
                device_id, payload, self.netops_user(),
            )
            mirror_event(
                request,
                action='netops.telemetry.device.config',
                title='保存设备 Telemetry 配置',
                resource_type='netops.telemetry.device_config',
                resource_id=result.get('id', device_id),
                metadata={'device_id': device_id},
            )
            return Response(result)
        payload = _run(
            self._service().get_device_config, device_id, self.netops_user(),
        )
        if payload is None:
            raise NotFound('该设备尚未配置 Telemetry')
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'devices/(?P<device_id>[^/.]+)/validate',
    )
    def device_validate(self, request, device_id=None):
        """用与保存相同的请求体做只读预校验，不写库、不生成任务。"""
        _require_manage(request)
        payload = _payload('TelemetryDeviceConfigUpsert', request.data)
        result = _run(
            self._service().validate_device_config,
            device_id, payload, self.netops_user(),
        )
        return Response(_device_validation_payload(result))

    # ----- 采集器 -----

    @action(detail=False, methods=['get', 'post'])
    def collectors(self, request):
        if request.method == 'POST':
            _require_manage(request)
            with engine_connection() as conn:
                try:
                    result = snmp_service.create_collector(conn, request.data)
                except Exception as exc:  # noqa: BLE001
                    raise translate_engine_exception(exc) from exc
            mirror_event(
                request,
                action='netops.telemetry.collector.add',
                title=f'新增采集器 {result.get("name")}',
                resource_type='netops.monitoring.collector',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        payload = _run(self._service().list_telemetry_collectors, self.netops_user())
        return Response(payload)

    @action(
        detail=False, methods=['patch', 'put', 'delete'],
        url_path=r'collectors/(?P<collector_id>[^/]+)',
    )
    def collector_detail(self, request, collector_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            try:
                if request.method == 'DELETE':
                    result = snmp_service.delete_collector(conn, collector_id)
                else:
                    result = snmp_service.update_collector(conn, collector_id, request.data)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        deleted = request.method == 'DELETE'
        mirror_event(
            request,
            action='netops.telemetry.collector.del' if deleted else 'netops.telemetry.collector.edit',
            title='删除采集器' if deleted else f'更新采集器 {result.get("name")}',
            resource_type='netops.monitoring.collector',
            resource_id=collector_id,
            resource_name=result.get('name', ''),
        )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'collectors/(?P<collector_id>[^/.]+)/capacity',
    )
    def collector_capacity(self, request, collector_id=None):
        payload = _run(
            self._service().collector_capacity, collector_id, self.netops_user(),
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'collectors/(?P<collector_id>[^/.]+)/endpoint/validate',
    )
    def collector_endpoint_validate(self, request, collector_id=None):
        """只读校验采集器的设备侧目标端点，不修改环境变量。"""
        _require_manage(request)
        payload = _run(
            self._service().validate_collector_endpoint,
            collector_id, self.netops_user(),
        )
        return Response(_collector_endpoint_payload(payload))

    # ----- SNMP 采集器 -----

    @action(detail=False, methods=['get', 'post'], url_path='snmp-collectors')
    def snmp_collectors(self, request):
        if request.method == 'POST':
            _require_manage(request)
            with engine_connection() as conn:
                result = _run(snmp_service.create_collector, conn, request.data)
            mirror_event(
                request,
                action='netops.snmp.collector.add',
                title=f'新增 SNMP 采集器 {result.get("name")}',
                resource_type='netops.monitoring.collector',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            items = _run(snmp_service.list_collectors_raw, conn)
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False, methods=['patch', 'put', 'delete'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)',
    )
    def snmp_collector_detail(self, request, collector_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            if request.method == 'DELETE':
                result = _run(snmp_service.delete_collector, conn, collector_id)
            else:
                result = _run(
                    snmp_service.update_collector, conn, collector_id, request.data,
                )
        deleted = request.method == 'DELETE'
        mirror_event(
            request,
            action='netops.snmp.collector.del' if deleted else 'netops.snmp.collector.edit',
            title='删除 SNMP 采集器' if deleted else f'更新 SNMP 采集器 {result.get("name")}',
            resource_type='netops.monitoring.collector',
            resource_id=collector_id,
            resource_name=result.get('name', ''),
        )
        return Response(result)

    # ----- Telemetry 接收器发布 -----

    @action(detail=False, methods=['get'], url_path='publish-jobs')
    def publish_jobs(self, request):
        with engine_connection() as conn:
            payload = _run(
                telemetry_publish_service.list_publish_jobs, conn,
                request.query_params.get('collector_id') or None,
                request.query_params.get('state') or None,
                request.query_params.get('limit') or None,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'jobs/(?P<job_id>[^/.]+)',
    )
    def job_detail(self, request, job_id=None):
        """发布任务详情：按租户与设备可见范围校验后投影白名单字段。"""
        payload = _run(self._service().get_job, job_id, self.netops_user())
        return Response(_publish_job_payload(payload))

    @action(detail=False, methods=['get'], url_path='receiver-status')
    def receiver_status(self, request):
        payload = _run(telemetry_publish_service.published_receiver_status)
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='publish-jobs/drain')
    def drain_publish_jobs(self, request):
        _require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            payload = _run(
                telemetry_publish_service.publish_pending, conn,
                data.get('collector_id') or None,
                data.get('limit') or None,
            )
        mirror_event(
            request,
            action='netops.telemetry.publish.drain',
            title=f'执行 Telemetry 配置发布（{payload.get("processed", 0)} 个任务）',
            resource_type='netops.telemetry.publish_job',
            resource_id=str(data.get('collector_id') or 'all'),
            metadata={
                'succeeded': payload.get('succeeded', 0),
                'failed': payload.get('failed', 0),
            },
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'collectors/(?P<collector_id>[^/]+)/publish',
    )
    def collector_publish(self, request, collector_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(
                telemetry_publish_service.publish_pending, conn,
                collector_id, request.data.get('limit') if isinstance(request.data, dict) else None,
            )
            status = _run(telemetry_publish_service.published_receiver_status)
        mirror_event(
            request,
            action='netops.telemetry.collector.publish',
            title=f'发布 Telemetry 采集器配置（{payload.get("processed", 0)} 个任务）',
            resource_type='netops.telemetry.collector',
            resource_id=collector_id,
            metadata={
                'succeeded': payload.get('succeeded', 0),
                'failed': payload.get('failed', 0),
            },
        )
        return Response({**payload, 'receiver': status})

    @action(
        detail=False, methods=['get'],
        url_path=r'collectors/(?P<collector_id>[^/]+)/receiver-config',
    )
    def collector_receiver_config(self, request, collector_id=None):
        with engine_connection() as conn:
            payload = _run(
                telemetry_publish_service.receiver_config_preview, conn,
                collector_id,
            )
            payload['receiver'] = _run(
                telemetry_publish_service.published_receiver_status,
            )
        return Response(payload)

    # ----- 采集配置编译与下发 -----

    @action(
        detail=False, methods=['post'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/compile',
    )
    def collector_compile(self, request, collector_id=None):
        _require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        with engine_connection() as conn:
            payload = _run(
                collector_compile_service.compile_collector, conn, collector_id,
                data.get('config_version'), request.user.username,
            )
        mirror_event(
            request,
            action='netops.monitoring.config.compile',
            title=f'编译采集配置 v{payload.get("config_version")}',
            resource_type='netops.monitoring.config',
            resource_id=f'{collector_id}:{payload.get("config_version")}',
            metadata={'assignment_count': payload.get('assignment_count', 0)},
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/publish',
    )
    def collector_publish(self, request, collector_id=None):
        _require_manage(request)
        from .collector_compile_service import ReloadPending

        try:
            with engine_connection() as conn:
                payload = _run(
                    collector_compile_service.publish_collector, conn,
                    collector_id, request.user.username,
                )
        except ReloadPending as exc:
            return Response(
                {'detail': str(exc), 'status': 'RELOAD_PENDING'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        mirror_event(
            request,
            action='netops.monitoring.config.publish',
            title=f'下发采集配置 v{payload.get("config_version")}',
            resource_type='netops.monitoring.config',
            resource_id=f'{collector_id}:{payload.get("config_version")}',
            metadata={'reload': (payload.get('reload') or {}).get('status', '')},
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/rollback',
    )
    def collector_rollback(self, request, collector_id=None):
        _require_manage(request)
        from .collector_compile_service import ReloadPending

        try:
            with engine_connection() as conn:
                payload = _run(
                    collector_compile_service.rollback_collector, conn,
                    collector_id, request.user.username,
                )
        except ReloadPending as exc:
            return Response(
                {'detail': str(exc), 'status': 'RELOAD_PENDING'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        mirror_event(
            request,
            action='netops.monitoring.config.rollback',
            title=f'回滚采集配置到 v{payload.get("config_version")}',
            resource_type='netops.monitoring.config',
            resource_id=f'{collector_id}:{payload.get("config_version")}',
        )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/configs',
    )
    def collector_configs(self, request, collector_id=None):
        with engine_connection() as conn:
            payload = _run(
                collector_compile_service.list_collector_configs, conn,
                collector_id, request.query_params.get('limit'),
            )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/snapshot',
    )
    def collector_snapshot(self, request, collector_id=None):
        with engine_connection() as conn:
            payload = _run(
                collector_compile_service.get_target_snapshot, conn, collector_id,
            )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'snmp-collectors/(?P<collector_id>[^/]+)/validate',
        url_name='collector-validate',
    )
    def collector_validate(self, request, collector_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(
                collector_compile_service.validate_collector_config,
                conn, collector_id,
            )
        return Response(payload)

    # ----- SNMP 模块与变体 -----

    @action(detail=False, methods=['get', 'post'], url_path='modules')
    def modules(self, request):
        with engine_connection() as conn:
            if request.method == 'POST':
                _require_manage(request)
                try:
                    result = snmp_service.create_module(conn, request.data)
                except Exception as exc:  # noqa: BLE001
                    raise translate_engine_exception(exc) from exc
                mirror_event(
                    request,
                    action='netops.snmp.module.add',
                    title=f'新增 SNMP 采集模块 {result.get("module_key")}',
                    resource_type='netops.monitoring.snmp_module',
                    resource_id=result.get('id', ''),
                    resource_name=result.get('module_key', ''),
                )
                return Response(result, status=status.HTTP_201_CREATED)
            enabled_param = request.query_params.get('enabled')
            enabled = None
            if enabled_param not in (None, ''):
                enabled = str(enabled_param).lower() in {'1', 'true', 'yes'}
            payload = snmp_service.list_modules(
                conn, str(request.query_params.get('search') or ''), enabled,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get', 'patch', 'put', 'delete'],
        url_path=r'modules/(?P<module_id>[^/]+)',
    )
    def module_detail(self, request, module_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                result = snmp_service.get_module(conn, module_id)
            if not result:
                raise NotFound('SNMP 采集模块不存在。')
            return Response(result)
        _require_manage(request)
        with engine_connection() as conn:
            try:
                if request.method == 'DELETE':
                    result = snmp_service.delete_module(conn, module_id)
                else:
                    result = snmp_service.update_module(conn, module_id, request.data)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        deleted = request.method == 'DELETE'
        mirror_event(
            request,
            action='netops.snmp.module.del' if deleted else 'netops.snmp.module.edit',
            title='删除 SNMP 采集模块' if deleted else f'更新 SNMP 采集模块 {result.get("module_key")}',
            resource_type='netops.monitoring.snmp_module',
            resource_id=module_id,
            resource_name=result.get('module_key', ''),
        )
        return Response(result)

    @action(detail=False, methods=['get', 'post'], url_path='module-variants')
    def module_variants(self, request):
        if request.method == 'POST':
            _require_manage(request)
            with engine_connection() as conn:
                try:
                    result = snmp_service.create_variant(conn, request.data)
                except Exception as exc:  # noqa: BLE001
                    raise translate_engine_exception(exc) from exc
            mirror_event(
                request,
                action='netops.snmp.variant.add',
                title=f'新增 SNMP 采集变体 {result.get("variant_key")}',
                resource_type='netops.monitoring.snmp_variant',
                resource_id=result.get('id', ''),
                resource_name=result.get('variant_key', ''),
            )
            return Response(result, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            payload = snmp_service.list_variants(
                conn, str(request.query_params.get('module_id') or '') or None,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get', 'patch', 'put', 'delete'],
        url_path=r'module-variants/(?P<variant_id>[^/]+)',
    )
    def module_variant_detail(self, request, variant_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                result = snmp_service.get_variant(conn, variant_id)
            if not result:
                raise NotFound('SNMP 采集变体不存在。')
            return Response(result)
        _require_manage(request)
        with engine_connection() as conn:
            try:
                if request.method == 'DELETE':
                    result = snmp_service.delete_variant(conn, variant_id)
                else:
                    result = snmp_service.update_variant(conn, variant_id, request.data)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        deleted = request.method == 'DELETE'
        mirror_event(
            request,
            action='netops.snmp.variant.del' if deleted else 'netops.snmp.variant.edit',
            title='删除 SNMP 采集变体' if deleted else f'更新 SNMP 采集变体 {result.get("variant_key")}',
            resource_type='netops.monitoring.snmp_variant',
            resource_id=variant_id,
            resource_name=result.get('variant_key', ''),
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'modules/(?P<module_id>[^/]+)/validate',
        url_name='module-validate',
    )
    def module_validate(self, request, module_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(snmp_module_ops.validate_module, conn, module_id)
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'modules/(?P<module_id>[^/]+)/test',
        url_name='module-test',
    )
    def module_test(self, request, module_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(snmp_module_ops.test_module, conn, module_id)
        failed = payload.get('status') != 'SUCCESS'
        mirror_event(
            request,
            action='netops.snmp.module.test',
            title=(
                f"测试 SNMP 采集模块 {payload.get('module_key') or module_id}"
                f"：{'失败' if failed else '通过'}"
            ),
            summary=(
                f"启用变体 {payload.get('variant_count', 0)} 个，"
                f"指标 {payload.get('metric_count', 0)} 项"
            ),
            result='failure' if failed else 'success',
            severity='warning' if failed else 'info',
            resource_type='netops.monitoring.snmp_module',
            resource_id=module_id,
            resource_name=payload.get('module_key') or '',
            metadata={
                'error_code': payload.get('error_code') or '',
                'errors': payload.get('errors') or [],
            },
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'modules/(?P<module_id>[^/]+)/publish',
        url_name='module-publish',
    )
    def module_publish(self, request, module_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(snmp_module_ops.publish_module, conn, module_id)
        mirror_event(
            request,
            action='netops.snmp.module.publish',
            title=f"发布 SNMP 采集模块 {payload.get('module_key') or module_id}",
            resource_type='netops.monitoring.snmp_module',
            resource_id=module_id,
            resource_name=payload.get('module_key') or '',
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'module-variants/(?P<variant_id>[^/]+)/test',
        url_name='module-variant-test',
    )
    def module_variant_test(self, request, variant_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(snmp_module_ops.test_variant, conn, variant_id)
        failed = payload.get('status') != 'SUCCESS'
        mirror_event(
            request,
            action='netops.snmp.variant.test',
            title=(
                f"测试 SNMP 采集变体 {payload.get('variant_key') or variant_id}"
                f"：{'失败' if failed else '通过'}"
            ),
            summary=f"指标 {payload.get('oid_metric_count', 0)} 项",
            result='failure' if failed else 'success',
            severity='warning' if failed else 'info',
            resource_type='netops.monitoring.snmp_variant',
            resource_id=variant_id,
            resource_name=payload.get('variant_key') or '',
            metadata={'error_code': payload.get('error_code') or ''},
        )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'module-variants/(?P<variant_id>[^/]+)/publish',
        url_name='module-variant-publish',
    )
    def module_variant_publish(self, request, variant_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            payload = _run(snmp_module_ops.publish_variant, conn, variant_id)
        mirror_event(
            request,
            action='netops.snmp.variant.publish',
            title=f"发布 SNMP 采集变体 {payload.get('variant_key') or variant_id}",
            resource_type='netops.monitoring.snmp_variant',
            resource_id=variant_id,
            resource_name=payload.get('variant_key') or '',
        )
        return Response(payload)

    # ----- SNMP 采集计划 -----

    @action(detail=False, methods=['get', 'post'], url_path='collection-plans')
    def collection_plans(self, request):
        if request.method == 'POST':
            _require_manage(request)
            with engine_connection() as conn:
                try:
                    result = snmp_service.create_plan(conn, request.data)
                except Exception as exc:  # noqa: BLE001
                    raise translate_engine_exception(exc) from exc
            mirror_event(
                request,
                action='netops.snmp.plan.add',
                title=f'新增 SNMP 采集计划 {result.get("name")}',
                resource_type='netops.monitoring.collection_plan',
                resource_id=result.get('id', ''),
                resource_name=result.get('name', ''),
                metadata={'module_count': result.get('module_count', 0)},
            )
            return Response(result, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            items = snmp_service.list_plans(
                conn, str(request.query_params.get('search') or ''),
            )
        return Response({'items': items, 'total': len(items)})

    @action(
        detail=False, methods=['get', 'patch', 'put', 'delete'],
        url_path=r'collection-plans/(?P<plan_id>[^/]+)',
    )
    def plan_detail(self, request, plan_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                result = snmp_service.get_plan(conn, plan_id)
            if not result:
                raise NotFound('SNMP 采集计划不存在。')
            return Response(result)
        _require_manage(request)
        with engine_connection() as conn:
            try:
                if request.method == 'DELETE':
                    result = snmp_service.delete_plan(conn, plan_id)
                else:
                    result = snmp_service.update_plan(conn, plan_id, request.data)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        deleted = request.method == 'DELETE'
        mirror_event(
            request,
            action='netops.snmp.plan.del' if deleted else 'netops.snmp.plan.edit',
            title='删除 SNMP 采集计划' if deleted else f'更新 SNMP 采集计划 {result.get("name")}',
            resource_type='netops.monitoring.collection_plan',
            resource_id=plan_id,
            resource_name=result.get('name', ''),
            metadata={
                'removed_assignment_count': result.get('removed_assignment_count', 0),
                'module_count': result.get('module_count', 0),
            },
        )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'collection-plans/(?P<plan_id>[^/]+)/preview',
    )
    def preview_plan(self, request, plan_id=None):
        with engine_connection() as conn:
            try:
                result = snmp_service.preview_plan(conn, plan_id)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'collection-plans/(?P<plan_id>[^/]+)/compile-test',
    )
    def compile_test_plan(self, request, plan_id=None):
        _require_manage(request)
        with engine_connection() as conn:
            try:
                result = plan_compile_test.compile_test_plan(conn, plan_id)
            except Exception as exc:  # noqa: BLE001
                raise translate_engine_exception(exc) from exc
        return Response(result)

    # ----- 内置 SNMP 指标目录（只读） -----

    @action(detail=False, methods=['get'], url_path='oid-catalog')
    def oid_catalog(self, request):
        page, page_size = _page(request)
        with engine_connection() as conn:
            payload = _run(
                oid_catalog_ops.list_catalog, conn,
                search=request.query_params.get('search') or '',
                vendor=request.query_params.get('vendor') or '',
                feature_domain=request.query_params.get('feature_domain') or '',
                local_state=request.query_params.get('local_state') or '',
                page=page,
                page_size=page_size,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'oid-catalog/(?P<module_key>[^/]+)',
    )
    def oid_catalog_detail(self, request, module_key=None):
        with engine_connection() as conn:
            payload = _run(oid_catalog_ops.get_catalog_entry, conn, module_key)
        return Response(payload)

    # ----- SNMP 型号指标模板 -----

    @action(detail=False, methods=['get', 'post'], url_path='metric-profiles')
    def metric_profiles(self, request):
        if request.method == 'POST':
            _require_manage(request)
            actor = request.user.get_username()
            try:
                with engine_connection() as conn:
                    result = _run(
                        metric_profile_ops.create_profile, conn, request.data, actor,
                    )
            except Exception:
                mirror_failure(
                    request,
                    action='netops.snmp.metric_profile.add',
                    title='新增 SNMP 指标模板失败',
                    error='新增 SNMP 指标模板失败，请检查指标定义与适用范围。',
                    resource_type='netops.monitoring.metric_profile',
                )
                raise
            mirror_event(
                request,
                action='netops.snmp.metric_profile.add',
                title=f"新增 SNMP 指标模板 {result.get('template_name') or result.get('profile_id')}",
                summary=f"指标 {', '.join(result.get('metric_keys') or []) or '无'}",
                resource_type='netops.monitoring.metric_profile',
                resource_id=result.get('profile_id') or '',
                resource_name=result.get('template_name') or '',
            )
            return Response(result, status=status.HTTP_201_CREATED)
        with engine_connection() as conn:
            payload = _run(metric_profile_ops.list_profiles, conn, request.query_params)
        return Response(payload)

    @action(
        detail=False, methods=['get', 'put', 'patch', 'delete'],
        url_path=r'metric-profiles/(?P<profile_id>[^/]+)',
    )
    def metric_profile_detail(self, request, profile_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                payload = _run(metric_profile_ops.get_profile, conn, profile_id)
            return Response(payload)
        _require_manage(request)
        if request.method == 'DELETE':
            try:
                with engine_connection() as conn:
                    result = _run(
                        metric_profile_ops.delete_profile, conn, profile_id,
                    )
            except Exception:
                mirror_failure(
                    request,
                    action='netops.snmp.metric_profile.del',
                    title='删除 SNMP 指标模板失败',
                    error='删除 SNMP 指标模板失败，请先解绑设备后重试。',
                    resource_type='netops.monitoring.metric_profile',
                    resource_id=str(profile_id or ''),
                )
                raise
            mirror_event(
                request,
                action='netops.snmp.metric_profile.del',
                title='删除 SNMP 指标模板',
                resource_type='netops.monitoring.metric_profile',
                resource_id=profile_id,
            )
            return Response(result)
        actor = request.user.get_username()
        try:
            with engine_connection() as conn:
                result = _run(
                    metric_profile_ops.update_profile,
                    conn, profile_id, request.data, actor,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.snmp.metric_profile.edit',
                title='更新 SNMP 指标模板失败',
                error='更新 SNMP 指标模板失败，请检查指标定义与适用范围。',
                resource_type='netops.monitoring.metric_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.snmp.metric_profile.edit',
            title=f"更新 SNMP 指标模板 {result.get('template_name') or profile_id}",
            summary='指标定义已变更，需重新验证',
            severity='warning',
            resource_type='netops.monitoring.metric_profile',
            resource_id=profile_id,
            resource_name=result.get('template_name') or '',
        )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'metric-profiles/(?P<profile_id>[^/]+)/devices',
    )
    def metric_profile_devices(self, request, profile_id=None):
        with engine_connection() as conn:
            payload = _run(metric_profile_ops.list_devices, conn, profile_id)
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'metric-profiles/(?P<profile_id>[^/]+)/bind',
    )
    def metric_profile_bind(self, request, profile_id=None):
        _require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    metric_profile_ops.bind_devices,
                    conn, profile_id, data.get('device_ids'),
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.snmp.metric_profile.bind',
                title='绑定 SNMP 指标模板失败',
                error='绑定 SNMP 指标模板失败，请检查设备型号与模板适用范围。',
                resource_type='netops.monitoring.metric_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.snmp.metric_profile.bind',
            title='绑定 SNMP 指标模板到设备',
            summary=f"绑定 {result.get('bound_device_count', 0)} 台设备",
            resource_type='netops.monitoring.metric_profile',
            resource_id=profile_id,
            metadata={'device_ids': result.get('device_ids') or []},
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'metric-profiles/(?P<profile_id>[^/]+)/unbind',
    )
    def metric_profile_unbind(self, request, profile_id=None):
        _require_manage(request)
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    metric_profile_ops.unbind_devices,
                    conn, profile_id, data.get('device_ids'),
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.snmp.metric_profile.unbind',
                title='解绑 SNMP 指标模板失败',
                error='解绑 SNMP 指标模板失败，请确认设备已绑定该模板。',
                resource_type='netops.monitoring.metric_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.snmp.metric_profile.unbind',
            title='解绑设备上的 SNMP 指标模板',
            summary=f"剩余绑定 {result.get('bound_device_count', 0)} 台设备",
            resource_type='netops.monitoring.metric_profile',
            resource_id=profile_id,
            metadata={'device_ids': result.get('device_ids') or []},
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'metric-profiles/(?P<profile_id>[^/]+)/mark-test',
        url_name='metric-profile-mark-test',
    )
    def metric_profile_mark_test(self, request, profile_id=None):
        _require_manage(request)
        try:
            with engine_connection() as conn:
                result = _run(
                    metric_profile_ops.mark_test, conn, profile_id, request.data,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.snmp.metric_profile.test',
                title='登记 SNMP 指标模板验证结果失败',
                error='登记 SNMP 指标模板验证结果失败，请检查设备与验证字段。',
                resource_type='netops.monitoring.metric_profile',
                resource_id=str(profile_id or ''),
            )
            raise
        failed = result.get('verification_status') == 'failed'
        mirror_event(
            request,
            action='netops.snmp.metric_profile.test',
            title=(
                f"登记 SNMP 指标模板验证结果 "
                f"{result.get('template_name') or profile_id}：{'失败' if failed else '已更新'}"
            ),
            summary=f"验证状态 {result.get('verification_status') or 'unverified'}",
            result='failure' if failed else 'success',
            severity='warning' if failed else 'info',
            resource_type='netops.monitoring.metric_profile',
            resource_id=profile_id,
            resource_name=result.get('template_name') or '',
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='official-presets')
    def official_presets(self, request):
        payload = _run(metric_profile_ops.list_official_presets)
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'official-presets/(?P<preset_id>[^/]+)/apply',
    )
    def apply_official_preset(self, request, preset_id=None):
        _require_manage(request)
        actor = request.user.get_username()
        try:
            with engine_connection() as conn:
                result = _run(
                    metric_profile_ops.apply_official_preset, conn, preset_id, actor,
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.snmp.metric_profile.preset_apply',
                title='应用官方 SNMP 指标预置失败',
                error='应用官方 SNMP 指标预置失败，请确认预置已通过验证。',
                resource_type='netops.monitoring.metric_profile',
                resource_id=str(preset_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.snmp.metric_profile.preset_apply',
            title=f"应用官方 SNMP 指标预置 {result.get('template_name') or preset_id}",
            summary=f"应用方式 {result.get('applied_mode') or 'created'}",
            resource_type='netops.monitoring.metric_profile',
            resource_id=result.get('profile_id') or '',
            resource_name=result.get('template_name') or '',
            metadata={'preset_id': preset_id},
        )
        return Response(result, status=status.HTTP_201_CREATED)
