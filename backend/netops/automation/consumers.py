"""Playbook 实时执行与作业监控的 WebSocket 订阅。

浏览器用 ``/api/auth/ws-ticket/`` 换取一次性票据后连接
``/ws/netops/playbook-executions/<execution_id>/?ticket=...``。消费者只转发
执行组播事件；每次连接都会重新校验账号状态与 ``netops.playbook.view``。

作业监控连接 ``/ws/netops/jobs/<job_id>/?ticket=...``，校验
``netops.job.view``；消费者轮询数据库推送日志与队列变化，不依赖跨进程
channel layer。
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings

logger = logging.getLogger('netops.automation')

JOB_TERMINAL_STATUSES = {
    'succeeded', 'partially_failed', 'failed', 'cancelled', 'timeout',
}
JOB_POLL_SECONDS = 1.0
JOB_TERMINAL_IDLE_POLLS = 5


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


@database_sync_to_async
def _job_allowed(user):
    from rbac.services import user_has_permissions

    if not user or not user.is_active:
        return None
    if not user_has_permissions(user, ['netops.job.view']):
        return None
    return user


def _state_marker(state):
    """轮询只在作业行、目标状态、事件或队列占用变化时推送。"""
    job = state.get('job') or {}
    queue = state.get('queue') or {}
    queued = queue.get('queued') or {}
    targets = state.get('targets') or []
    events = state.get('events') or []
    return (
        job.get('updated_at'),
        job.get('status'),
        job.get('progress'),
        job.get('success_count'),
        job.get('failed_count'),
        tuple((item.get('id'), item.get('status')) for item in targets),
        tuple(item.get('id') for item in events[:1]),
        queued.get('dispatchable'),
        queued.get('blocked_device'),
        queued.get('blocked_site'),
        queued.get('blocked_vendor'),
        tuple(
            (item.get('site_id'), item.get('global_running'))
            for item in queue.get('sites') or []
        ),
        tuple(
            (item.get('vendor'), item.get('global_running'))
            for item in queue.get('vendors') or []
        ),
    )


def _server_time():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class JobMonitorConsumer(AsyncWebsocketConsumer):
    """作业监控订阅：DB 轮询，不依赖跨进程 channel layer。

    浏览器用一次性票据连接 ``ws/netops/jobs/<job_id>/?ticket=...``，首帧
    返回作业快照、最近日志与队列占用；之后每秒检查一次，只有发生变化的
    才推送增量。作业进入终态后再空闲 5 个轮询周期即停止轮询。
    """

    async def connect(self):
        self.job_id = str(self.scope['url_route']['kwargs'].get('job_id') or '')
        self.task = None
        self.log_cursor = 0
        self.marker = None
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
        user = await _job_allowed(user)
        if not user:
            await self.close(code=4401)
            return

        from netops.automation import job_monitor

        state = await database_sync_to_async(job_monitor.job_ws_state)(self.job_id)
        if state is None:
            await self.close(code=4404)
            return
        logs = await database_sync_to_async(job_monitor.list_job_logs)(
            self.job_id, limit=100, tail=True
        )
        self.log_cursor = int(logs.get('cursor') or 0)
        self.marker = _state_marker(state)
        await self.accept()
        await self.send(text_data=json.dumps(
            {
                'type': 'snapshot',
                **state,
                'logs': logs,
                'server_time': _server_time(),
            },
            ensure_ascii=False,
        ))
        self.task = asyncio.create_task(self._poll())

    async def disconnect(self, code):
        if self.task:
            self.task.cancel()
            self.task = None

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            message = json.loads(text_data)
        except (TypeError, ValueError):
            return
        if isinstance(message, dict) and message.get('type') == 'ping':
            await self.send(text_data=json.dumps(
                {'type': 'pong', 'server_time': _server_time()}
            ))

    async def _poll(self):
        from netops.automation import job_monitor

        idle_after_terminal = 0
        while True:
            await asyncio.sleep(JOB_POLL_SECONDS)
            try:
                state = await database_sync_to_async(job_monitor.job_ws_state)(
                    self.job_id
                )
                if state is None:
                    await self.send(text_data=json.dumps(
                        {'type': 'error', 'message': '作业不存在或已被删除'},
                        ensure_ascii=False,
                    ))
                    return
                logs = await database_sync_to_async(job_monitor.list_job_logs)(
                    self.job_id, after_seq=self.log_cursor, limit=200
                )
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - 单次轮询失败继续
                logger.warning('作业实时日志轮询失败: %s', self.job_id, exc_info=True)
                continue

            marker = _state_marker(state)
            has_logs = bool(logs.get('items'))
            changed = has_logs or marker != self.marker
            if has_logs:
                self.log_cursor = int(logs.get('cursor') or self.log_cursor)
            if changed:
                self.marker = marker
                await self.send(text_data=json.dumps(
                    {
                        'type': 'update',
                        **state,
                        'logs': logs,
                        'server_time': _server_time(),
                    },
                    ensure_ascii=False,
                ))

            if (state.get('job') or {}).get('status') in JOB_TERMINAL_STATUSES:
                if changed:
                    idle_after_terminal = 0
                else:
                    idle_after_terminal += 1
                    if idle_after_terminal >= JOB_TERMINAL_IDLE_POLLS:
                        return
