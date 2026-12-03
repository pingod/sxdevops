"""出向探测接口：状态、目标维护、目标历史、出口 IP 与手动执行。"""
from __future__ import annotations

from datetime import datetime, timedelta

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.db import engine_connection
from netops.core.views import (
    NetopsAPIView,
    NetopsServiceViewSet,
    translate_engine_exception,
)

from . import outbound_egress_ops


class OutboundUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = '出向探测节点未启用，无法执行探测。'
    default_code = 'outbound_probe_unavailable'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except RuntimeError as exc:
        if 'outbound probe node' in str(exc).lower():
            raise OutboundUnavailable() from exc
        raise translate_engine_exception(exc) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _require_manage(request):
    from rbac.services import user_has_permissions

    if not user_has_permissions(request.user, ['netops.monitoring.manage']):
        raise PermissionDenied('没有管理出向探测的权限。')


def _history_hours(request, default=24):
    try:
        hours = int(request.query_params.get('history_hours') or default)
    except (TypeError, ValueError):
        raise ValidationError('history_hours 必须是整数')
    return max(1, min(hours, 168))


def _parse_time(value, label):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValidationError(f'{label} 必须是 ISO 8601 时间') from exc


class OutboundProbeViewSet(NetopsServiceViewSet):
    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)
    rbac_permissions = {
        'list': 'netops.monitoring.view',
        'targets': 'netops.monitoring.view',
        'target': 'netops.monitoring.view',
        'target_history': 'netops.monitoring.view',
        'egress': 'netops.monitoring.view',
        'run': 'netops.monitoring.view',
    }

    def list(self, request):
        from netops.engine.services import outbound_probe_service

        payload = _run(
            outbound_probe_service.get_outbound_status,
            history_hours=_history_hours(request),
            tenant_id='',
        )
        return Response(payload)

    @action(detail=False, methods=['get', 'post'], url_path='targets')
    def targets(self, request):
        from netops.engine.services import outbound_probe_service

        if request.method == 'GET':
            items = _run(outbound_probe_service.list_outbound_targets, tenant_id='')
            return Response({'items': items, 'total': len(items)})

        _require_manage(request)
        payload = dict(request.data) if isinstance(request.data, dict) else {}
        target_id = str(payload.get('id') or '') or None
        result = _run(
            outbound_probe_service.upsert_outbound_target,
            payload, target_id=target_id, tenant_id='',
        )
        mirror_event(
            request,
            action='netops.monitoring.outbound_target.save',
            title=f"保存出向探测目标 {result.get('target_name') or ''}",
            resource_type='netops.monitoring.outbound_target',
            resource_id=str(result.get('id') or ''),
            resource_name=str(result.get('target_name') or ''),
        )
        return Response(result, status=status.HTTP_201_CREATED if not target_id else status.HTTP_200_OK)

    @action(
        detail=False, methods=['get', 'put', 'patch', 'delete'],
        url_path=r'targets/(?P<target_id>[^/.]+)',
    )
    def target(self, request, target_id=None):
        from netops.engine.services import outbound_probe_service

        if request.method == 'GET':
            items = _run(outbound_probe_service.list_outbound_targets, tenant_id='')
            for item in items:
                if str(item.get('id')) == str(target_id):
                    return Response(item)
            raise NotFound('出向探测目标不存在')

        _require_manage(request)
        if request.method == 'DELETE':
            deleted = _run(
                outbound_probe_service.delete_outbound_target,
                target_id, tenant_id='',
            )
            if not deleted:
                raise NotFound('出向探测目标不存在')
            mirror_event(
                request,
                action='netops.monitoring.outbound_target.delete',
                title='删除出向探测目标',
                resource_type='netops.monitoring.outbound_target',
                resource_id=str(target_id),
            )
            return Response(status=status.HTTP_204_NO_CONTENT)

        payload = dict(request.data) if isinstance(request.data, dict) else {}
        if request.method == 'PATCH':
            current = next(
                (
                    item for item in _run(
                        outbound_probe_service.list_outbound_targets, tenant_id='',
                    )
                    if str(item.get('id')) == str(target_id)
                ),
                None,
            )
            if current is None:
                raise NotFound('出向探测目标不存在')
            merged = {
                'target_name': current.get('target_name'),
                'host': current.get('host'),
                'port': current.get('port'),
                'probe_type': current.get('probe_type'),
                'group_name': current.get('group_name'),
                'url': current.get('url'),
                'expected_status_code': current.get('expected_status_code'),
                'expected_keyword': current.get('expected_keyword'),
                'timeout_ms': current.get('timeout_ms'),
                'enabled': bool(current.get('enabled') or current.get('is_active')),
            }
            merged.update(payload)
            payload = merged
        result = _run(
            outbound_probe_service.upsert_outbound_target,
            payload, target_id=target_id, tenant_id='',
        )
        mirror_event(
            request,
            action='netops.monitoring.outbound_target.save',
            title=f"保存出向探测目标 {result.get('target_name') or ''}",
            resource_type='netops.monitoring.outbound_target',
            resource_id=str(result.get('id') or target_id),
            resource_name=str(result.get('target_name') or ''),
        )
        return Response(result)

    @action(
        detail=False, methods=['get'],
        url_path=r'targets/(?P<target_id>[^/.]+)/history',
    )
    def target_history(self, request, target_id=None):
        from netops.engine.services import outbound_probe_service

        start_time = request.query_params.get('start_time') or None
        end_time = request.query_params.get('end_time') or None
        if start_time and end_time:
            start = _parse_time(start_time, 'start_time')
            end = _parse_time(end_time, 'end_time')
            if end < start:
                raise ValidationError('end_time 必须晚于 start_time')
            if end - start > timedelta(days=7):
                raise ValidationError('查询区间不能超过 7 天')
        payload = _run(
            outbound_probe_service.get_outbound_target_history,
            target_id=target_id,
            history_hours=_history_hours(request),
            start_time=start_time,
            end_time=end_time,
            tenant_id='',
        )
        if payload is None:
            raise NotFound('出向探测目标不存在')
        return Response(payload)

    @action(detail=False, methods=['post'], url_path='egress')
    def egress(self, request):
        _require_manage(request)
        from netops.engine.services import outbound_probe_service

        _run(outbound_probe_service.record_outbound_egress_snapshot)
        detected = _run(outbound_probe_service.detect_egress_ip)
        mirror_event(
            request,
            action='netops.monitoring.outbound_egress.record',
            title='记录出向出口 IP 快照',
            resource_type='netops.monitoring.outbound_egress',
            metadata={
                'public_ip_source': detected.get('public_ip_source') if isinstance(detected, dict) else None,
            },
        )
        return Response(detected if isinstance(detected, dict) else {})

    @action(detail=False, methods=['post'], url_path='run')
    def run(self, request):
        _require_manage(request)
        from netops.engine.services import outbound_probe_service

        payload = request.data if isinstance(request.data, dict) else {}
        result = _run(
            outbound_probe_service.run_outbound_probe_once,
            include_egress_ip=bool(payload.get('include_egress_ip')),
        )
        mirror_event(
            request,
            action='netops.monitoring.outbound_probe.run',
            title='手动执行出向探测',
            resource_type='netops.monitoring.outbound_probe',
            resource_id=str(result.get('run_id') or '') if isinstance(result, dict) else '',
            summary=str(result.get('status') or '') if isinstance(result, dict) else '',
        )
        return Response(result)


class OutboundEgressEventsView(NetopsAPIView):
    """出口 IP 观测历史（对齐上游 outbound-egress-events 端点）。"""

    netops_module = 'monitoring'
    required_permissions = ('netops.monitoring.view',)

    def get(self, request):
        with engine_connection() as conn:
            payload = _run(
                outbound_egress_ops.egress_events, conn, request.query_params,
            )
        return Response(payload)
