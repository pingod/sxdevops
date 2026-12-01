"""站内消息接口。"""
from rest_framework.decorators import action
from rest_framework.response import Response

from . import notifications
from .views import NetopsServiceViewSet, translate_engine_exception


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class NetopsNotificationViewSet(NetopsServiceViewSet):
    """当前账号的站内消息；消息按账号隔离，不提供跨用户查询。"""

    rbac_permissions = {
        'list': 'netops.view',
        'summary': 'netops.view',
        'read': 'netops.view',
        'read_all': 'netops.view',
        'destroy': 'netops.view',
        'clear': 'netops.view',
    }

    def list(self, request):
        return Response(_run(
            notifications.list_notifications,
            self.netops_user(),
            request.query_params,
        ))

    @action(detail=False, methods=['get'], url_path='summary')
    def summary(self, request):
        return Response(_run(notifications.summary, self.netops_user()))

    @action(detail=True, methods=['post'], url_path='read')
    def read(self, request, pk=None):
        return Response(_run(notifications.mark_read, self.netops_user(), pk))

    @action(detail=False, methods=['post'], url_path='read-all')
    def read_all(self, request):
        return Response(_run(notifications.mark_all_read, self.netops_user()))

    @action(detail=False, methods=['post'], url_path='clear')
    def clear(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        return Response(_run(
            notifications.clear_notifications,
            self.netops_user(),
            data.get('scope') or 'read',
        ))

    def destroy(self, request, pk=None):
        return Response(_run(
            notifications.delete_notification, self.netops_user(), pk,
        ))
