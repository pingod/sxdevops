"""PAM 受控终端：会话创建、一次性令牌与 SSH 连接上下文。

浏览器只拿到一次性会话令牌，从不接触设备凭据。会话行写入
``pam_sessions``；WebSocket 消费者（``netops.pam.consumers``）在令牌校验
通过后用服务端解析的凭据建立 SSH，并把命令/输出写入审计表。
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from netops.core.db import engine_connection

SESSION_TOKEN_TTL_MINUTES = 5
DEFAULT_TENANT = 'tenant-default'
OPEN_STATUSES = ('connecting', 'active')
SESSION_KINDS = {'ssh_terminal'}


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value=None):
    return (value or _now()).isoformat()


def _parse(value):
    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _resolve_credentials(device, asset, access_level):
    """解析登录凭据；返回值只留在服务端。"""
    from netops.engine.services.vault_service import resolve_device_credentials

    resolved = resolve_device_credentials(dict(device or {}))
    level = 'admin' if access_level == 'admin' else 'normal'
    username = str(resolved.get(f'{level}_username') or '').strip()
    password = str(resolved.get(f'{level}_password') or '')
    if not password:
        username = str(resolved.get('username') or '').strip()
        password = str(resolved.get('password') or '')
    if not username:
        username = str(
            (asset or {}).get(f'{level}_username')
            or (asset or {}).get('username')
            or ('Administrator' if level == 'admin' else 'admin')
        ).strip()
    return username, password


def _resolve_port(device):
    from netops.engine.services.connection_profile import resolve_ssh_port

    try:
        return int(resolve_ssh_port(dict(device or {})) or 22)
    except Exception:  # noqa: BLE001 - 端口解析失败回落 22
        return 22


def _approved_request(conn, *, asset_id, requester_username, now):
    row = conn.execute(
        """SELECT id, access_level, expires_at
             FROM pam_access_requests
            WHERE asset_id = ?
              AND requester_username = ?
              AND status = 'approved'
              AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
            ORDER BY created_at DESC
            LIMIT 1""",
        (asset_id, requester_username, now),
    ).fetchone()
    return dict(row) if row else None


def create_terminal_session(
    payload,
    *,
    requester_username,
    requester_user_id,
    can_operate,
    tenant_id=DEFAULT_TENANT,
):
    """创建受控 Web 终端会话并返回一次性令牌。

    ``can_operate`` 为真（受控会话操作权限或管理员）时可直接发起；
    普通账号必须持有该资产审批通过且未过期的访问申请。
    """
    data = payload if isinstance(payload, dict) else {}
    asset_id = str(data.get('asset_id') or '').strip()
    if not asset_id:
        raise ValueError('请选择资产')
    level = str(data.get('access_level') or 'normal').strip().lower()
    if level not in {'normal', 'admin'}:
        raise ValueError('访问级别无效')
    connect_method = str(data.get('connect_method') or 'web').strip().lower()
    if connect_method != 'web':
        raise ValueError('暂只支持 Web 受控终端')
    session_kind = str(data.get('session_kind') or 'ssh_terminal').strip() or 'ssh_terminal'
    if session_kind not in SESSION_KINDS:
        raise ValueError('会话类型无效')
    if level == 'admin' and not can_operate:
        raise PermissionError('特权访问需要受控会话操作权限')

    now = _now()
    now_iso = _iso(now)
    with engine_connection() as conn:
        asset_row = conn.execute(
            'SELECT * FROM physical_assets WHERE id = ?', (asset_id,)
        ).fetchone()
        if not asset_row:
            raise LookupError('资产不存在')
        asset = dict(asset_row)
        device_row = conn.execute(
            'SELECT * FROM devices WHERE asset_id = ? ORDER BY id LIMIT 1', (asset_id,)
        ).fetchone()
        if not device_row:
            raise LookupError('资产未关联网络设备，无法发起受控终端')
        device = dict(device_row)

        if not can_operate:
            if not _approved_request(
                conn,
                asset_id=asset_id,
                requester_username=requester_username,
                now=now_iso,
            ):
                raise PermissionError('请先提交并通过该资产的访问申请')

        ip = str(device.get('ip_address') or asset.get('management_ip') or '').strip()
        if not ip:
            raise ValueError('资产未配置管理 IP')
        username, password = _resolve_credentials(device, asset, level)
        if not username or not password:
            label = '特权' if level == 'admin' else '普通'
            raise ValueError(f'资产未配置可用的{label}登录凭据')
        port = _resolve_port(device)

        session_id = f'session-{uuid4().hex[:12]}'
        token = f'pam-sess-{secrets.token_urlsafe(32)}'
        expires = now + timedelta(minutes=SESSION_TOKEN_TTL_MINUTES)
        target_hostname = str(
            asset.get('hostname') or device.get('hostname') or ip
        ).strip()
        conn.execute(
            """INSERT INTO pam_sessions (
                   id, tenant_id, asset_id, device_id, requester_username,
                   access_level, session_kind, login_username, connect_method,
                   target_ip, target_port, target_hostname, status,
                   session_token, token_expires_at, token_consumed,
                   platform_user_id, recording_status, storage_status,
                   created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'connecting',
                         ?, ?, 0, ?, 'not_started', 'LEGACY', ?, ?)""",
            (
                session_id,
                str(tenant_id or DEFAULT_TENANT),
                asset_id,
                str(device.get('id') or ''),
                str(requester_username or ''),
                level,
                session_kind,
                username,
                connect_method,
                ip,
                port,
                target_hostname,
                token,
                _iso(expires),
                str(requester_user_id or ''),
                now_iso,
                now_iso,
            ),
        )
        conn.commit()

    return {
        'session_id': session_id,
        'session_token': token,
        'expires_in_seconds': SESSION_TOKEN_TTL_MINUTES * 60,
        'access_level': level,
        'session_kind': session_kind,
        'connect': {'ws_url': f'/ws/netops/pam/{token}/'},
        'asset': {
            'id': asset_id,
            'hostname': target_hostname,
            'management_ip': ip,
        },
    }


def validate_session_token(token):
    """校验一次性令牌；无效、已消费或过期时返回 ``None``。"""
    token = str(token or '').strip()
    if not token or len(token) > 200:
        return None
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM pam_sessions WHERE session_token = ?', (token,)
        ).fetchone()
    if not row:
        return None
    data = dict(row)
    if int(data.get('token_consumed') or 0) == 1:
        return None
    expires = _parse(data.get('token_expires_at'))
    if expires is not None and expires <= _now():
        return None
    if str(data.get('session_kind') or '') not in SESSION_KINDS:
        return None
    return data


def load_session_context(session):
    """按会话行解析目标地址与登录凭据（仅服务端使用）。"""
    session = dict(session or {})
    with engine_connection() as conn:
        device_row = conn.execute(
            'SELECT * FROM devices WHERE id = ?', (session.get('device_id'),)
        ).fetchone()
        asset_row = None
        if session.get('asset_id'):
            asset_row = conn.execute(
                'SELECT * FROM physical_assets WHERE id = ?', (session['asset_id'],)
            ).fetchone()
    device = dict(device_row) if device_row else {}
    asset = dict(asset_row) if asset_row else {}
    username, password = _resolve_credentials(
        device, asset, str(session.get('access_level') or 'normal')
    )
    ip = str(
        session.get('target_ip') or device.get('ip_address') or asset.get('management_ip') or ''
    ).strip()
    port = int(session.get('target_port') or _resolve_port(device))
    return {
        'device': device,
        'asset': asset,
        'username': username,
        'password': password,
        'ip': ip,
        'port': port,
    }


def activate_session(session_id, *, spool_path='', login_username=''):
    now = _iso()
    with engine_connection() as conn:
        conn.execute(
            """UPDATE pam_sessions
                  SET status = 'active', connected_at = ?, token_consumed = 1,
                      recording_spool_path = ?, recording_status = 'recording',
                      login_username = COALESCE(NULLIF(?, ''), login_username),
                      updated_at = ?
                WHERE id = ?""",
            (now, str(spool_path or ''), str(login_username or ''), now, session_id),
        )
        conn.commit()


def mark_session_error(session_id, reason):
    now = _iso()
    with engine_connection() as conn:
        conn.execute(
            """UPDATE pam_sessions
                  SET status = 'error', closed_at = ?, close_reason = ?,
                      token_consumed = 1, updated_at = ?
                WHERE id = ?""",
            (now, str(reason or 'ssh_connection_failed')[:200], now, session_id),
        )
        conn.commit()


def close_session(session_id, *, reason='user_disconnect', status='closed'):
    now = _now()
    now_iso = _iso(now)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT connected_at FROM pam_sessions WHERE id = ?', (session_id,)
        ).fetchone()
        duration = 0
        connected_at = _parse(dict(row).get('connected_at')) if row else None
        if connected_at:
            duration = max(0, int((now - connected_at).total_seconds()))
        conn.execute(
            """UPDATE pam_sessions
                  SET status = ?, closed_at = ?, close_reason = ?,
                      duration_seconds = ?, updated_at = ?
                WHERE id = ?""",
            (status, now_iso, str(reason or 'user_disconnect')[:200], duration, now_iso, session_id),
        )
        conn.commit()
    return duration


def session_state(session_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT status, close_reason FROM pam_sessions WHERE id = ?', (session_id,)
        ).fetchone()
    return dict(row) if row else None


def finalize_recording(session_id, spool_path):
    """把 spool 上传到对象存储；未配置存储时保留本地 spool 供下载。"""
    from netops.engine.services.pam_recording_storage import (
        finalize_pam_recording,
    )

    try:
        return bool(finalize_pam_recording(session_id, spool_path))
    except Exception:  # noqa: BLE001 - 录像保留在 spool，不阻断会话关闭
        return False