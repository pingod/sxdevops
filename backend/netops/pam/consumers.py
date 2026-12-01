"""PAM 受控终端 WebSocket 消费者（SSH 代理 + 命令审计 + 录像）。"""
from __future__ import annotations

import json
import logging
import threading
import time

import paramiko
from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncWebsocketConsumer, WebsocketConsumer

from netops.engine.services.pam_audit_service import (
    CommandAssembler,
    assess_command,
    build_command_submission,
    mark_command_event,
    persist_command_submission,
    record_command_output,
    redact_output,
)
from netops.engine.services.pam_recording_storage import recording_spool_path

from . import control, services, terminal

logger = logging.getLogger(__name__)

IDLE_TIMEOUT_SECONDS = 5 * 60
MAX_SESSION_SECONDS = 60 * 60
STATE_POLL_SECONDS = 3
READ_CHUNK = 4096


def _now_iso():
    return terminal._iso()


def _safe_ssh_message(error):
    try:
        from netops.engine.drivers.ssh_compat import (
            build_ssh_error_guidance,
            get_ssh_error_code,
        )

        raw = str(error or '').strip()
        code = get_ssh_error_code(raw)
        if code:
            return f'{code}: {build_ssh_error_guidance(raw)}', code
    except Exception:  # noqa: BLE001 - 错误归类失败时使用通用提示
        pass
    return 'SSH 连接失败，请检查资产凭据与网络连通性', 'ssh_connection_failed'


