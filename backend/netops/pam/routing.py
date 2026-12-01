"""PAM 受控终端与远程桌面 WebSocket 路由。"""
from django.conf import settings
from django.urls import re_path


def _build():
    if not getattr(settings, 'NETOPS_ENABLED', False):
        return []
    from netops import features

    if not features.module_enabled('pam'):
        return []
    from .consumers import PamTakeoverConsumer, PamTerminalConsumer
    from .remote_desktop_consumer import PamRemoteDesktopConsumer

    return [
        re_path(
            r'ws/netops/pam/takeover/(?P<session_id>[A-Za-z0-9_-]{1,100})/$',
            PamTakeoverConsumer.as_asgi(),
        ),
        re_path(
            r'ws/netops/pam/remote-desktop/(?P<ticket>[A-Za-z0-9_-]{32,100})/$',
            PamRemoteDesktopConsumer.as_asgi(),
        ),
        re_path(
            r'ws/netops/pam/(?P<session_token>[A-Za-z0-9_-]{8,200})/$',
            PamTerminalConsumer.as_asgi(),
        ),
    ]


websocket_urlpatterns = _build()