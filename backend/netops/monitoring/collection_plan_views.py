"""设备采集计划与 NSOT 模板管理接口。

覆盖采集目录、NSOT 模板 CRUD、批量计划预览/应用、按 IP 与按设备查询计划、
设备计划更新/重置，以及 NSOT 操作目录。只写 ``devices.collection_policy_json``，
不触发采集，也不下发设备配置。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsConflict, NetopsServiceViewSet, translate_engine_exception

from . import assignment_ops, collection_plan_ops
from .collection_plan_ops import PlanConflict


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        if isinstance(exc, PlanConflict):
            raise NetopsConflict(str(exc)) from exc
        raise translate_engine_exception(exc) from exc


def _payload(request) -> dict:
    return dict(request.data) if isinstance(request.data, dict) else {}


class CollectionPlanViewSet(NetopsServiceViewSet):
    """设备采集计划、NSOT 模板与批量计划。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    required_write_permissions = ('netops.monitoring.manage',)
    rbac_permissions = {
        'list': 'netops.monitoring.view',
        'catalog': 'netops.monitoring.view',
        'assignments': 'netops.monitoring.view',
        'templates': 'netops.monitoring.view',
        'template_detail': 'netops.monitoring.view',
        'operation_catalog': 'netops.monitoring.view',
        'bulk_options': 'netops.monitoring.view',
        'by_ip': 'netops.monitoring.view',
        'device_plans': 'netops.monitoring.view',
        'device_plan_detail': 'netops.monitoring.view',
        'bulk_preview': 'netops.monitoring.manage',
        'bulk_apply': 'netops.monitoring.manage',
        'device_plan_reset': 'netops.monitoring.manage',
        'device_assignments': 'netops.monitoring.view',
        'preview_assignments': 'netops.monitoring.view',
    }

    def _create_template(self, request):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                created = _run(
                    collection_plan_ops.create_template, conn, data,
                    request.user.get_username(),
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.monitoring.nsot_template.create',
                title='创建 NSOT 采集模板失败',
                error=str(exc) or '创建 NSOT 采集模板失败。',
                resource_type='netops.monitoring.nsot_template',
                resource_name=str(data.get('name_zh') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.monitoring.nsot_template.create',
            title=f"创建 NSOT 采集模板 {created['name_zh']}",
            resource_type='netops.monitoring.nsot_template',
            resource_id=created['id'],
            resource_name=created['name_zh'],
            metadata={'collector_keys': created['collector_keys']},
        )
        return Response(created, status=status.HTTP_201_CREATED)

    def list(self, request):
        return self.device_plans(request)

    @action(detail=False, methods=['get'], url_path='catalog')
    def catalog(self, request):
        with engine_connection() as conn:
            payload = _run(collection_plan_ops.catalog, conn)
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='templates')
    def templates(self, request):
        if request.method == 'POST':
            return self._create_template(request)
        with engine_connection() as conn:
            payload = _run(collection_plan_ops.list_templates, conn)
        return Response(payload)

    @action(
        detail=False, methods=['get', 'put', 'patch', 'delete'],
        url_path=r'templates/(?P<template_id>[^/.]+)',
    )
    def template_detail(self, request, template_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                templates = _run(collection_plan_ops.list_templates, conn)['items']
            for item in templates:
                if item['id'] == str(template_id):
                    return Response(item)
            raise NotFound('NSOT 采集模板不存在。')

        data = _payload(request)
        try:
            with engine_connection() as conn:
                if request.method == 'DELETE':
                    result = _run(
                        collection_plan_ops.delete_template, conn, template_id,
                    )
                else:
                    result = _run(
                        collection_plan_ops.update_template,
                        conn, template_id, data,
                    )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action=(
                    'netops.monitoring.nsot_template.delete'
                    if request.method == 'DELETE'
                    else 'netops.monitoring.nsot_template.update'
                ),
                title='维护 NSOT 采集模板失败',
                error=str(exc) or '维护 NSOT 采集模板失败。',
                resource_type='netops.monitoring.nsot_template',
                resource_id=str(template_id or ''),
            )
            raise
        if request.method == 'DELETE':
            mirror_event(
                request,
                action='netops.monitoring.nsot_template.delete',
                title=f'删除 NSOT 采集模板 {template_id}',
                resource_type='netops.monitoring.nsot_template',
                resource_id=str(template_id or ''),
            )
            return Response(status=status.HTTP_204_NO_CONTENT)
        mirror_event(
            request,
            action='netops.monitoring.nsot_template.update',
            title=f"更新 NSOT 采集模板 {result['name_zh']}",
            resource_type='netops.monitoring.nsot_template',
            resource_id=result['id'],
            resource_name=result['name_zh'],
            metadata={'collector_keys': result['collector_keys']},
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='operation-catalog')
    def operation_catalog(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_plan_ops.operation_catalog,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='bulk-options')
    def bulk_options(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_plan_ops.bulk_options, conn, self.netops_user(),
            )
        return Response(payload)

    @action(
        detail=False, methods=['get'], url_path=r'by-ip/(?P<ip>[^/]+)',
    )
    def by_ip(self, request, ip=None):
        with engine_connection() as conn:
            payload = _run(
                collection_plan_ops.plan_by_ip, conn, self.netops_user(), ip,
            )
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='bulk-preview')
    def bulk_preview(self, request):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                preview = _run(
                    collection_plan_ops.bulk_preview,
                    conn, self.netops_user(), data,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.monitoring.collection_plan.bulk_preview',
                title='批量采集计划预览失败',
                error=str(exc) or '批量采集计划预览失败。',
                resource_type='netops.monitoring.collection_plan',
                metadata={
                    'operation': str(data.get('operation') or ''),
                    'template_id': str(data.get('template_id') or ''),
                },
            )
            raise
        return Response(preview)

    @action(detail=False, methods=['post'], url_path='bulk-apply')
    def bulk_apply(self, request):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                result = _run(
                    collection_plan_ops.bulk_apply,
                    conn, self.netops_user(), data,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.monitoring.collection_plan.bulk_apply',
                title='批量采集计划应用失败',
                error=str(exc) or '批量采集计划应用失败。',
                resource_type='netops.monitoring.collection_plan',
                metadata={
                    'operation': str(data.get('operation') or ''),
                    'template_id': str(data.get('template_id') or ''),
                },
            )
            raise
        mirror_event(
            request,
            action='netops.monitoring.collection_plan.bulk_apply',
            title=f"批量{('应用' if result['operation'] == 'apply' else '重置')}采集计划",
            summary=f"影响 {result['affected_count']} 台设备",
            resource_type='netops.monitoring.collection_plan',
            resource_id=result['template_id'],
            metadata={
                'operation': result['operation'],
                'template_id': result['template_id'],
                'affected_count': result['affected_count'],
            },
        )
        return Response(result)

    @action(detail=False, methods=['get'], url_path='assignments')
    def assignments(self, request):
        with engine_connection() as conn:
            payload = _run(
                assignment_ops.list_assignments,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get'],
        url_path=r'device-plans/(?P<device_id>[^/.]+)/assignments',
    )
    def device_assignments(self, request, device_id=None):
        with engine_connection() as conn:
            payload = _run(
                assignment_ops.list_device_assignments,
                conn, self.netops_user(), device_id,
            )
        return Response(payload)

    @action(
        detail=False, methods=['post'],
        url_path=r'device-plans/(?P<device_id>[^/.]+)/preview-assignments',
    )
    def preview_assignments(self, request, device_id=None):
        with engine_connection() as conn:
            payload = _run(
                assignment_ops.preview_device_assignments,
                conn, self.netops_user(), device_id,
            )
        return Response(payload)

    @action(detail=False, methods=['get'], url_path='device-plans')
    def device_plans(self, request):
        with engine_connection() as conn:
            payload = _run(
                collection_plan_ops.list_device_plans,
                conn, self.netops_user(), request.query_params,
            )
        return Response(payload)

    @action(
        detail=False, methods=['get', 'put', 'patch'],
        url_path=r'device-plans/(?P<device_id>[^/.]+)',
    )
    def device_plan_detail(self, request, device_id=None):
        if request.method == 'GET':
            with engine_connection() as conn:
                payload = _run(
                    collection_plan_ops.get_device_plan,
                    conn, self.netops_user(), device_id,
                )
            return Response(payload)

        data = _payload(request)
        try:
            with engine_connection() as conn:
                result = _run(
                    collection_plan_ops.update_device_plan,
                    conn, self.netops_user(), device_id, data,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.monitoring.collection_plan.device_update',
                title='更新设备采集计划失败',
                error=str(exc) or '更新设备采集计划失败。',
                resource_type='netops.monitoring.collection_plan',
                resource_id=str(device_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.monitoring.collection_plan.device_update',
            title=f"更新设备采集计划 {result['plan']['template_name_zh']}",
            resource_type='netops.monitoring.collection_plan',
            resource_id=str(device_id or ''),
            metadata={
                'template_id': result['plan']['template_id'],
                'ignored_keys': result['ignored_keys'],
            },
        )
        return Response(result)

    @action(
        detail=False, methods=['post'],
        url_path=r'device-plans/(?P<device_id>[^/.]+)/reset',
    )
    def device_plan_reset(self, request, device_id=None):
        try:
            with engine_connection() as conn:
                result = _run(
                    collection_plan_ops.reset_device_plan,
                    conn, self.netops_user(), device_id,
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.monitoring.collection_plan.device_reset',
                title='重置设备采集计划失败',
                error=str(exc) or '重置设备采集计划失败。',
                resource_type='netops.monitoring.collection_plan',
                resource_id=str(device_id or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.monitoring.collection_plan.device_reset',
            title='重置设备采集计划为角色默认',
            resource_type='netops.monitoring.collection_plan',
            resource_id=str(device_id or ''),
        )
        return Response(result)