class PamTerminalConsumer(WebsocketConsumer):
    """浏览器 ⇄ Django ⇄ SSH 的受控终端。

    协议：``{"type":"input","data":...}``、``{"type":"resize","cols","rows"}``；
    输出为 ``{"type":"output","data":...}``，另有 ``connected``/``error``/``notice``。
    """

    def connect(self):
        self.session_token = self.scope['url_route']['kwargs'].get('session_token', '')
        session = terminal.validate_session_token(self.session_token)
        if not session:
            self.accept()
            self.send(text_data=json.dumps({
                'type': 'error',
                'message': '会话令牌无效或已过期，请重新发起受控终端',
            }, ensure_ascii=False))
            self.close(code=4401)
            return

        self.session = session
        self.session_id = str(session.get('id') or '')
        self._send_lock = threading.Lock()
        self._record_lock = threading.Lock()
        self._reading = False
        self._last_activity = time.monotonic()
        self._started_at = time.monotonic()
        self._active_command_id = None
        self._previous_hash = str(session.get('last_event_hash') or '') or None
        self._command_index = 0
        self._command_history = []
        self._assembler = CommandAssembler()
        self._recording_path = ''

        context = terminal.load_session_context(session)
        self.device = context['device']
        self.asset = context['asset']
        self.target_ip = context['ip']
        self.username = context['username']
        password = context['password']
        port = context['port']

        if not self.target_ip or not self.username or not password:
            terminal.mark_session_error(self.session_id, 'missing_credentials')
            self.accept()
            self.send(text_data=json.dumps({
                'type': 'error',
                'message': '缺少可用的登录凭据，请联系管理员完善资产凭据',
            }, ensure_ascii=False))
            self.close(code=4410)
            return

        self.accept()
        self._paused = False
        self._takeover_actor = ''
        self._joined_group = False
        self._join_group()
        try:
            self._connect_ssh(password, port)
        except Exception as exc:  # noqa: BLE001 - 统一转换为安全提示
            message, code = _safe_ssh_message(exc)
            logger.warning('PAM SSH connection failed for %s (%s)', self.session_id, code)
            terminal.mark_session_error(self.session_id, f'ssh_connection_failed:{code}')
            terminal_record_error(self.session_id, code)
            self.send(text_data=json.dumps({'type': 'error', 'message': message}, ensure_ascii=False))
            self.close(code=1011)
            self._cleanup_transport()
            return

        self._start_recording()
        terminal.activate_session(
            self.session_id,
            spool_path=self._recording_path,
            login_username=self.username,
        )
        self._reading = True
        self._read_thread = threading.Thread(target=self._read_ssh_output, daemon=True)
        self._read_thread.start()
        self._watchdog_thread = threading.Thread(target=self._watchdog, daemon=True)
        self._watchdog_thread.start()

        terminal_record_event(
            action='pam.terminal.connect',
            title=f'建立 PAM 受控终端：{self._target_name()}',
            summary=f'{self.username}@{self.target_ip}:{port} 会话 {self.session_id}',
            severity='info',
            resource_id=self.session_id,
            resource_name=self._target_name(),
        )
        self.send(text_data=json.dumps({
            'type': 'connected',
            'message': f'已连接 {self._target_name()}（{self.target_ip}），会话已录像并审计',
            'session_id': self.session_id,
        }, ensure_ascii=False))

    # ── SSH ────────────────────────────────────────────────────────

    # ── 实时干预 ────────────────────────────────────────────────────

    def _join_group(self):
        try:
            async_to_sync(self.channel_layer.group_add)(
                control.group_name(self.session_id), self.channel_name
            )
            self._joined_group = True
        except Exception:  # noqa: BLE001 - 无消息层时退化为单机终端
            self._joined_group = False
            logger.warning('PAM session group join failed', exc_info=True)

    def _leave_group(self):
        if not getattr(self, '_joined_group', False):
            return
        try:
            async_to_sync(self.channel_layer.group_discard)(
                control.group_name(self.session_id), self.channel_name
            )
        except Exception:  # noqa: BLE001 - 断开阶段忽略
            pass
        self._joined_group = False

    def pam_control(self, event):
        """处理管理员干预与接管方输入（组播事件）。"""
        payload = (event or {}).get('payload') or {}
        action = str(payload.get('action') or '').strip().lower()
        actor = str(payload.get('actor') or '').strip()
        reason = str(payload.get('reason') or '').strip()
        if action == 'notify':
            self._notice(f'管理员 {actor or ""}：{reason}', 'warning')
        elif action == 'pause':
            self._paused = True
            self._notice(f'管理员 {actor or ""} 已暂停本会话输入。', 'warning')
        elif action == 'resume':
            self._paused = False
            self._notice('管理员已恢复本会话输入。', 'info')
        elif action == 'takeover':
            self._takeover_actor = actor
            self._notice(
                f'管理员 {actor or ""} 已接管本会话，您的输入暂被锁定。', 'warning'
            )
        elif action == 'takeover_end':
            self._takeover_actor = ''
            self._notice('管理员已结束接管，输入已恢复。', 'info')
        elif action == 'terminate':
            self._notice('管理员已终止本会话。', 'error')
            self._stop('admin_terminate')
        elif action == 'input':
            if self._takeover_actor and not self._paused:
                raw = str(payload.get('data') or '')
                channel = getattr(self, 'ssh_channel', None)
                if raw and channel:
                    self._last_activity = time.monotonic()
                    try:
                        channel.send(raw)
                    except Exception:  # noqa: BLE001 - SSH 已断开
                        pass
                    for command in self._assembler.feed(raw):
                        self._record_command(command, actor=self._takeover_actor)
        elif action == 'resize':
            if self._takeover_actor:
                try:
                    cols = max(20, min(int(payload.get('cols') or 80), 400))
                    rows = max(5, min(int(payload.get('rows') or 24), 200))
                    if getattr(self, 'ssh_channel', None):
                        self.ssh_channel.resize_pty(width=cols, height=rows)
                except Exception:  # noqa: BLE001 - 尺寸调整失败忽略
                    pass

    def _connect_ssh(self, password, port):
        from ops.ssh_known_hosts import policy

        self.ssh_client = paramiko.SSHClient()
        self.ssh_client.set_missing_host_key_policy(policy())
        self.ssh_client.connect(
            hostname=self.target_ip,
            port=int(port or 22),
            username=self.username,
            password=password,
            timeout=15,
            banner_timeout=20,
            auth_timeout=20,
            look_for_keys=False,
            allow_agent=False,
        )
        self.ssh_channel = self.ssh_client.invoke_shell(
            term='xterm-256color', width=80, height=24
        )
        self.ssh_channel.settimeout(0.0)

    def _target_name(self):
        return str(
            self.asset.get('hostname')
            or self.device.get('hostname')
            or self.target_ip
        ).strip()

    def _cleanup_transport(self):
        for handle in (getattr(self, 'ssh_channel', None), getattr(self, 'ssh_client', None)):
            try:
                if handle:
                    handle.close()
            except Exception:  # noqa: BLE001 - 关闭失败不影响清理
                pass
        self.ssh_channel = None
        self.ssh_client = None

    # ── 录像 ────────────────────────────────────────────────────────

    def _start_recording(self):
        try:
            path = recording_spool_path(self.session_id, '.cast')
            header = {
                'version': 2,
                'width': 80,
                'height': 24,
                'timestamp': int(time.time()),
                'title': f'PAM Session: {self.username}@{self.target_ip}',
                'env': {'TERM': 'xterm-256color'},
            }
            path.write_text(json.dumps(header) + '\n', encoding='utf-8')
            self._recording_path = str(path)
        except Exception:  # noqa: BLE001 - 录像不可用不阻断终端
            logger.warning('PAM recording init failed for %s', self.session_id, exc_info=True)
            self._recording_path = ''

    def _append_recording(self, text):
        if not self._recording_path:
            return
        try:
            entry = [round(time.monotonic() - self._started_at, 3), 'o', text]
            with self._record_lock:
                with open(self._recording_path, 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(entry, ensure_ascii=False) + '\n')
        except Exception:  # noqa: BLE001 - 录像写入失败不影响终端
            pass

    # ── 输入 / 输出 ─────────────────────────────────────────────────

    def receive(self, text_data=None, bytes_data=None):
        if not text_data or not getattr(self, 'ssh_channel', None):
            return
        try:
            data = json.loads(text_data)
        except (TypeError, ValueError):
            return
        kind = data.get('type')
        if kind == 'input':
            self._last_activity = time.monotonic()
            if getattr(self, '_paused', False) or getattr(self, '_takeover_actor', ''):
                return
            raw = str(data.get('data') or '')
            if not raw:
                return
            try:
                self.ssh_channel.send(raw)
            except Exception:  # noqa: BLE001 - SSH 已断开，交给读线程收尾
                return
            for command in self._assembler.feed(raw):
                self._record_command(command)
        elif kind == 'resize':
            try:
                cols = max(20, min(int(data.get('cols') or 80), 400))
                rows = max(5, min(int(data.get('rows') or 24), 200))
                self.ssh_channel.resize_pty(width=cols, height=rows)
            except Exception:  # noqa: BLE001 - 尺寸调整失败忽略
                pass
        elif kind == 'ping':
            self.send(text_data=json.dumps({'type': 'pong'}))

    def _record_command(self, command, actor=None):
        try:
            platform = str(self.device.get('platform') or 'unknown')
            decision = assess_command(
                command,
                vendor_platform=platform,
                context={},
                asset={
                    'criticality': self.device.get('criticality')
                    or self.device.get('importance')
                    or 'normal'
                },
                source_type='interactive',
                history=self._command_history,
            )
            self._command_index += 1
            submission = build_command_submission(
                tenant_id=str(self.session.get('tenant_id') or terminal.DEFAULT_TENANT),
                session_id=self.session_id,
                actor_id=str(actor or self.session.get('requester_username') or ''),
                device_id=str(self.session.get('device_id') or ''),
                source_type='interactive',
                command_index=self._command_index,
                decision=decision,
                vendor_platform=platform,
                cli_mode='unknown',
                previous_hash=self._previous_hash,
                enforcement_mode='audit_only',
            )
            operation = submission['operation']
            command_event = submission['command']
            self._previous_hash = operation.get('event_hash') or self._previous_hash
            self._active_command_id = command_event['id']
            self._command_history.append(decision.command_safe)
            persist_command_submission(submission)
            mark_command_event(
                command_event['id'],
                accepted_state='accepted',
                execution_status='executing',
                started_at=_now_iso(),
            )
        except Exception:  # noqa: BLE001 - 审计失败不影响交互
            logger.warning('PAM command audit failed for %s', self.session_id, exc_info=True)

    def _read_ssh_output(self):
        while self._reading:
            channel = getattr(self, 'ssh_channel', None)
            if not channel:
                break
            try:
                if channel.recv_ready():
                    raw = channel.recv(READ_CHUNK)
                    if not raw:
                        break
                    text = raw.decode('utf-8', errors='replace')
                    safe, _categories = redact_output(text)
                    self._send_output(safe)
                    self._append_recording(safe)
                    self._record_output(safe)
                    continue
                if channel.exit_status_ready():
                    break
                time.sleep(0.02)
            except Exception:  # noqa: BLE001 - 读错误意味着连接已断
                break
        self._reading = False
        try:
            self.close(code=1000)
        except Exception:  # noqa: BLE001 - 已关闭时忽略
            pass

    def _send_output(self, text):
        if not text:
            return
        try:
            with self._send_lock:
                self.send(text_data=json.dumps({'type': 'output', 'data': text}, ensure_ascii=False))
        except Exception:  # noqa: BLE001 - 客户端已断开
            self._reading = False
        if self._takeover_actor:
            try:
                async_to_sync(self.channel_layer.group_send)(
                    control.group_name(self.session_id),
                    {
                        'type': 'pam.control',
                        'payload': {'action': 'output', 'data': text},
                    },
                )
            except Exception:  # noqa: BLE001 - 无接管方或消息层不可用
                pass

    def _record_output(self, text):
        command_id = self._active_command_id
        if not command_id or not text.strip():
            return
        try:
            record_command_output(command_event_id=command_id, output=text, device_state='observed')
            mark_command_event(
                command_id, execution_status='completed', finished_at=_now_iso()
            )
        except Exception:  # noqa: BLE001 - 输出审计失败不影响终端
            pass

    # ── 看门狗 ──────────────────────────────────────────────────────

    def _watchdog(self):
        warned_idle = False
        while self._reading:
            time.sleep(STATE_POLL_SECONDS)
            if not self._reading:
                return
            if time.monotonic() - self._started_at > MAX_SESSION_SECONDS:
                self._notice('会话已达到 60 分钟时限，已自动断开。', 'error')
                self._stop('max_duration')
                return
            idle = time.monotonic() - self._last_activity
            if idle >= IDLE_TIMEOUT_SECONDS:
                self._notice('会话空闲超过 5 分钟，已自动断开。', 'error')
                self._stop('idle_timeout')
                return
            if not warned_idle and idle >= IDLE_TIMEOUT_SECONDS - 60:
                warned_idle = True
                self._notice('会话已空闲 4 分钟，1 分钟内无操作将被自动断开。', 'warning')
            elif idle < IDLE_TIMEOUT_SECONDS - 60:
                warned_idle = False
            state = terminal.session_state(self.session_id)
            if not state or str(state.get('status') or '') not in terminal.OPEN_STATUSES:
                self._notice('管理员已终止该受控会话。', 'error')
                self._stop('admin_kill')
                return

    def _notice(self, message, level='info'):
        try:
            self.send(text_data=json.dumps(
                {'type': 'notice', 'level': level, 'message': message},
                ensure_ascii=False,
            ))
        except Exception:  # noqa: BLE001 - 已断开
            pass

    def _stop(self, reason):
        self._reading = False
        self._close_reason = reason
        try:
            self.close(code=4000)
        except Exception:  # noqa: BLE001 - 已关闭
            pass

    # ── 收尾 ────────────────────────────────────────────────────────

    def disconnect(self, close_code):
        self._reading = False
        self._leave_group()
        self._cleanup_transport()
        reader = getattr(self, '_read_thread', None)
        if reader and reader.is_alive():
            reader.join(timeout=2)
        if not getattr(self, 'session_id', ''):
            return
        duration = terminal.close_session(
            self.session_id,
            reason=getattr(self, '_close_reason', '') or 'user_disconnect',
        )
        terminal_record_event(
            action='pam.terminal.close',
            title=f'关闭 PAM 受控终端：{self._target_name() if hasattr(self, "asset") else self.session_id}',
            summary=f'会话 {self.session_id} 持续 {duration} 秒',
            severity='info',
            resource_id=self.session_id,
        )
        if self._recording_path:
            threading.Thread(
                target=terminal.finalize_recording,
                args=(self.session_id, self._recording_path),
                daemon=True,
            ).start()


