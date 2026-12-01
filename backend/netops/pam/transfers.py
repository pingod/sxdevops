"""PAM 会话文件传输：SFTP 浏览、下载与上传，并写入引擎传输审计。

- 单次下载不超过 20 MB，上传不超过 10 MB，目录一次最多 500 项。
- 传输元数据（文件名、方向、SHA-256、大小）写入 ``pam_file_transfer_events``；
  命中敏感文件策略（配置/固件）时必须提供 MFA 动态码，否则拒绝并记录 BLOCK。
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from pathlib import PurePosixPath

from netops.core.db import engine_connection

from . import services, terminal

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_CHUNK_BYTES = 5 * 1024 * 1024
MAX_DIRECTORY_ENTRIES = 500
MAX_DIRECTORY_UPLOAD_FILES = 200
UPLOAD_STATE_ACTIVE = 'active'
UPLOAD_STATE_COMPLETED = 'completed'
UPLOAD_STATE_SUPERSEDED = 'superseded'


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


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _token_hash(token):
    return hashlib.sha256(str(token or '').encode('utf-8')).hexdigest()


def _validate_upload(file_name, total_size):
    name = str(file_name or '').replace('\\', '/').split('/')[-1].strip()
    if not name:
        raise ValueError('请选择要上传的文件')
    try:
        size = int(total_size)
    except (TypeError, ValueError) as exc:
        raise ValueError('文件大小必须是整数') from exc
    if size <= 0:
        raise ValueError('上传文件为空')
    if size > MAX_UPLOAD_BYTES:
        raise ValueError(f'文件超过 {MAX_UPLOAD_BYTES // (1024 * 1024)} MB 上传上限')
    return name, size


def _ensure_remote_dir(sftp, path):
    """递归创建远端目录；已存在则跳过，非目录同名项直接报错。"""
    current = ''
    for part in PurePosixPath(str(path or '/')).parts:
        if part == '/':
            continue
        current = f'{current}/{part}'
        try:
            attr = sftp.stat(current)
        except IOError:
            sftp.mkdir(current)
            continue
        if attr.st_mode and not (attr.st_mode & 0o040000):
            raise ValueError(f'远端路径不是目录：{current}')
    return current or '/'


def _open_remote_for_append(sftp, remote_path, offset):
    if offset == 0:
        return sftp.open(remote_path, 'wb')
    try:
        attr = sftp.stat(remote_path)
    except IOError as exc:
        raise ValueError('远端文件不存在，无法续传') from exc
    if int(attr.st_size or 0) != offset:
        raise ValueError('远端文件大小与续传偏移不一致，请重新开始上传')
    handle = sftp.open(remote_path, 'r+b')
    handle.seek(offset)
    return handle


def _upload_snapshot(row):
    return {
        'upload_id': row['id'],
        'remote_path': row['remote_path'],
        'file_name': row['file_name'],
        'total_size': int(row['total_size'] or 0),
        'received_bytes': int(row['received_bytes'] or 0),
        'offset': int(row['received_bytes'] or 0),
        'state': row['state'],
        'completed': row['state'] == UPLOAD_STATE_COMPLETED,
        'chunk_size': MAX_CHUNK_BYTES,
    }


def _upload_row(conn, upload_id):
    row = conn.execute(
        'SELECT id, token_hash, session_id, actor_id, file_name, remote_path, total_size, '
        'received_bytes, mfa_verified, state, created_at FROM pam_upload_sessions '
        'WHERE id = ?',
        (str(upload_id),),
    ).fetchone()
    return dict(row) if row else None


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

        _ensure_remote_dir(sftp, remote_dir)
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


def init_upload(session_id, path, filename, total_size, *, actor_id, user, mfa_code=''):
    """创建或复用分片上传会话；敏感文件在创建时完成 MFA 校验。"""
    session = _session(session_id)
    name, size = _validate_upload(filename, total_size)
    remote_dir = _safe_remote_path(path)
    remote_path = str(PurePosixPath(remote_dir) / name)
    mfa_verified = _mfa_ok(user, mfa_code)
    from netops.engine.services.pam_audit_service import evaluate_file_transfer_policy

    policy = evaluate_file_transfer_policy(
        file_name=name,
        direction='UPLOAD',
        approved=mfa_verified,
        mfa_verified=mfa_verified,
    )
    if policy['policy_decision'] != 'ALLOW':
        _audit(
            session=session, actor_id=actor_id, file_name=name, direction='UPLOAD',
            content_hash='', size_bytes=0, approved=mfa_verified, mfa_verified=mfa_verified,
        )
        raise PermissionError('敏感文件上传需要提供 MFA 动态码')

    now = _now_iso()
    token = secrets.token_hex(32)
    with engine_connection() as conn:
        existing = conn.execute(
            'SELECT id, session_id, actor_id, file_name, remote_path, total_size, '
            'received_bytes, mfa_verified, state, created_at FROM pam_upload_sessions '
            "WHERE session_id = ? AND actor_id = ? AND remote_path = ? AND state = ? "
            'ORDER BY created_at DESC, id DESC LIMIT 1',
            (str(session_id), str(actor_id), remote_path, UPLOAD_STATE_ACTIVE),
        ).fetchone()
        if existing:
            row = dict(existing)
            if int(row['total_size'] or 0) == size:
                conn.execute(
                    'UPDATE pam_upload_sessions SET token_hash = ?, mfa_verified = ?, '
                    'updated_at = ? WHERE id = ?',
                    (_token_hash(token), int(bool(mfa_verified)), now, row['id']),
                )
                conn.commit()
                row['mfa_verified'] = int(bool(mfa_verified))
                payload = _upload_snapshot(row)
                payload['token'] = token
                return payload
            conn.execute(
                'UPDATE pam_upload_sessions SET state = ?, updated_at = ? WHERE id = ?',
                (UPLOAD_STATE_SUPERSEDED, now, row['id']),
            )
        upload_id = f'up_{secrets.token_hex(8)}'
        conn.execute(
            'INSERT INTO pam_upload_sessions '
            '(id, token_hash, session_id, actor_id, file_name, remote_path, total_size, '
            'received_bytes, mfa_verified, state, created_at, updated_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)',
            (
                upload_id, _token_hash(token), str(session_id), str(actor_id), name,
                remote_path, size, int(bool(mfa_verified)), UPLOAD_STATE_ACTIVE, now, now,
            ),
        )
        conn.commit()
    return {
        'upload_id': upload_id,
        'token': token,
        'remote_path': remote_path,
        'file_name': name,
        'total_size': size,
        'received_bytes': 0,
        'offset': 0,
        'state': UPLOAD_STATE_ACTIVE,
        'completed': False,
        'chunk_size': MAX_CHUNK_BYTES,
    }


def _authorized_upload(session_id, upload_id, token, actor_id):
    row = None
    with engine_connection() as conn:
        row = _upload_row(conn, upload_id)
    if not row or row['session_id'] != str(session_id) or row['actor_id'] != str(actor_id):
        raise LookupError('上传会话不存在')
    if not hmac.compare_digest(row['token_hash'], _token_hash(token)):
        raise PermissionError('上传令牌无效')
    return row


def upload_status(session_id, upload_id, token, *, actor_id):
    row = _authorized_upload(session_id, upload_id, token, actor_id)
    return _upload_snapshot(row)


def upload_chunk(session_id, upload_id, token, offset, chunk, *, actor_id, user, sha256=''):
    """追加一个分片；完成后写入传输审计并做整文件校验。"""
    session = _session(session_id)
    content = bytes(chunk or b'')
    if not content:
        raise ValueError('分片为空')
    if len(content) > MAX_CHUNK_BYTES:
        raise ValueError(f'分片超过 {MAX_CHUNK_BYTES // (1024 * 1024)} MB 上限')
    try:
        offset = int(offset)
    except (TypeError, ValueError) as exc:
        raise ValueError('offset 必须是整数') from exc
    row = _authorized_upload(session_id, upload_id, token, actor_id)
    if row['state'] != UPLOAD_STATE_ACTIVE:
        raise ValueError('上传会话已结束')
    received = int(row['received_bytes'] or 0)
    total = int(row['total_size'] or 0)
    if offset != received:
        raise ValueError(f'续传偏移不一致：远端已接收 {received} 字节')
    if received + len(content) > total:
        raise ValueError('分片超过声明的文件大小')

    client, sftp = _connect(session)
    digest = ''
    try:
        _ensure_remote_dir(sftp, str(PurePosixPath(row['remote_path']).parent))
        handle = _open_remote_for_append(sftp, row['remote_path'], offset)
        try:
            handle.write(content)
        finally:
            handle.close()
        completed = offset + len(content) == total
        if completed:
            with sftp.open(row['remote_path'], 'rb') as reader:
                digest = hashlib.sha256(reader.read(MAX_UPLOAD_BYTES + 1)).hexdigest()
            expected = str(sha256 or '').strip().lower()
            if expected and not hmac.compare_digest(digest, expected):
                try:
                    sftp.remove(row['remote_path'])
                except IOError:
                    pass
                raise ValueError('文件 SHA-256 校验失败，已删除远端文件')
    finally:
        sftp.close()
        client.close()

    completed = offset + len(content) == total
    now = _now_iso()
    with engine_connection() as conn:
        conn.execute(
            'UPDATE pam_upload_sessions SET received_bytes = ?, state = ?, updated_at = ? '
            'WHERE id = ?',
            (
                offset + len(content),
                UPLOAD_STATE_COMPLETED if completed else UPLOAD_STATE_ACTIVE,
                now, row['id'],
            ),
        )
        conn.commit()

    record = None
    if completed:
        record = _audit(
            session=session, actor_id=actor_id, file_name=row['file_name'],
            direction='UPLOAD', content_hash=digest or str(sha256 or ''),
            size_bytes=total, approved=bool(row['mfa_verified']),
            mfa_verified=bool(row['mfa_verified']),
        )
    return {
        'upload_id': row['id'],
        'remote_path': row['remote_path'],
        'file_name': row['file_name'],
        'total_size': total,
        'received_bytes': offset + len(content),
        'offset': offset + len(content),
        'state': UPLOAD_STATE_COMPLETED if completed else UPLOAD_STATE_ACTIVE,
        'completed': completed,
        'audit': record,
    }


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
