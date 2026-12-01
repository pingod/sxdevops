"""Telemetry 接收器配置发布作业。"""

from netops.core.db import engine_connection
from netops.core.jobs import register


@register('telemetry_publish')
def publish_queued_telemetry_config():
    from . import telemetry_publish_service

    with engine_connection() as conn:
        return int(telemetry_publish_service.publish_pending(conn, limit=20)['processed'] or 0)