# ── 事件墙与录像辅助（模块级，便于测试与复用） ─────────────────────


def terminal_record_event(*, action, title, summary='', severity='info', resource_id='', resource_name=''):
    try:
        from eventwall.services import record_event

        record_event(
            module='netops',
            category='netops',
            action=action,
            title=title,
            summary=summary,
            severity=severity,
            resource_module='netops',
            resource_type='netops_pam_session',
            resource_id=resource_id,
            resource_name=resource_name,
        )
    except Exception:  # noqa: BLE001 - 审计失败不影响终端
        logger.warning('PAM eventwall mirror failed', exc_info=True)


def terminal_record_error(session_id, code):
    terminal_record_event(
        action='pam.terminal.error',
        title=f'PAM 受控终端连接失败：{session_id}',
        summary=f'SSH 失败分类 {code}',
        severity='warning',
        resource_id=session_id,
    )

class PamTakeoverConsumer(AsyncWebsocketConsumer):
    """管理员实时接管终端：加入会话组，转发输入并广播接管状态。

    使用一次性 WebSocket 票据认证（``?ticket=...``），票据在连接时消费；
    会话组按会话 ID 命名，只有持 ``netops.pam.operate`` 的管理员能加入。
    """

    async def connect(self):
        from urllib.parse import parse_qs

        from channels.db import database_sync_to_async

        from rbac.services import user_has_permissions
        from rbac.ws_tickets import consume_websocket_ticket

        self.session_id = str(
            self.scope['url_route']['kwargs'].get('session_id') or ''
        )
        query = parse_qs((self.scope.get('query_string') or b'').decode('latin-1'))
        ticket_key = (query.get('ticket') or [''])[0]
        self.user = await database_sync_to_async(consume_websocket_ticket)(ticket_key)
        if not self.user:
            await self.close(code=4401)
            return
        allowed = bool(
            getattr(self.user, 'is_superuser', False)
            or await database_sync_to_async(user_has_permissions)(
                self.user, ['netops.pam.operate']
            )
        )
        if not allowed:
            await self.close(code=4403)
            return
        session = await database_sync_to_async(services.get_session)(self.session_id)
        if not session:
            await self.close(code=4404)
            return
        if str(session.get('status') or '') not in terminal.OPEN_STATUSES:
            await self.close(code=4409)
            return
        self.group = control.group_name(self.session_id)
        self.actor = self.user.get_username()
        self.closed = False
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps({
            'type': 'takeover_ready',
            'session_id': self.session_id,
            'actor': self.actor,
            'target': str(session.get('target_hostname') or ''),
            'requester': str(session.get('requester_username') or ''),
        }, ensure_ascii=False))

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            data = json.loads(text_data)
        except (TypeError, ValueError):
            return
        kind = data.get('type')
        if kind == 'input':
            raw = str(data.get('data') or '')
            if not raw:
                return
            await self.channel_layer.group_send(self.group, {
                'type': 'pam.control',
                'payload': {'action': 'input', 'data': raw, 'actor': self.actor},
            })
        elif kind == 'resize':
            await self.channel_layer.group_send(self.group, {
                'type': 'pam.control',
                'payload': {
                    'action': 'resize',
                    'cols': data.get('cols') or 80,
                    'rows': data.get('rows') or 24,
                    'actor': self.actor,
                },
            })
        elif kind == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))

    async def pam_control(self, event):
        """接管方接收终端输出与其他干预通知。"""
        payload = (event or {}).get('payload') or {}
        action = str(payload.get('action') or '').strip().lower()
        try:
            if action == 'output' and payload.get('data'):
                await self.send(text_data=json.dumps({
                    'type': 'output', 'data': payload['data'],
                }, ensure_ascii=False))
            elif action in {'notify', 'pause', 'resume', 'takeover', 'takeover_end', 'terminate'}:
                await self.send(text_data=json.dumps({
                    'type': 'notice',
                    'action': action,
                    'actor': str(payload.get('actor') or ''),
                    'message': str(payload.get('reason') or ''),
                }, ensure_ascii=False))
        except Exception:  # noqa: BLE001 - 客户端已断开
            pass

    async def disconnect(self, close_code):
        if getattr(self, 'closed', True):
            return
        self.closed = True
        from channels.db import database_sync_to_async

        try:
            await self.channel_layer.group_discard(self.group, self.channel_name)
            await database_sync_to_async(control.record_intervention)(
                session_id=self.session_id,
                action='takeover_end',
                actor_id=self.actor,
                reason='结束实时接管',
            )
        except Exception:  # noqa: BLE001 - 收尾失败不回滚接管审计
            logger.warning('PAM takeover cleanup failed', exc_info=True)
        try:
            await self.channel_layer.group_send(self.group, {
                'type': 'pam.control',
                'payload': {
                    'action': 'takeover_end',
                    'actor': self.actor,
                    'reason': '结束实时接管',
                },
            })
        except Exception:  # noqa: BLE001 - 组已空
            pass
