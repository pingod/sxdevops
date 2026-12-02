"""IPAM / 拓扑事件触发增量刷新接口。

读取最近事件记录与注入事件都要求 ``netops.ipam.manage``：注入会直接失效
IPAM 前缀索引并排队增量刷新，属于运维写动作；记录里只有设备主机名与 IP，
不包含凭据、团体名或引擎内部字段。
"""
from __future__ import annotations

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import ipam_event_ops

PERMISSION = 'netops.ipam.manage'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _int_param(params, name, default):
    try:
        return int(params.get(name) or default)
    except (TypeError, ValueError):
        return default


class IpamEventIngestView(NetopsAPIView):
    """接收一条设备事件并触发定向增量刷新。"""

    netops_module = 'ipam'
    required_permissions = (PERMISSION,)

    def post(self, request):
        data = dict(request.data) if isinstance(request.data, dict) else {}
        try:
            with engine_connection() as conn:
                result = _run(
                    ipam_event_ops.ingest,
                    conn, self.netops_user(), data,
                    actor=request.user.get_username(),
                )
        except Exception as exc:  # noqa: BLE001
            mirror_failure(
                request,
                action='netops.ipam.event_ingest',
                title='IPAM 事件增量刷新失败',
                error=str(exc) or 'IPAM 事件增量刷新失败。',
                resource_type='netops.ipam.event_ingest',
                resource_id=str(data.get('device_id') or ''),
            )
            raise
        mirror_event(
            request,
            action='netops.ipam.event_ingest',
            title=f"IPAM 事件增量刷新：{result['event_type_label']}",
            result='success' if result['accepted'] else 'failure',
            severity='info' if result['accepted'] else 'warning',
            summary=(
                '已触发定向刷新' if result['accepted'] and not result['debounced']
                else '去抖窗口内，已跳过' if result['debounced']
                else result['reason']
            ),
            resource_type='netops.ipam.event_ingest',
            resource_id=result['device'].get('id') or str(data.get('device_id') or ''),
            resource_name=result['device'].get('hostname') or '',
            metadata={
                'event_type': result['event_type'],
                'actions': result['actions'],
                'debounced': result['debounced'],
            },
        )
        return Response(result)


class IpamEventListView(NetopsAPIView):
    """分页浏览最近的事件触发记录。"""

    netops_module = 'ipam'
    required_permissions = (PERMISSION,)

    def get(self, request):
        params = request.query_params
        with engine_connection() as conn:
            payload = _run(
                ipam_event_ops.list_events,
                conn, self.netops_user(),
                page=_int_param(params, 'page', 1),
                page_size=_int_param(params, 'page_size', 20),
                device_id=params.get('device_id') or '',
            )
        return Response(payload)
