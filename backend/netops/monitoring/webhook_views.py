"""Grafana 告警 Webhook 接入视图。

Grafana 无法携带平台登录态，因此该端点不使用会话认证，改用服务端配置的
共享令牌（``NETOPS_GRAFANA_WEBHOOK_TOKEN``）校验；令牌未配置时直接 503，
避免匿名写入告警表。
"""
from __future__ import annotations

import hmac

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from netops.core.db import engine_connection
from netops.core.views import translate_engine_exception

from . import grafana_webhook

TOKEN_HEADER = 'X-Netops-Webhook-Token'


def _run(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001 - 统一引擎异常边界
        raise translate_engine_exception(exc) from exc


class GrafanaAlertWebhookView(APIView):
    """接收 Grafana 统一告警，写入告警事件与活动记录。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get_permissions(self):
        return [AllowAny()]

    def post(self, request):
        token = str(getattr(settings, 'NETOPS_GRAFANA_WEBHOOK_TOKEN', '') or '').strip()
        if not token:
            return Response(
                {
                    'code': 'webhook_not_configured',
                    'message': 'Grafana Webhook 未启用：请先配置 NETOPS_GRAFANA_WEBHOOK_TOKEN。',
                },
                status=503,
            )
        supplied = str(request.headers.get(TOKEN_HEADER) or '')
        # compare_digest 对含非 ASCII 的 str 会抛 TypeError，统一按字节比较。
        if not hmac.compare_digest(supplied.encode('utf-8'), token.encode('utf-8')):
            return Response(
                {'code': 'webhook_token_invalid', 'message': 'Webhook 令牌无效。'},
                status=403,
            )
        payload = request.data
        if not isinstance(payload, dict):
            return Response(
                {'code': 'invalid_payload', 'message': '请求体必须是 JSON 对象。'},
                status=400,
            )
        with engine_connection() as conn:
            result = _run(grafana_webhook.ingest, conn, payload)
        return Response(result)


__all__ = ['GrafanaAlertWebhookView', 'TOKEN_HEADER']
