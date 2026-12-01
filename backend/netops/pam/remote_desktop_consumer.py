"""PAM 远程桌面 WebSocket 隧道：浏览器 ⇄ Django ⇄ Guacamole。"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from . import remote_desktop

logger = logging.getLogger(__name__)

MAX_WS_FRAME_BYTES = 16 * 1024 * 1024
LEASE_REFRESH_SECONDS = 10
MAX_SESSION_SECONDS = remote_desktop.MAX_SESSION_SECONDS
RECORDING_CLOSE_WAIT_SECONDS = 5.0


class PamRemoteDesktopConsumer(AsyncWebsocketConsumer):
    """代理 Guacamole websocket-tunnel，浏览器不接触目标凭据。"""

    async def connect(self):
        self.ticket = self.scope['url_route']['kwargs'].get('ticket', '')
        self.session = await database_sync_to_async(remote_desktop.claim_ticket)(self.ticket)
        if not self.session:
            await self.close(code=4401)
            return
        self.session_id = str(self.session.get('id') or '')
        self.upstream = None
        self.tasks = []
        self._started_at = time.monotonic()

        try:
            await self._open_upstream()
        except Exception as exc:  # noqa: BLE001 - 统一关闭并告知浏览器
            code = getattr(exc, 'code', '') or 'REMOTE_DESKTOP_UNAVAILABLE'
            logger.warning('Remote desktop session %s failed: %s', self.session_id, code)
            await database_sync_to_async(remote_desktop.close_session)(
                self.session_id, reason=f'connect_failed:{code}'
            )
            await self.accept(subprotocol='guacamole')
            await self.send(text_data=json.dumps({
                'type': 'error',
                'message': '远程桌面网关不可用，请检查 Guacamole 配置或稍后重试',
            }, ensure_ascii=False))
            await self.close(code=1011)
            return

        await self.accept(subprotocol='guacamole')
        await database_sync_to_async(remote_desktop.heartbeat)(
            self.session_id, activate=True
        )
        self.tasks = [
            asyncio.create_task(self._server_to_client()),
            asyncio.create_task(self._lease_watchdog()),
        ]

    async def _open_upstream(self):
        from netops.engine.services.guacamole_service import (
            build_connection_parameters,
            create_connection,
        )

        context = await database_sync_to_async(remote_desktop.load_context)(self.session)
        self.context = context
        spool_path, guacd_dir = remote_desktop.recording_locations(self.session_id)
        parameters = build_connection_parameters(
            protocol=context['protocol'],
            hostname=context['target_host'],
            port=context['target_port'],
            username=context['username'],
            password=context['password'],
            profile=context['profile'],
            guac_recording_dir=guacd_dir,
            recording_name=context['recording_name'],
        )
        self.guacamole = await create_connection(
            session_id=self.session_id,
            protocol=context['protocol'],
            parameters=parameters,
        )
        await database_sync_to_async(self._store_spool_path)(str(spool_path))

        import websockets

        self.upstream = await websockets.connect(
            self.guacamole.websocket_url,
            subprotocols=['guacamole'],
            max_size=MAX_WS_FRAME_BYTES,
            open_timeout=15,
            close_timeout=5,
        )

    def _store_spool_path(self, spool_path):
        from netops.core.db import engine_connection

        with engine_connection() as conn:
            conn.execute(
                'UPDATE pam_sessions SET recording_spool_path = ?, updated_at = ? WHERE id = ?',
                (spool_path, remote_desktop._iso(), self.session_id),
            )
            conn.commit()

    async def receive(self, text_data=None, bytes_data=None):
        if not self.upstream:
            return
        payload = bytes_data if bytes_data is not None else text_data
        if payload is None:
            return
        if len(payload) > MAX_WS_FRAME_BYTES:
            await self.close(code=1009)
            return
        try:
            await self.upstream.send(payload)
        except Exception:  # noqa: BLE001 - 上游已关闭
            await self.close(code=4000)

    async def _server_to_client(self):
        try:
            async for message in self.upstream:
                if isinstance(message, str):
                    await self.send(text_data=message)
                else:
                    await self.send(bytes_data=message)
        except Exception:  # noqa: BLE001 - 上游关闭或解码失败
            pass
        finally:
            try:
                await self.close(code=1000)
            except Exception:  # noqa: BLE001 - 已关闭
                pass

    async def _lease_watchdog(self):
        while True:
            await asyncio.sleep(LEASE_REFRESH_SECONDS)
            if time.monotonic() - self._started_at > MAX_SESSION_SECONDS:
                await self._shutdown('maximum_duration')
                return
            alive = await database_sync_to_async(remote_desktop.heartbeat)(
                self.session_id, activate=False
            )
            if not alive:
                await self._shutdown('session_revoked')
                return

    async def _shutdown(self, reason):
        self._close_reason = reason
        for task in self.tasks:
            task.cancel()
        try:
            await self.close(code=4000)
        except Exception:  # noqa: BLE001 - 已关闭
            pass

    async def disconnect(self, close_code):
        reason = getattr(self, '_close_reason', '') or 'client_disconnect'
        if self.upstream is not None:
            try:
                await self.upstream.close()
            except Exception:  # noqa: BLE001 - 上游已关闭
                pass
        for task in getattr(self, 'tasks', []) or []:
            if not task.done():
                task.cancel()
        if getattr(self, 'guacamole', None) is not None:
            try:
                from netops.engine.services.guacamole_service import release_authorization

                await release_authorization(self.guacamole)
            except Exception:  # noqa: BLE001 - 令牌会自然过期
                pass
        session_id = getattr(self, 'session_id', '')
        if not session_id:
            return
        spool_path = str(
            (getattr(self, 'context', {}) or {}).get('spool_path') or ''
        )
        recording_closed = False
        if spool_path:
            recording_closed = await asyncio.to_thread(
                self._wait_for_recording, spool_path
            )
        duration = await database_sync_to_async(remote_desktop.close_session)(
            session_id, reason=reason, recording_closed=recording_closed
        )
        self._mirror_close(session_id, reason, duration)
        if recording_closed:
            asyncio.create_task(
                asyncio.to_thread(remote_desktop.finalize_recording, session_id, spool_path)
            )

    @staticmethod
    def _wait_for_recording(spool_path):
        path = Path(spool_path)
        deadline = time.monotonic() + RECORDING_CLOSE_WAIT_SECONDS
        last = None
        while time.monotonic() < deadline:
            try:
                stat = path.stat()
            except OSError:
                time.sleep(0.25)
                continue
            current = (stat.st_size, stat.st_mtime_ns)
            if stat.st_size > 0 and current == last:
                return True
            last = current
            time.sleep(0.25)
        try:
            return path.stat().st_size > 0
        except OSError:
            return False

    @staticmethod
    def _mirror_close(session_id, reason, duration):
        try:
            from eventwall.services import record_event

            record_event(
                module='netops',
                category='netops',
                action='pam.remote_desktop.close',
                title=f'关闭远程桌面会话 {session_id}',
                summary=f'原因 {reason}，持续 {duration} 秒',
                resource_module='netops',
                resource_type='netops_pam_session',
                resource_id=session_id,
            )
        except Exception:  # noqa: BLE001 - 审计失败不影响会话
            logger.warning('remote desktop eventwall mirror failed', exc_info=True)