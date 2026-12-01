"""PAM 会话文件传输：SFTP 浏览、下载与上传，并写入引擎传输审计。

- 单次下载不超过 20 MB，上传不超过 10 MB，目录一次最多 500 项。
- 传输元数据（文件名、方向、SHA-256、大小）写入 ``pam_file_transfer_events``；
  命中敏感文件策略（配置/固件）时必须提供 MFA 动态码，否则拒绝并记录 BLOCK。
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import PurePosixPath

from netops.core.db import engine_connection

from . import services, terminal

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DIRECTORY_ENTRIES = 500


def _session(session_id):
    session = services.get_session(session_id)
    if not session:
        raise LookupError('PAM 会话不存在')
    if str(session.get('status') or '') not in terminal.OPEN_STATUSES:
        raise ValueError('会话已结束，无法进行文件传输')
    return session


def _connect(session):
    from ops.ssh_known_hosts import policy

    import paramiko

    context = terminal.load_session_context(session)
    if not context['ip'] or not context['username'] or not context['password']:
        raise ValueError('会话缺少可用的登录凭据')
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(policy())
    client.connect(
        hostname=context['ip'],
        port=int(context['port'] or 22),
        username=context['username'],
        password=context['password'],
        timeout=15,
        banner_timeout=20,
        auth_timeout=20,
        look_for_keys=False,
        allow_agent=False,
    )
    return client, client.open_sftp()


def _safe_remote_path(path):
    normalized = '/' + str(path or '/').replace('\\', '/').lstrip('/')
    remote = PurePosixPath(normalized)
    if '..' in remote.parts:
        raise ValueError('路径不允许包含上级目录')
    return str(remote)


def _mfa_ok(user, code):
    if not code:
        return False
    from netops.core import mfa as mfa_service

    mfa_service.verify(user, str(code).strip())
    return True


def _audit(*, session, actor_id, file_name, direction, content_hash, size_bytes, approved=False, mfa_verified=False):
    from netops.engine.services.pam_audit_service import record_file_transfer

    record = record_file_transfer(
        tenant_id=str(session.get('tenant_id') or terminal.DEFAULT_TENANT),
        session_id=str(session.get('id') or ''),
        actor_id=str(actor_id or ''),
        file_name=file_name,
        direction=direction,
        content_hash=content_hash,
        size_bytes=size_bytes,
        approved=approved,
        mfa_verified=mfa_verified,
    )
    try:
        from eventwall.services import record_event

        record_event(
            module='netops',
            category='netops',
            action=f'pam.transfer.{direction.lower()}',
            title=f'PAM 文件{direction == "DOWNLOAD" and "下载" or "上传"}：{record.get("file_name_safe")}',
            summary=(
                f'会话 {session.get("id")} {record.get("policy_decision")} '
                f'{record.get("size_bytes", 0)} 字节'
            ),
            severity='warning' if record.get('policy_decision') != 'ALLOW' else 'info',
            resource_module='netops',
            resource_type='netops_pam_session',
            resource_id=str(session.get('id') or ''),
            resource_name=str(session.get('target_hostname') or ''),
        )
    except Exception:  # noqa: BLE001 - 事件墙失败不影响审计表记录
        pass
    return record


def list_files(session_id, path='/'):
    session = _session(session_id)
    remote_path = _safe_remote_path(path)
    client, sftp = _connect(session)
    try:
        entries = []
        for attr in sftp.listdir_attr(remote_path)[:MAX_DIRECTORY_ENTRIES]:
            entries.append({
                'name': attr.filename,
                'path': str(PurePosixPath(remote_path) / attr.filename),
                'size': int(attr.st_size or 0),
                'mode': int(attr.st_mode or 0),
                'is_dir': bool(attr.st_mode and (attr.st_mode & 0o040000)),
                'modified_at': datetime.fromtimestamp(
                    int(attr.st_mtime or 0), tz=timezone.utc
                ).strftime('%Y-%m-%dT%H:%M:%S+00:00'),
            })
        entries.sort(key=lambda item: (not item['is_dir'], item['name'].lower()))
        return {'path': remote_path, 'items': entries, 'truncated': len(entries) >= MAX_DIRECTORY_ENTRIES}
    finally:
        sftp.close()
        client.close()


def download_file(session_id, path, *, actor_id, user, mfa_code=''):
    session = _session(session_id)
    remote_path = _safe_remote_path(path)
    name = PurePosixPath(remote_path).name
    mfa_verified = _mfa_ok(user, mfa_code)
    from netops.engine.services.pam_audit_service import evaluate_file_transfer_policy

    policy = evaluate_file_transfer_policy(
        file_name=name,
        direction='DOWNLOAD',
        approved=mfa_verified,
        mfa_verified=mfa_verified,
    )
    if policy['policy_decision'] != 'ALLOW':
        _audit(
            session=session, actor_id=actor_id, file_name=name, direction='DOWNLOAD',
            content_hash='', size_bytes=0, approved=mfa_verified, mfa_verified=mfa_verified,
        )
        raise PermissionError('敏感文件下载需要提供 MFA 动态码')
    client, sftp = _connect(session)
    try:
        attr = sftp.stat(remote_path)
        size = int(attr.st_size or 0)
        if size > MAX_DOWNLOAD_BYTES:
            raise ValueError(f'文件超过 {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB 下载上限')
        with sftp.open(remote_path, 'rb') as handle:
            content = handle.read(MAX_DOWNLOAD_BYTES + 1)
    finally:
        sftp.close()
        client.close()
    digest = hashlib.sha256(content).hexdigest()
    record = _audit(
        session=session, actor_id=actor_id, file_name=name, direction='DOWNLOAD',
        content_hash=digest, size_bytes=len(content),
        approved=mfa_verified, mfa_verified=mfa_verified,
    )
    return {'filename': name, 'content': content, 'audit': record}


def upload_file(session_id, path, filename, content, *, actor_id, user, mfa_code=''):
    session = _session(session_id)
    name = str(filename or '').replace('\\', '/').split('/')[-1].strip()
    if not name:
        raise ValueError('请选择要上传的文件')
    size = len(content or b'')
    if size == 0:
        raise ValueError('上传文件为空')
    if size > MAX_UPLOAD_BYTES:
        raise ValueError(f'文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB 上传上限')
    mfa_verified = _mfa_ok(user, mfa_code)
    from netops.engine.services.pam_audit_service import evaluate_file_transfer_policy

    policy = evaluate_file_transfer_policy(
        file_name=name,
        direction='UPLOAD',
        approved=mfa_verified,
        mfa_verified=mfa_verified,
    )
    digest = hashlib.sha256(content).hexdigest()
    if policy['policy_decision'] != 'ALLOW':
        _audit(
            session=session, actor_id=actor_id, file_name=name, direction='UPLOAD',
            content_hash=digest, size_bytes=size, approved=mfa_verified,
            mfa_verified=mfa_verified,
        )
        raise PermissionError('敏感文件上传需要提供 MFA 动态码')
    remote_dir = _safe_remote_path(path)
    remote_path = str(PurePosixPath(remote_dir) / name)
    client, sftp = _connect(session)
    try:
        import io

        sftp.putfo(io.BytesIO(content), remote_path)
    finally:
        sftp.close()
        client.close()
    record = _audit(
        session=session, actor_id=actor_id, file_name=name, direction='UPLOAD',
        content_hash=digest, size_bytes=size,
        approved=mfa_verified, mfa_verified=mfa_verified,
    )
    return {'filename': name, 'path': remote_path, 'size_bytes': size, 'audit': record}


def list_transfers(session_id, *, limit=100):
    session = services.get_session(session_id)
    if not session:
        raise LookupError('PAM 会话不存在')
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT id, direction, file_name_safe, content_hash, size_bytes, '
            'policy_decision, actor_id, created_at FROM pam_file_transfer_events '
            'WHERE session_id = ? ORDER BY created_at DESC LIMIT ?',
            (session_id, max(1, min(int(limit or 100), 300))),
        ).fetchall()
    return {'items': [dict(item) for item in rows], 'total': len(rows)}
