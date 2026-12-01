"""Playbook 实时执行 WebSocket 路由。"""
from __future__ import annotations

from django.conf import settings
from django.urls import re_path


def _build():
    if not getattr(settings, 'NETOPS_ENABLED', False):
        return []
    from netops import features

    if not features.module_enabled('automation'):
        return []
    from .consumers import JobMonitorConsumer, PlaybookExecutionConsumer

    return [
        re_path(
            r'ws/netops/playbook-executions/(?P<execution_id>[0-9a-fA-F-]{8,64})/$',
            PlaybookExecutionConsumer.as_asgi(),
        ),
        re_path(
            r'ws/netops/jobs/(?P<job_id>[A-Za-z0-9_-]{1,64})/$',
            JobMonitorConsumer.as_asgi(),
        ),
    ]


websocket_urlpatterns = _build()