"""Windows 资产 WinRM 管理接口。

吸收 NEXORA ``api/windows_management.py``：资产 WinRM 连通性探测、系统概览、
服务清单与受控启停。所有远端操作都由 vendored 引擎的受约束 WinRM 驱动完成，
视图层只做参数校验、RBAC 与事件墙镜像。
"""
from __future__ import annotations

from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from netops.core.audit import mirror_event
from netops.core.views import NetopsServiceViewSet, translate_engine_exception

from . import windows

SERVICE_ACTIONS = ('start', 'stop', 'restart')
MAX_REASON_LENGTH = 500
MAX_SEARCH_LENGTH = 200
MAX_STATUS_LENGTH = 32


def _service():
    from netops.engine.services import windows_management_service

    return windows_management_service.service


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class PamWindowsViewSet(NetopsServiceViewSet):
    """Windows 资产 WinRM 连通性、概览与服务管理。"""

    netops_module = 'pam'
    rbac_permissions = {
        'list': 'netops.pam.view',
        'summary': 'netops.pam.view',
        'services': 'netops.pam.view',
        'test': 'netops.pam.operate',
        'service_action': 'netops.pam.operate',
    }

    def list(self, request):
        search = str(request.query_params.get('search') or '').strip()[
            :MAX_SEARCH_LENGTH
        ]
        payload = _run(
            windows.list_windows_assets,
            search=search,
            limit=request.query_params.get('limit') or windows.DEFAULT_LIMIT,
        )
        return Response(payload)

    @action(detail=True, methods=['post'])
    def test(self, request, pk=None):
        payload = _run(_service().test_connection, pk, self.netops_user())
        mirror_event(
            request=request,
            action='windows.asset.test',
            title='测试 Windows WinRM 连通性',
            summary=' · '.join(
                part for part in (
                    str(payload.get('hostname') or ''),
                    str(payload.get('caption') or ''),
                ) if part
            ),
            resource_type='physical_asset',
            resource_id=str(pk),
            resource_name=str(payload.get('hostname') or ''),
            metadata={
                'reachable': bool(payload.get('reachable')),
                'version': str(payload.get('version') or ''),
            },
        )
        return Response(payload)

    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        return Response(_run(_service().get_summary, pk, self.netops_user()))

    @action(detail=True, methods=['get'])
    def services(self, request, pk=None):
        pagination = self.get_pagination(default_page_size=20)
        search = str(request.query_params.get('search') or '').strip()[
            :MAX_SEARCH_LENGTH
        ]
        service_status = str(request.query_params.get('status') or '').strip()[
            :MAX_STATUS_LENGTH
        ]
        payload = _run(
            _service().list_services,
            pk,
            self.netops_user(),
            page=pagination.page,
            page_size=pagination.page_size,
            search=search,
            status=service_status,
        )
        return Response(payload)

    @action(
        detail=True, methods=['post'],
        url_path=r'services/(?P<service_name>[A-Za-z0-9_.-]{1,256})/actions',
    )
    def service_action(self, request, pk=None, service_name=None):
        data = request.data if isinstance(request.data, dict) else {}
        service_action = str(data.get('action') or '').strip().lower()
        if service_action not in SERVICE_ACTIONS:
            raise ValidationError({'action': ['仅支持 start、stop、restart']})
        if data.get('confirm') is not True:
            raise ValidationError({'confirm': ['服务变更需要显式确认']})
        reason = str(data.get('reason') or '').strip()
        if not reason:
            raise ValidationError({'reason': ['请填写变更原因']})
        if len(reason) > MAX_REASON_LENGTH:
            raise ValidationError(
                {'reason': [f'变更原因不能超过 {MAX_REASON_LENGTH} 字']}
            )
        payload = _run(
            _service().action_service,
            pk,
            service_name,
            service_action,
            confirm=True,
            reason=reason,
            user=self.netops_user(),
        )
        before = payload.get('before') or {}
        after = payload.get('after') or {}
        mirror_event(
            request=request,
            action='windows.service.action',
            title=f'Windows 服务 {service_action}',
            summary=f'{service_name} · {before.get("State") or "?"} → {after.get("State") or "?"}',
            severity='warning',
            resource_type='physical_asset',
            resource_id=str(pk),
            resource_name=str(service_name or ''),
            metadata={
                'service_name': str(service_name or ''),
                'action': service_action,
                'reason': reason,
                'before_state': str(before.get('State') or ''),
                'after_state': str(after.get('State') or ''),
            },
        )
        return Response(payload)