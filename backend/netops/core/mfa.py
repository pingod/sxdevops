"""基于 TOTP 的多因素认证（MFA）。

Django 是账号源，TOTP 密钥保存在 ``nexora.users.mfa_secret``，因为引擎的
审批校验（``config_approval_service``）直接读取这一列。本模块负责当前登录
用户自己的绑定、验证与关闭，并把「最近一次验证」写入
``netops_mfa_verifications``，供 break-glass 等高风险动作做短时二次确认。

安全约定：

- 绑定阶段先落 **待启用** 密钥（``mfa_enabled = 0``），用户提交一次动态码
  后才置为启用，避免只拿到密钥就视为完成绑定。
- 每个时间步只能使用一次，复用引擎的 ``config_approval_mfa_steps`` 表，
  跨进程、跨入口共享防重放状态。
- 客户端永远不能自报「已验证」；调用方必须通过本模块服务端校验。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import re
import secrets
import struct
from datetime import datetime, timedelta, timezone

from .db import engine_connection
from .users import sync_netops_user

STEP_SECONDS = 30
WINDOW_STEPS = 1
CODE_PATTERN = re.compile(r'^\d{6}$')
RECENT_VERIFICATION_SECONDS = 600
ISSUER = 'sxdevops'
MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 300
LOCK_SECONDS = 900


def _moment(value=None):
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def generate_secret():
    """生成 160 位 base32 密钥（无填充，兼容常见身份验证器）。"""
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')


def _secret_key(secret):
    normalized = str(secret or '').strip().replace(' ', '').upper()
    if not normalized:
        raise ValueError('MFA 密钥为空')
    normalized += '=' * ((8 - len(normalized) % 8) % 8)
    return base64.b32decode(normalized, casefold=True)


def _code_for_step(key, step):
    digest = hmac.new(key, struct.pack('>Q', int(step)), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    truncated = struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f'{truncated % 1_000_000:06d}'


def totp(secret, *, at=None):
    """按 RFC 6238 计算当前动态码，供测试与绑定预览使用。"""
    step = int(_moment(at).timestamp() // STEP_SECONDS)
    return _code_for_step(_secret_key(secret), step)


def matching_step(secret, code, *, at=None, window=WINDOW_STEPS):
    """返回与动态码匹配的时间步；不匹配或格式非法时返回 ``None``。"""
    submitted = str(code or '').strip()
    if not CODE_PATTERN.match(submitted):
        return None
    try:
        key = _secret_key(secret)
    except (ValueError, TypeError):
        return None
    current = int(_moment(at).timestamp() // STEP_SECONDS)
    for step in range(current - window, current + window + 1):
        if secrets.compare_digest(_code_for_step(key, step), submitted):
            return step
    return None


def verify_code(secret, code, *, at=None, window=WINDOW_STEPS):
    return matching_step(secret, code, at=at, window=window) is not None


def otpauth_uri(username, secret, *, issuer=ISSUER):
    label = f'{issuer}:{username}'
    from urllib.parse import quote

    return (
        f'otpauth://totp/{quote(label, safe="")}'
        f'?secret={secret}&issuer={quote(str(issuer), safe="")}'
        f'&algorithm=SHA1&digits=6&period={STEP_SECONDS}'
    )


def _user_row(user):
    if not getattr(user, 'is_authenticated', False):
        raise PermissionError('未登录用户不能管理 MFA')
    user_id = sync_netops_user(user)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, username, mfa_enabled, mfa_secret FROM users WHERE id = ?',
            (user_id,),
        ).fetchone()
    if not row:
        raise LookupError('网络运维账号不存在')
    return dict(row)


def _user_id(user):
    return str(sync_netops_user(user))


def _now_iso(moment=None):
    return _moment(moment).replace(microsecond=0).isoformat()


# ── 防重放与失败锁定 ────────────────────────────────────────────────


def _consume_step(user_id, step, *, at=None):
    """原子占用一个 TOTP 时间步；已被占用（含审批入口）时返回 False。"""
    stamp = _now_iso(at)
    with engine_connection() as conn:
        cursor = conn.execute(
            """INSERT INTO config_approval_mfa_steps (approver_id, time_step, used_at)
               VALUES (?, ?, ?) ON CONFLICT (approver_id, time_step) DO NOTHING""",
            (user_id, int(step), stamp),
        )
        conn.execute(
            'DELETE FROM config_approval_mfa_steps WHERE time_step < ?',
            (int(step) - 5,),
        )
        conn.commit()
        return getattr(cursor, 'rowcount', 1) != 0


def _failure_state(conn, user_id, now):
    now_iso = _now_iso(now)
    conn.execute(
        """INSERT INTO config_approval_mfa_limits
               (approver_id, window_started_at, attempts, locked_until, updated_at)
           VALUES (?, ?, 0, '', ?) ON CONFLICT (approver_id) DO NOTHING""",
        (user_id, now_iso, now_iso),
    )
    row = conn.execute(
        'SELECT window_started_at, attempts, locked_until FROM config_approval_mfa_limits '
        'WHERE approver_id = ? FOR UPDATE',
        (user_id,),
    ).fetchone()
    if not row:
        raise RuntimeError('MFA 失败计数行无法锁定')
    locked_until = _parse_timestamp(row['locked_until'])
    if locked_until and now < locked_until:
        return None
    window_started = _parse_timestamp(row['window_started_at'])
    if not window_started or (now - window_started).total_seconds() >= FAILURE_WINDOW_SECONDS:
        conn.execute(
            """UPDATE config_approval_mfa_limits
                  SET window_started_at = ?, attempts = 0, locked_until = '', updated_at = ?
                WHERE approver_id = ?""",
            (now_iso, now_iso, user_id),
        )
        return 0
    return max(0, int(row['attempts'] or 0))


def _parse_timestamp(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    return _moment(parsed)


def _ensure_not_locked(user_id):
    now = _moment()
    with engine_connection() as conn:
        attempts = _failure_state(conn, user_id, now)
        conn.commit()
    if attempts is None:
        raise PermissionError('MFA 验证尝试过多，请 15 分钟后再试')


def _record_failure(user_id):
    now = _moment()
    now_iso = _now_iso(now)
    with engine_connection() as conn:
        attempts = _failure_state(conn, user_id, now)
        if attempts is not None:
            attempts += 1
            locked_until = ''
            if attempts >= MAX_FAILURES:
                locked_until = _now_iso(now + timedelta(seconds=LOCK_SECONDS))
            conn.execute(
                """UPDATE config_approval_mfa_limits
                      SET attempts = ?, locked_until = ?, updated_at = ?
                    WHERE approver_id = ?""",
                (attempts, locked_until, now_iso, user_id),
            )
        conn.commit()


def _reset_limits(user_id):
    with engine_connection() as conn:
        conn.execute(
            "DELETE FROM config_approval_mfa_limits WHERE approver_id = ?",
            (user_id,),
        )
        conn.commit()


# ── 最近验证记录 ────────────────────────────────────────────────────


def mark_recent_verification(user, *, seconds=RECENT_VERIFICATION_SECONDS):
    user_id = _user_id(user)
    now = _moment()
    expires = now + timedelta(seconds=max(60, int(seconds)))
    with engine_connection() as conn:
        conn.execute(
            """INSERT INTO netops_mfa_verifications
                   (user_id, username, verified_at, expires_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (user_id) DO UPDATE SET
                   username = EXCLUDED.username,
                   verified_at = EXCLUDED.verified_at,
                   expires_at = EXCLUDED.expires_at""",
            (
                user_id,
                user.get_username(),
                _now_iso(now),
                _now_iso(expires),
            ),
        )
        conn.commit()
    return expires


def recent_verification(user):
    """返回最近一次验证的到期时间；没有有效记录时返回 ``None``。"""
    user_id = _user_id(user)
    with engine_connection() as conn:
        row = conn.execute(
            'SELECT expires_at FROM netops_mfa_verifications WHERE user_id = ?',
            (user_id,),
        ).fetchone()
    if not row:
        return None
    expires = _parse_timestamp(row['expires_at'])
    if not expires or expires <= _moment():
        return None
    return expires


def require_recent_verification(user):
    expires = recent_verification(user)
    if expires is None:
        raise PermissionError('该操作需要先完成 MFA 动态码验证')
    return expires


def clear_recent_verification(user):
    user_id = _user_id(user)
    with engine_connection() as conn:
        conn.execute(
            'DELETE FROM netops_mfa_verifications WHERE user_id = ?',
            (user_id,),
        )
        conn.commit()


# ── 用户自助接口 ────────────────────────────────────────────────────


def login_required(user):
    """登录二次验证：账号已启用 MFA 时返回 True。

    登录路径只读查询，不在这里创建 nexora 用户行；网络运维库不可用时放行
    登录（记录告警），避免数据库故障导致全站无法登录。
    """
    if not getattr(user, 'is_authenticated', False):
        return False
    username = user.get_username()
    if not username:
        return False
    from .users import netops_user_id

    try:
        with engine_connection() as conn:
            row = conn.execute(
                'SELECT mfa_enabled, mfa_secret FROM users '
                'WHERE id = ? OR username = ? '
                'ORDER BY (id = ?) DESC LIMIT 1',
                (netops_user_id(username), username, netops_user_id(username)),
            ).fetchone()
    except Exception:  # noqa: BLE001 - 库不可用不阻断平台登录
        logging.getLogger(__name__).warning(
            'netops MFA login check unavailable', exc_info=True
        )
        return False
    if not row:
        return False
    data = dict(row)
    return bool(
        int(data.get('mfa_enabled') or 0) == 1
        and str(data.get('mfa_secret') or '').strip()
    )


def status(user):
    row = _user_row(user)
    enabled = int(row.get('mfa_enabled') or 0) == 1
    expires = recent_verification(user)
    return {
        'username': row.get('username') or '',
        'enabled': enabled,
        'pending_enrollment': bool(row.get('mfa_secret')) and not enabled,
        'recent_verified_until': _now_iso(expires) if expires else '',
        'recent_verification_seconds': RECENT_VERIFICATION_SECONDS,
    }


def start_enrollment(user):
    row = _user_row(user)
    if int(row.get('mfa_enabled') or 0) == 1:
        raise FileExistsError('MFA 已启用，如需重新绑定请先关闭')
    secret = str(row.get('mfa_secret') or '').strip() or generate_secret()
    with engine_connection() as conn:
        conn.execute(
            'UPDATE users SET mfa_secret = ? WHERE id = ? AND COALESCE(mfa_enabled, 0) = 0',
            (secret, row['id']),
        )
        conn.commit()
    return {
        'secret': secret,
        'otpauth_uri': otpauth_uri(row.get('username') or '', secret),
        'issuer': ISSUER,
        'period_seconds': STEP_SECONDS,
    }


def enable(user, code):
    row = _user_row(user)
    user_id = str(row['id'])
    if int(row.get('mfa_enabled') or 0) == 1:
        raise FileExistsError('MFA 已启用')
    secret = str(row.get('mfa_secret') or '').strip()
    if not secret:
        raise ValueError('请先发起 MFA 绑定')
    _ensure_not_locked(user_id)
    step = matching_step(secret, code)
    if step is None:
        _record_failure(user_id)
        raise ValueError('验证码错误，请重新输入')
    if not _consume_step(user_id, step):
        raise ValueError('该验证码已使用，请等待下一个验证码')
    with engine_connection() as conn:
        cursor = conn.execute(
            'UPDATE users SET mfa_enabled = 1 WHERE id = ? AND COALESCE(mfa_enabled, 0) = 0',
            (user_id,),
        )
        conn.commit()
        if cursor.rowcount != 1:
            raise FileExistsError('MFA 已启用')
    _reset_limits(user_id)
    return status(user)


def disable(user, code):
    row = _user_row(user)
    user_id = str(row['id'])
    if int(row.get('mfa_enabled') or 0) != 1 or not row.get('mfa_secret'):
        raise ValueError('MFA 未启用')
    _ensure_not_locked(user_id)
    step = matching_step(str(row['mfa_secret']), code)
    if step is None:
        _record_failure(user_id)
        raise ValueError('验证码错误，请重新输入')
    if not _consume_step(user_id, step):
        raise ValueError('该验证码已使用，请等待下一个验证码')
    with engine_connection() as conn:
        conn.execute(
            "UPDATE users SET mfa_secret = '', mfa_enabled = 0 WHERE id = ?",
            (user_id,),
        )
        conn.execute(
            'DELETE FROM netops_mfa_verifications WHERE user_id = ?',
            (user_id,),
        )
        conn.commit()
    _reset_limits(user_id)
    return status(user)


def verify(user, code):
    """校验动态码并登记 10 分钟最近验证窗口。"""
    row = _user_row(user)
    user_id = str(row['id'])
    if int(row.get('mfa_enabled') or 0) != 1 or not row.get('mfa_secret'):
        raise ValueError('MFA 未启用，请先完成绑定')
    _ensure_not_locked(user_id)
    step = matching_step(str(row['mfa_secret']), code)
    if step is None:
        _record_failure(user_id)
        raise ValueError('验证码错误，请重新输入')
    if not _consume_step(user_id, step):
        raise ValueError('该验证码已使用，请等待下一个验证码')
    _reset_limits(user_id)
    expires = mark_recent_verification(user)
    return {
        'verified': True,
        'verified_until': _now_iso(expires),
        'valid_for_seconds': RECENT_VERIFICATION_SECONDS,
    }