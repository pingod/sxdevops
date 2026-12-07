"""PAM 远程桌面：资产档案、一次性票据与 Guacamole 会话生命周期。

隧道由 ``netops.pam.remote_desktop_consumer`` 代理到自建 Guacamole；未配置
``GUACAMOLE_JSON_SECRET_KEY`` 或 Guacamole 不可达时接口返回明确错误，
不会回落到浏览器直连目标主机。
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from datetime import timedelta
from pathlib import Path

from netops.core.db import engine_connection

PROTOCOLS = ('rdp', 'vnc')
DEFAULT_TENANT = 'tenant-default'
LEASE_SECONDS = 60
MAX_SESSION_SECONDS = 8 * 60 * 60
TICKET_TTL_SECONDS = 90
RECORDING_SUFFIX = '.guac'
MAX_BATCH_PROFILE_ASSETS = 200
MAX_PROFILE_ASSET_ID = 200


def _service():
    from netops.engine.services import pam_remote_desktop

    return pam_remote_desktop


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value=None):
    return (value or _now()).isoformat()


def _parse(value):
    from datetime import datetime, timezone

    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def list_profiles(asset_id):
    service = _service()
    with engine_connection() as conn:
        asset = service.load_asset(conn, str(asset_id or '').strip())
        if not asset:
            raise LookupError('资产不存在')
        return {
            'asset_id': str(asset.get('id')),
            'asset_hostname': str(asset.get('hostname') or ''),
            'items': service.list_asset_profiles(conn, str(asset.get('id'))),
        }


def save_profile(asset_id, protocol, payload, *, actor=''):
    service = _service()
    protocol = str(protocol or '').strip().lower()
    if protocol not in PROTOCOLS:
        raise ValueError('远程桌面协议无效')
    with engine_connection() as conn:
        asset = service.load_asset(conn, str(asset_id or '').strip())
        if not asset:
            raise LookupError('资产不存在')
        profile = service.save_asset_profile(
            conn, str(asset.get('id')), protocol, payload or {}, str(actor or '')
        )
        conn.commit()
    return profile


def list_profiles_batch(asset_ids, user):
    """批量读取调用者可见资产的远程桌面档案。

    与上游 ``GET /pam/remote-desktop-profiles`` 对齐：资产 ID 去重、单条
    长度与单次数量受限，范围过滤由引擎 ``list_scoped_profiles`` 完成。
    """
    normalized = []
    for raw in asset_ids or []:
        value = str(raw or '').strip()
        if not value:
            continue
        if len(value) > MAX_PROFILE_ASSET_ID:
            raise ValueError('资产标识不能超过 200 个字符。')
        if value not in normalized:
            normalized.append(value)
    if not normalized:
        return {'asset_ids': [], 'items': [], 'by_asset': {}, 'count': 0}
    if len(normalized) > MAX_BATCH_PROFILE_ASSETS:
        raise ValueError('单次最多查询 200 个资产的远程桌面档案。')
    service = _service()
    with engine_connection() as conn:
        rows = service.list_scoped_profiles(conn, user or {}, normalized)
    by_asset = {asset_id: [] for asset_id in normalized}
    items = []
    for row in rows or []:
        item = dict(row)
        asset_id = str(item.get('asset_id') or '')
        if asset_id in by_asset:
            items.append(item)
            by_asset[asset_id].append(item)
    return {
        'asset_ids': normalized,
        'items': items,
        'by_asset': by_asset,
        'count': len(items),
    }


def _approved_request(conn, *, asset_id, requester_username, now):
    row = conn.execute(
        """SELECT id FROM pam_access_requests
            WHERE asset_id = ? AND requester_username = ? AND status = 'approved'
              AND (expires_at IS NULL OR expires_at = '' OR expires_at > ?)
            ORDER BY created_at DESC LIMIT 1""",
        (asset_id, requester_username, now),
    ).fetchone()
    return row is not None


def _profile_for_session(conn, asset_id, protocol):
    row = conn.execute(
        'SELECT * FROM asset_remote_desktop_profiles WHERE asset_id = ? AND protocol = ?',
        (asset_id, protocol),
    ).fetchone()
    if not row:
        raise ValueError('该资产尚未配置远程桌面档案')
    profile = dict(row)
    if not bool(profile.get('enabled')):
        raise ValueError('远程桌面档案已停用')
    return profile


def _validate_host(host):
    host = str(host or '').strip()
    if not host or len(host) > 253:
        raise ValueError('资产管理地址无效')
    if any(char in host for char in '/?#@\r\n\t'):
        raise ValueError('资产管理地址无效')
    try:
        import ipaddress

        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    labels = host.rstrip('.').split('.')
    if not labels or any(
        not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
        for label in labels
    ):
        raise ValueError('资产管理地址无效')
    return host


def recording_locations(session_id):
    """返回 (backend spool 路径, guacd 侧目录)。"""
    from netops.engine.core.config import settings

    root_value = str(os.getenv('GUACAMOLE_RECORDING_DIR', '') or '').strip()
    root = Path(
        root_value or (Path(settings.STORAGE_SPOOL_ROOT) / 'remote_desktop_recordings')
    ).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    directory = (root / session_id).resolve()
    try:
        directory.relative_to(root)
    except ValueError as exc:
        raise ValueError('录像路径配置无效') from exc
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink():
        raise ValueError('录像路径配置无效')
    # guacd 以 UID 1000 写入共享卷；应用以 root 运行时把会话目录交给它。
    # shortcut: 固定 1000；更换 guacd 镜像用户时需同步调整。
    if hasattr(os, 'geteuid') and os.geteuid() == 0:
        try:
            os.chown(directory, 1000, 1000)
        except OSError:
            pass
    guacd_root = str(os.getenv('GUACAMOLE_GUACD_RECORDING_DIR', '/recordings') or '/recordings')
    if not guacd_root.startswith('/') or '..' in Path(guacd_root).parts:
        raise ValueError('录像路径配置无效')
    return directory / f'{session_id}{RECORDING_SUFFIX}', f'{guacd_root.rstrip("/")}/{session_id}'


def create_session(
    payload,
    *,
    requester_username,
    requester_user_id,
    can_operate,
    mfa_verified=False,
    tenant_id=DEFAULT_TENANT,
):
    data = payload if isinstance(payload, dict) else {}
    asset_id = str(data.get('asset_id') or '').strip()
    if not asset_id:
        raise ValueError('请选择资产')
    protocol = str(data.get('protocol') or '').strip().lower()
    if protocol not in PROTOCOLS:
        raise ValueError('远程桌面协议无效')
    level = str(data.get('access_level') or 'normal').strip().lower()
    if level not in {'normal', 'admin'}:
        raise ValueError('访问级别无效')
    reason = str(data.get('reason') or '').strip()
    if len(reason) < 3:
        raise ValueError('请填写发起远程桌面的原因')
    if level == 'admin':
        if not can_operate:
            raise PermissionError('特权远程桌面需要受控会话操作权限')
        if not mfa_verified:
            raise PermissionError('特权远程桌面需要 MFA 动态码验证')

    service = _service()
    now = _now()
    now_iso = _iso(now)
    with engine_connection() as conn:
        asset = service.load_asset(conn, asset_id)
        if not asset:
            raise LookupError('资产不存在')
        if not can_operate and not _approved_request(
            conn,
            asset_id=asset_id,
            requester_username=requester_username,
            now=now_iso,
        ):
            raise PermissionError('请先提交并通过该资产的访问申请')
        profile = _profile_for_session(conn, asset_id, protocol)
        username, _password = service.resolve_remote_desktop_credentials(
            conn, asset, profile, protocol, level
        )
        target_host = _validate_host(asset.get('management_ip'))
        device_row = conn.execute(
            'SELECT id FROM devices WHERE asset_id = ? ORDER BY id LIMIT 1', (asset_id,)
        ).fetchone()
        device_id = str(dict(device_row).get('id') or '') if device_row else ''

        session_id = service.build_session_id(protocol)
        ticket, ticket_hash, expires = service.build_session_ticket()
        target_name = str(asset.get('hostname') or target_host)
        spool_path, _guacd_dir = recording_locations(session_id)
        conn.execute(
            """INSERT INTO pam_sessions (
                   id, tenant_id, asset_id, device_id, requester_username, access_level,
                   session_kind, login_username, connect_method, target_ip, target_port,
                   target_hostname, status, session_token, token_expires_at, token_consumed,
                   remote_desktop_protocol, remote_desktop_profile_id,
                   remote_desktop_ticket_hash, remote_desktop_requester_id,
                   remote_desktop_recording_closed, recording_status, storage_status,
                   recording_spool_path, created_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, 'remote_desktop', ?, 'web', ?, ?, ?,
                         'pending', NULL, ?, 0, ?, ?, ?, ?, FALSE, 'not_started',
                         'LEGACY', ?, ?, ?)""",
            (
                session_id,
                str(tenant_id or DEFAULT_TENANT),
                asset_id,
                device_id,
                str(requester_username or ''),
                level,
                username,
                target_host,
                int(profile.get('port') or (3389 if protocol == 'rdp' else 5900)),
                target_name,
                _iso(expires),
                protocol,
                str(profile.get('id') or ''),
                ticket_hash,
                str(requester_user_id or ''),
                str(spool_path),
                now_iso,
                now_iso,
            ),
        )
        conn.commit()

    return {
        'session_id': session_id,
        'session_token': ticket,
        'expires_in_seconds': TICKET_TTL_SECONDS,
        'protocol': protocol,
        'access_level': level,
        'connect': {'ws_url': f'/ws/netops/pam/remote-desktop/{ticket}/'},
        'asset': {
            'id': asset_id,
            'hostname': target_name,
            'management_ip': target_host,
        },
    }


def _ticket_digest(ticket):
    return hashlib.sha256(str(ticket or '').encode('utf-8')).hexdigest()


def claim_ticket(ticket):
    """校验并占用一次性远程桌面票据，返回会话行。"""
    service = _service()
    ticket = str(ticket or '').strip()
    if not service.valid_ticket_format(ticket):
        return None
    digest = _ticket_digest(ticket)
    now = _now()
    now_iso = _iso(now)
    lease_until = _iso(now + timedelta(seconds=LEASE_SECONDS))
    with engine_connection() as conn:
        row = conn.execute(
            """SELECT * FROM pam_sessions
                WHERE remote_desktop_ticket_hash = ?
                  AND status = 'pending'
                  AND token_consumed = 0
                  AND token_expires_at > ?
                LIMIT 1""",
            (digest, now_iso),
        ).fetchone()
        if not row:
            return None
        session = dict(row)
        if not service.compare_ticket(
            str(session.get('remote_desktop_ticket_hash') or ''), digest
        ):
            return None
        cursor = conn.execute(
            """UPDATE pam_sessions
                  SET token_consumed = 1, status = 'connecting',
                      remote_desktop_lease_owner = ?, remote_desktop_lease_until = ?,
                      updated_at = ?
                WHERE id = ? AND status = 'pending' AND token_consumed = 0""",
            ('gateway', lease_until, now_iso, session['id']),
        )
        conn.commit()
        if getattr(cursor, 'rowcount', 0) != 1:
            return None
    return session


def load_context(session):
    service = _service()
    session = dict(session or {})
    with engine_connection() as conn:
        asset = service.load_asset(conn, str(session.get('asset_id') or ''))
        if not asset:
            raise LookupError('资产不存在')
        profile = _profile_for_session(
            conn,
            str(session.get('asset_id') or ''),
            str(session.get('remote_desktop_protocol') or ''),
        )
        username, password = service.resolve_remote_desktop_credentials(
            conn,
            asset,
            profile,
            str(session.get('remote_desktop_protocol') or ''),
            str(session.get('access_level') or 'normal'),
        )
    return {
        'asset': asset,
        'profile': profile,
        'username': username,
        'password': password,
        'protocol': str(session.get('remote_desktop_protocol') or ''),
        'target_host': str(session.get('target_ip') or ''),
        'target_port': int(profile.get('port') or 0),
        'spool_path': str(session.get('recording_spool_path') or ''),
        'recording_name': str(session.get('id') or ''),
    }


def heartbeat(session_id, *, activate=False):
    now = _now()
    now_iso = _iso(now)
    lease_until = _iso(now + timedelta(seconds=LEASE_SECONDS))
    with engine_connection() as conn:
        if activate:
            cursor = conn.execute(
                """UPDATE pam_sessions
                      SET status = 'active',
                          connected_at = COALESCE(connected_at, ?),
                          remote_desktop_lease_until = ?, updated_at = ?
                    WHERE id = ? AND status IN ('connecting', 'active')""",
                (now_iso, lease_until, now_iso, session_id),
            )
        else:
            cursor = conn.execute(
                """UPDATE pam_sessions
                      SET remote_desktop_lease_until = ?, updated_at = ?
                    WHERE id = ? AND status IN ('connecting', 'active')""",
                (lease_until, now_iso, session_id),
            )
        conn.commit()
    return getattr(cursor, 'rowcount', 0) == 1


def active_session_status(session_id):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT status FROM pam_sessions WHERE id = ?', (session_id,)
        ).fetchone()
    return str(dict(row).get('status') or '') if row else ''


def close_session(session_id, *, reason='client_disconnect', recording_closed=False):
    now = _now()
    now_iso = _iso(now)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT connected_at, recording_spool_path FROM pam_sessions WHERE id = ?',
            (session_id,),
        ).fetchone()
        duration = 0
        connected_at = _parse(dict(row).get('connected_at')) if row else None
        if connected_at:
            duration = max(0, int((now - connected_at).total_seconds()))
        conn.execute(
            """UPDATE pam_sessions
                  SET status = 'closed', closed_at = ?, close_reason = ?,
                      duration_seconds = ?, remote_desktop_recording_closed = ?,
                      remote_desktop_lease_until = NULL,
                      recording_status = CASE WHEN ? THEN 'captured' ELSE recording_status END,
                      storage_status = CASE
                          WHEN ? AND COALESCE(recording_spool_path, '') <> '' THEN 'PENDING'
                          ELSE storage_status END,
                      updated_at = ?
                WHERE id = ?""",
            (
                now_iso,
                str(reason or 'client_disconnect')[:200],
                duration,
                bool(recording_closed),
                bool(recording_closed),
                bool(recording_closed),
                now_iso,
                session_id,
            ),
        )
        conn.commit()
    return duration


def finalize_recording(session_id, spool_path):
    from netops.engine.services.pam_recording_storage import finalize_pam_recording

    try:
        return bool(finalize_pam_recording(session_id, spool_path))
    except Exception:  # noqa: BLE001 - 录像保留在 spool，不阻断会话关闭
        return False


def recover_expired_sessions():
    return _service().recover_expired_remote_desktop_sessions()