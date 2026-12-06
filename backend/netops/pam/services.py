"""Wave 7 PAM 会话审计与访问申请的服务封装。

首期只覆盖 ``pam_sessions`` / ``pam_command_events`` / ``pam_access_requests``
的查询与治理动作，不代理实时 SSH/Web 终端。会话由上游受控网关或后续
Channels 网关创建，这里负责审计、命令流水、强制关闭与访问审批。
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from netops.core.db import engine_connection

SESSION_STATUSES = ('connecting', 'active', 'closed', 'error')
ACCESS_LEVELS = ('normal', 'admin')
CONNECT_METHODS = ('web', 'local')
SESSION_COLUMNS = (
    'id', 'asset_id', 'device_id', 'requester_username', 'access_level',
    'session_kind', 'login_username', 'connect_method', 'remote_desktop_protocol',
    'target_ip', 'target_port', 'target_scheme', 'target_path', 'status',
    'connected_at', 'closed_at', 'close_reason', 'duration_seconds',
    'command_count', 'recording_status', 'storage_backend', 'object_size',
    'content_type', 'storage_status', 'risk_level', 'risk_summary',
    'target_hostname', 'archived', 'created_at', 'updated_at',
)
OPEN_STATUSES = ('active', 'connecting')
MAX_SESSION_ID = 128
MAX_COMMAND_EVENT_LIMIT = 500
COMMAND_EVENT_COLUMNS = (
    'id', 'command_index', 'command_safe', 'canonical_action',
    'vendor_platform', 'cli_mode', 'risk_level', 'risk_dimensions_json',
    'policy_decision', 'confirmation_required', 'accepted_state',
    'execution_status', 'started_at', 'finished_at', 'created_at',
)


def _int_value(value, default, *, minimum=1, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        return default
    result = max(minimum, result)
    if maximum is not None:
        result = min(result, maximum)
    return result


def _now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+00:00')


def _paged(payload, default_page=1, default_page_size=20):
    total = int(payload.get('total') or 0)
    page = int(payload.get('page') or default_page)
    page_size = int(payload.get('page_size') or default_page_size)
    return {
        **payload,
        'total': total,
        'page': page,
        'page_size': page_size,
        'total_pages': max(1, (total + max(page_size, 1) - 1) // max(page_size, 1)),
    }


def _risk_filter_sql(value):
    normalized = str(value or '').strip().lower()
    if not normalized:
        return None, []
    if normalized == 'risky':
        return (
            "LOWER(CAST(risk_level AS TEXT)) IN ('1', '2', 'medium', 'high', 'critical')",
            [],
        )
    if normalized == 'safe':
        return (
            "(risk_level IS NULL OR LOWER(CAST(risk_level AS TEXT)) IN ('', '0', 'low', 'safe'))",
            [],
        )
    raise ValueError('风险筛选无效')


def _status_filter_sql(value):
    normalized = str(value or '').strip().lower()
    if not normalized:
        return None, []
    if normalized == 'active':
        return "status IN ('active', 'connecting')", []
    if normalized == 'history':
        return "status NOT IN ('active', 'connecting')", []
    if normalized not in SESSION_STATUSES:
        raise ValueError('会话状态无效')
    return 'status = ?', [normalized]


def _session_rows(conn, where, params, page, page_size):
    columns = ', '.join(SESSION_COLUMNS)
    total = int(
        conn.execute(f'SELECT COUNT(*) FROM pam_sessions {where}', tuple(params)).fetchone()[0]
    )
    rows = conn.execute(
        f'SELECT {columns} FROM pam_sessions {where} '
        'ORDER BY created_at DESC LIMIT ? OFFSET ?',
        tuple([*params, page_size, max(0, page - 1) * page_size]),
    ).fetchall()
    items = [dict(row) for row in rows]
    asset_ids = sorted({item['asset_id'] for item in items if item.get('asset_id')})
    hostname_map = {}
    if asset_ids:
        placeholders = ', '.join('?' for _ in asset_ids)
        for row in conn.execute(
            f'SELECT id, hostname FROM physical_assets WHERE id IN ({placeholders})',
            tuple(asset_ids),
        ):
            hostname_map[str(row['id'])] = str(row['hostname'] or '')
    for item in items:
        item['asset_hostname'] = hostname_map.get(item.get('asset_id') or '') or item.get('target_hostname') or ''
        item['recording_available'] = bool(
            item.get('storage_status') == 'READY' or item.get('recording_status') in {'recording', 'completed'}
        )
        item.pop('target_path', None)
    return items, total


def list_sessions(*, page=1, page_size=20, status='', requester_username='', search='', access_level='', connect_method='', risk_level=''):
    clauses, params = [], []
    status_sql, status_params = _status_filter_sql(status)
    if status_sql:
        clauses.append(status_sql)
        params.extend(status_params)
    if requester_username:
        clauses.append('requester_username = ?')
        params.append(str(requester_username).strip())
    normalized_access = str(access_level or '').strip().lower()
    if normalized_access:
        if normalized_access not in ACCESS_LEVELS:
            raise ValueError('访问级别筛选无效')
        clauses.append('access_level = ?')
        params.append(normalized_access)
    normalized_method = str(connect_method or '').strip().lower()
    if normalized_method:
        if normalized_method not in CONNECT_METHODS:
            raise ValueError('接入方式筛选无效')
        clauses.append('connect_method = ?')
        params.append(normalized_method)
    risk_sql, risk_params = _risk_filter_sql(risk_level)
    if risk_sql:
        clauses.append(risk_sql)
        params.extend(risk_params)
    if search:
        pattern = f'%{str(search).strip()}%'
        clauses.append(
            '(target_hostname LIKE ? OR target_ip LIKE ? OR requester_username LIKE ? OR login_username LIKE ?)'
        )
        params.extend((pattern, pattern, pattern, pattern))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        items, total = _session_rows(
            conn, where, params,
            _int_value(page, 1, minimum=1),
            _int_value(page_size, 20, minimum=1, maximum=200),
        )
    return _paged({'items': items, 'total': total, 'page': page, 'page_size': page_size})


def get_session(session_id):
    with engine_connection() as conn:
        row = conn.execute(
            f'SELECT {", ".join(SESSION_COLUMNS)} FROM pam_sessions WHERE id = ?',
            (session_id,),
        ).fetchone()
        if not row:
            raise LookupError('PAM 会话不存在')
        session = dict(row)
        asset = None
        if session.get('asset_id'):
            asset_row = conn.execute(
                'SELECT id, hostname, asset_type, management_ip, business_ip, status '
                'FROM physical_assets WHERE id = ?',
                (session['asset_id'],),
            ).fetchone()
            if asset_row:
                asset = dict(asset_row)
        session['asset'] = asset
        session['asset_hostname'] = (asset or {}).get('hostname') or session.get('target_hostname') or ''
        session['recording_available'] = bool(
            session.get('storage_status') == 'READY'
            or session.get('recording_status') in {'recording', 'completed'}
        )
        session.pop('target_path', None)
        commands = conn.execute(
            'SELECT id, command_index, command_safe, canonical_action, risk_level, '
            'policy_decision, execution_status, started_at, finished_at, created_at '
            'FROM pam_command_events WHERE session_id = ? ORDER BY command_index ASC LIMIT 500',
            (session_id,),
        ).fetchall()
        session['commands'] = [dict(item) for item in commands]
        session['command_sample_truncated'] = len(commands) >= 500
    return session


def _numeric_risk(value):
    code = str(value or '').upper()
    if code in {'L3', 'L4', 'HIGH', 'CRITICAL'}:
        return 2
    if code in {'L2', 'MEDIUM'}:
        return 1
    return 0


def list_session_commands(session_id):
    with engine_connection() as conn:
        session = conn.execute(
            'SELECT id, created_at, risk_level, risk_summary, command_count '
            'FROM pam_sessions WHERE id = ?',
            (session_id,),
        ).fetchone()
        if not session:
            raise LookupError('PAM 会话不存在')
        rows = conn.execute(
            'SELECT id, command_index, command_safe, risk_level, policy_decision, '
            'execution_status, created_at '
            'FROM pam_command_events WHERE session_id = ? ORDER BY command_index ASC',
            (session_id,),
        ).fetchall()
        start = _parse_datetime(session['created_at'])
        commands = []
        for row in rows:
            text = str(row['command_safe'] or '').strip()
            if not text:
                continue
            event_time = _parse_datetime(row['created_at'])
            relative = 0.0
            if start and event_time:
                relative = max(0.0, (event_time - start).total_seconds())
            commands.append({
                'id': str(row['id'] or ''),
                'time': relative,
                'text': text,
                'risk_level': _numeric_risk(row['risk_level']),
                'policy_decision': str(row['policy_decision'] or '').upper(),
                'execution_status': str(row['execution_status'] or ''),
            })
        if len(commands) > int(session['command_count'] or 0):
            conn.execute(
                'UPDATE pam_sessions SET command_count = ?, updated_at = ? WHERE id = ?',
                (len(commands), _now_iso(), session_id),
            )
            conn.commit()
    return {
        'commands': commands,
        'risk_level': session['risk_level'],
        'risk_summary': session['risk_summary'],
    }


def _command_session_id(value):
    text = str(value or '').strip()
    if not text:
        raise ValueError('session_id 不能为空。')
    if len(text) > MAX_SESSION_ID:
        raise ValueError('session_id 不能超过 128 个字符。')
    return text


def _command_event_window(limit, offset):
    if isinstance(limit, bool) or isinstance(offset, bool):
        raise ValueError('limit 与 offset 必须是整数。')
    try:
        normalized_limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError('limit 必须是整数。') from exc
    if not 1 <= normalized_limit <= MAX_COMMAND_EVENT_LIMIT:
        raise ValueError('limit 必须在 1–500 之间。')
    try:
        normalized_offset = int(offset)
    except (TypeError, ValueError) as exc:
        raise ValueError('offset 必须是整数。') from exc
    if normalized_offset < 0:
        raise ValueError('offset 不能为负数。')
    return normalized_limit, normalized_offset


def _risk_dimensions(value):
    try:
        parsed = json.loads(value or '{}')
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def list_session_command_events(session_id, *, limit=100, offset=0):
    """结构化命令审计投影：只读白名单列，不返回原始击键。"""
    key = _command_session_id(session_id)
    normalized_limit, normalized_offset = _command_event_window(limit, offset)
    with engine_connection() as conn:
        session = conn.execute(
            'SELECT id FROM pam_sessions WHERE id = ?', (key,),
        ).fetchone()
        if not session:
            raise LookupError('PAM 会话不存在')
        rows = conn.execute(
            f"SELECT {', '.join(COMMAND_EVENT_COLUMNS)} "
            'FROM pam_command_events WHERE session_id = ? '
            'ORDER BY command_index ASC LIMIT ? OFFSET ?',
            (key, normalized_limit, normalized_offset),
        ).fetchall()
        total_row = conn.execute(
            'SELECT COUNT(*) AS total FROM pam_command_events WHERE session_id = ?',
            (key,),
        ).fetchone()
    total = 0
    if total_row:
        try:
            total = int(total_row['total'] or 0)
        except (KeyError, TypeError, IndexError):
            try:
                total = int(total_row[0] or 0)
            except (KeyError, TypeError, IndexError):
                total = 0
    items = []
    for row in rows:
        items.append({
            'id': str(row['id'] or ''),
            'command_index': int(row['command_index'] or 0),
            'command_safe': str(row['command_safe'] or '').strip(),
            'canonical_action': str(row['canonical_action'] or '').strip(),
            'vendor_platform': str(row['vendor_platform'] or '').strip(),
            'cli_mode': str(row['cli_mode'] or '').strip(),
            'risk_level': str(row['risk_level'] or '').strip().upper(),
            'risk_dimensions': _risk_dimensions(row['risk_dimensions_json']),
            'policy_decision': str(row['policy_decision'] or '').strip().upper(),
            'confirmation_required': bool(row['confirmation_required']),
            'accepted_state': str(row['accepted_state'] or '').strip(),
            'execution_status': str(row['execution_status'] or '').strip(),
            'started_at': row['started_at'] or None,
            'finished_at': row['finished_at'] or None,
            'created_at': row['created_at'] or None,
        })
    return {
        'items': items,
        'total': total,
        'limit': normalized_limit,
        'offset': normalized_offset,
    }


def _parse_datetime(value):
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def kill_session(session_id, *, actor_username=''):
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, status FROM pam_sessions WHERE id = ? FOR UPDATE', (session_id,)
        ).fetchone()
        if not row:
            raise LookupError('PAM 会话不存在')
        if str(row['status'] or '') not in OPEN_STATUSES:
            return {'ok': True, 'status': str(row['status'] or ''), 'closed': False}
        now = _now_iso()
        conn.execute(
            'UPDATE pam_sessions SET status = ?, closed_at = ?, close_reason = ?, updated_at = ? WHERE id = ?',
            ('closed', now, 'admin_kill', now, session_id),
        )
        conn.commit()
    return {'ok': True, 'status': 'closed', 'closed': True, 'closed_at': now}


def list_assets(*, search='', limit=50, offset=0):
    clauses, params = [], []
    if search:
        pattern = f'%{str(search).strip()}%'
        clauses.append(
            '(hostname LIKE ? OR management_ip LIKE ? OR business_ip LIKE ? OR asset_tag LIKE ?)'
        )
        params.extend((pattern, pattern, pattern, pattern))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT id, hostname, asset_type, management_ip, business_ip, status '
            f'FROM physical_assets {where} ORDER BY hostname, id LIMIT ? OFFSET ?',
            tuple([*params, _int_value(limit, 50, minimum=1, maximum=200),
                   _int_value(offset, 0, minimum=0, maximum=1000000)]),
        ).fetchall()
    return {'items': [dict(row) for row in rows]}


def list_access_requests(*, status='', requester_username='', limit=50, requester_scope=''):
    clauses, params = [], []
    if status:
        normalized = str(status).strip().lower()
        if normalized not in {'pending', 'approved', 'rejected', 'expired'}:
            raise ValueError('访问申请状态无效')
        clauses.append('status = ?')
        params.append(normalized)
    if requester_username:
        clauses.append('requester_username = ?')
        params.append(str(requester_username).strip())
    if requester_scope:
        clauses.append('requester_username = ?')
        params.append(str(requester_scope).strip())
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    with engine_connection() as conn:
        rows = conn.execute(
            f'SELECT * FROM pam_access_requests {where} '
            'ORDER BY created_at DESC LIMIT ?',
            tuple([*params, _int_value(limit, 50, minimum=1, maximum=200)]),
        ).fetchall()
    return {'items': [dict(row) for row in rows], 'total': len(rows)}


def create_access_request(*, asset_id, access_level, reason, requester_user_id, requester_username):
    asset_id = str(asset_id or '').strip()
    level = str(access_level or 'normal').strip().lower()
    if not asset_id:
        raise ValueError('请选择资产')
    if level not in ACCESS_LEVELS:
        raise ValueError('访问级别无效')
    with engine_connection() as conn:
        asset = conn.execute(
            'SELECT id, hostname, management_ip FROM physical_assets WHERE id = ?',
            (asset_id,),
        ).fetchone()
        if not asset:
            raise LookupError('资产不存在')
        request_id = f'pam-req-{uuid4().hex[:12]}'
        now = _now_iso()
        expires_at = (
            datetime.now(timezone.utc) + timedelta(minutes=5)
        ).strftime('%Y-%m-%dT%H:%M:%S+00:00')
        status = 'approved' if level == 'normal' else 'pending'
        try:
            conn.execute(
                'INSERT INTO pam_access_requests '
                '(id, asset_id, requester_user_id, requester_username, access_level, reason, '
                ' status, expires_at, created_at, updated_at) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (
                    request_id, asset_id, str(requester_user_id or ''),
                    str(requester_username or ''), level, str(reason or '').strip(),
                    status, expires_at, now, now,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {
        'request_id': request_id,
        'asset': {
            'id': str(asset['id']),
            'hostname': str(asset['hostname'] or ''),
            'management_ip': str(asset['management_ip'] or ''),
        },
        'access_level': level,
        'status': status,
        'expires_at': expires_at,
    }


def _load_pending_request(conn, request_id, *, lock=True):
    suffix = ' FOR UPDATE' if lock else ''
    row = conn.execute(
        f'SELECT * FROM pam_access_requests WHERE id = ?{suffix}', (request_id,)
    ).fetchone()
    if not row:
        raise LookupError('访问申请不存在')
    return dict(row)


def approve_access_request(request_id, *, reviewer_username='', reviewer_user_id='', comment='', ttl_minutes=5):
    ttl = _int_value(ttl_minutes, 5, minimum=1, maximum=30)
    with engine_connection() as conn:
        row = _load_pending_request(conn, request_id)
        if str(row.get('requester_user_id') or '') == str(reviewer_user_id or '') and reviewer_user_id:
            raise PermissionError('不能审批自己的访问申请')
        if str(row.get('requester_username') or '') == str(reviewer_username or '') and reviewer_username:
            raise PermissionError('不能审批自己的访问申请')
        if row['status'] != 'pending':
            return {'ok': True, 'status': row['status'], 'message': '申请已结束'}
        now = _now_iso()
        expires_at = (
            datetime.now(timezone.utc) + timedelta(minutes=ttl)
        ).strftime('%Y-%m-%dT%H:%M:%S+00:00')
        try:
            conn.execute(
                "UPDATE pam_access_requests SET status = 'approved', reviewer_username = ?, "
                'review_comment = ?, expires_at = ?, updated_at = ? WHERE id = ?',
                (str(reviewer_username or ''), str(comment or ''), expires_at, now, request_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {'ok': True, 'status': 'approved', 'request_id': request_id, 'expires_at': expires_at}


def reject_access_request(request_id, *, reviewer_username='', comment=''):
    with engine_connection() as conn:
        row = _load_pending_request(conn, request_id)
        if row['status'] != 'pending':
            return {'ok': True, 'status': row['status'], 'message': '申请已结束'}
        now = _now_iso()
        try:
            conn.execute(
                "UPDATE pam_access_requests SET status = 'rejected', reviewer_username = ?, "
                'review_comment = ?, updated_at = ? WHERE id = ?',
                (str(reviewer_username or ''), str(comment or ''), now, request_id),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return {'ok': True, 'status': 'rejected', 'request_id': request_id}

RECORDING_MEDIA_TYPES = {
    '.cast': 'application/octet-stream',
    '.gif': 'image/gif',
    '.apng': 'image/apng',
    '.mp4': 'video/mp4',
    '.zip': 'application/zip',
    '.guac': 'application/octet-stream',
}


def recording_filename(session_id, suffix):
    safe_id = ''.join(
        char for char in str(session_id or '') if char.isalnum() or char in {'-', '_'}
    )[:100] or 'session'
    extension = suffix if suffix in RECORDING_MEDIA_TYPES else '.bin'
    return f'recording_{safe_id}{extension}'


def read_recording(session_id):
    """读取会话录像；返回本地路径或对象存储流。

    S3 流由视图负责迭代并在结束时关闭；本地文件由视图用 FileResponse 发送。
    """
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT * FROM pam_sessions WHERE id = ?', (session_id,)
        ).fetchone()
    if not row:
        raise LookupError('PAM 会话不存在')
    data = dict(row)
    if (
        str(data.get('session_kind') or '') == 'remote_desktop'
        and not bool(data.get('remote_desktop_recording_closed'))
    ):
        raise ValueError('远程桌面录像尚未完成')
    object_key = str(data.get('object_key') or '').strip()
    storage_status = str(data.get('storage_status') or 'LEGACY').upper()
    spool_path = str(data.get('recording_spool_path') or '').strip()
    legacy_path = str(data.get('recording_path') or '').strip()
    suffix = Path(object_key or spool_path or legacy_path).suffix.lower()
    filename = recording_filename(session_id, suffix)
    content_type = RECORDING_MEDIA_TYPES.get(
        suffix, str(data.get('content_type') or '').strip() or 'application/octet-stream'
    )
    if object_key and storage_status == 'READY':
        from netops.engine.services.storage_service import (
            StorageError,
            StorageNotFound,
            build_storage_service,
        )

        provider_id = str(data.get('storage_config_id') or '').strip()
        try:
            service = build_storage_service(
                storage_config_id=provider_id or None,
                backend_name=(
                    str(data.get('storage_backend') or '').strip().lower() or None
                ) if not provider_id else None,
                bucket=str(data.get('storage_bucket') or '').strip() or None,
            )
            stream = service.get_stream(object_key)
        except StorageNotFound as exc:
            raise LookupError('录像对象不存在') from exc
        except StorageError as exc:
            raise RuntimeError('录像存储不可用') from exc
        return {
            'stream': stream,
            'filename': filename,
            'content_type': content_type,
        }
    path = spool_path or legacy_path
    if not path or not os.path.exists(path):
        raise LookupError('录像文件不存在')
    return {
        'path': path,
        'filename': filename,
        'content_type': content_type,
    }
