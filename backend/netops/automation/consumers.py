"""Playbook 实时执行的 WebSocket 订阅。

浏览器用 ``/api/auth/ws-ticket/`` 换取一次性票据后连接
``/ws/netops/playbook-executions/<execution_id>/?ticket=...``。消费者只转发
执行组播事件；每次连接都会重新校验账号状态与 ``netops.playbook.view``。
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings


def _ticket_from_scope(scope):
    query = parse_qs(scope.get('query_string', b'').decode('utf-8', errors='replace'))
    return query.get('ticket', [''])[0]


@database_sync_to_async
def _resolve_user(ticket_key):
    from rbac.ws_tickets import consume_websocket_ticket

    return consume_websocket_ticket(ticket_key)


@database_sync_to_async
def _allowed(user):
    from rbac.services import user_has_permissions

    if not user or not user.is_active:
        return None
    if not user_has_permissions(user, ['netops.playbook.view']):
        return None
    return user


class PlaybookExecutionConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.execution_id = str(
            self.scope['url_route']['kwargs'].get('execution_id') or ''
        )
        self.group = ''
        if not getattr(settings, 'NETOPS_ENABLED', False):
            await self.close(code=4403)
            return
        try:
            from netops import features

            if not features.module_enabled('automation'):
                await self.close(code=4403)
                return
        except Exception:  # noqa: BLE001 - 模块状态异常时按关闭处理
            await self.close(code=4403)
            return

        user = await _resolve_user(_ticket_from_scope(self.scope))
        user = await _allowed(user)
        if not user:
            await self.close(code=4401)
            return

        from netops.automation import playbook_runs

        snapshot = await database_sync_to_async(playbook_runs.execution_ws_snapshot)(
            self.execution_id
        )
        if snapshot is None:
            await self.close(code=4404)
            return

        self.group = playbook_runs.group_name(self.execution_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps(
            {'type': 'snapshot', **snapshot}, ensure_ascii=False,
        ))

    async def disconnect(self, code):
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)
        self.group = ''

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            message = json.loads(text_data)
        except (TypeError, ValueError):
            return
        if isinstance(message, dict) and message.get('type') == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))

    async def execution_event(self, message):
        event = message.get('event') if isinstance(message, dict) else None
        if isinstance(event, dict):
            await self.send(text_data=json.dumps(event, ensure_ascii=False))