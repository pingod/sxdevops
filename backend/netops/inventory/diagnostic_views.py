"""只读诊断编排接口：剧本选项、计划生成、按授权步骤执行与粘贴输出解析。

全部接口只读：计划不连接设备；执行只跑本地 ICMP/TCP 与设备已发布平台动作中的
``get_*`` 只读检查；粘贴解析完全在本地完成，不触达模型或外部服务。
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event, mirror_failure
from netops.core.db import engine_connection
from netops.core.views import NetopsAPIView, translate_engine_exception

from . import diagnostic_ops

READ_PERMISSION = 'netops.device.view'
RUN_PERMISSION = 'netops.device.manage'


class DiagnosticThrottled(APIException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_detail = '诊断执行过于频繁，请稍后重试。'
    default_code = 'diagnostic_throttled'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except diagnostic_ops.DiagnosticThrottled as exc:
        raise DiagnosticThrottled(str(exc)) from exc
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except LookupError as exc:
        raise NotFound(str(exc)) from exc
    except PermissionError as exc:
        raise PermissionDenied(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


def _payload(request):
    return request.data if isinstance(request.data, dict) else {}


class DiagnosticOptionsView(NetopsAPIView):
    """``GET /api/netops/devices/diagnostic-options/``。"""

    netops_module = 'inventory'
    required_permissions = (READ_PERMISSION,)

    def get(self, request):
        return Response(diagnostic_ops.options())


class DiagnosticPlanView(NetopsAPIView):
    """``POST /api/netops/devices/{device_id}/diagnostic-plan/``。"""

    netops_module = 'inventory'
    required_permissions = (READ_PERMISSION,)

    def post(self, request, device_id):
        with engine_connection() as conn:
            payload = _run(diagnostic_ops.build_plan, conn, device_id, _payload(request))
        return Response(payload)


class DiagnosticRunView(NetopsAPIView):
    """``POST /api/netops/devices/{device_id}/diagnostic-run/``。"""

    netops_module = 'inventory'
    required_permissions = (RUN_PERMISSION,)

    def post(self, request, device_id):
        data = _payload(request)
        try:
            with engine_connection() as conn:
                payload = _run(
                    diagnostic_ops.run_plan, conn, device_id, data, self.netops_user(),
                )
        except Exception:
            mirror_failure(
                request,
                action='netops.device.diagnostic_run',
                title='只读诊断执行失败',
                error='诊断执行失败，请检查设备平台、授权步骤与连通性。',
                resource_type='netops_device',
                resource_id=str(device_id or ''),
            )
            raise
        passed = [
            step for step in payload.get('steps') or [] if step.get('status') == 'passed'
        ]
        mirror_event(
            request,
            action='netops.device.diagnostic_run',
            title=f'只读诊断 {payload.get("playbook") or ""}'.strip(),
            summary=f'{payload.get("state") or "-"}，通过 {len(passed)} 个步骤',
            severity='info' if passed else 'warning',
            resource_type='netops_device',
            resource_id=str(device_id or ''),
            metadata={
                'playbook': payload.get('playbook'),
                'state': payload.get('state'),
                'authorized_steps': payload.get('authorized_steps') or [],
                'passed_steps': len(passed),
            },
        )
        return Response(payload)


class DiagnosticPasteView(NetopsAPIView):
    """``POST /api/netops/devices/{device_id}/diagnostic-paste/``。"""

    netops_module = 'inventory'
    required_permissions = (READ_PERMISSION,)

    def post(self, request, device_id):
        with engine_connection() as conn:
            payload = _run(diagnostic_ops.parse_pasted, conn, device_id, _payload(request))
        return Response(payload)
