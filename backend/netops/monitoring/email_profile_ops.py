"""告警邮件通道（SMTP）配置档案。

对齐上游 ``backend/api/alerts.py`` 的 ``/alerts/notification-channels/email/profiles``
与 ``/alerts/notification-channels/email/recipients``：

- 本仓库单租户部署，档案固定写在 ``tenant-default``，不做跨租户继承；
- 密码通过引擎 ``encrypt_credential`` 加密后写 ``password_ciphertext``，
  接口只返回 ``has_password``，不返回明文或密文；
- 收件对象只允许平台账号表里的活跃用户与用户组；
- 读写都只操作 ``notification_smtp_configs``，不触发任何真实发信。
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

TENANT_ID = 'tenant-default'
EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
NAME_RE = re.compile(r'^[A-Za-z0-9_.-]{1,80}$')
SECURITY_MODES = {'ssl', 'starttls', 'none'}
MAX_TARGETS = 200


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat()
    return str(value)


def _int(value, default, label):
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{label} 必须是整数。') from exc
    return number


def _encrypt_password(value):
    try:
        from netops.engine.core.crypto import encrypt_credential
    except Exception as exc:  # noqa: BLE001 - 引擎导入失败按配置错误处理
        raise ValueError('网络凭据加密组件不可用，无法保存邮箱密码。') from exc
    try:
        encrypted = encrypt_credential(value)
    except RuntimeError as exc:
        raise ValueError('未配置网络凭据加密密钥，无法保存邮箱密码。') from exc
    if not encrypted:
        raise ValueError('邮箱密码加密失败。')
    return encrypted


def _targets(row):
    raw = row.get('recipient_targets_json') if row else []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or '[]')
        except (TypeError, ValueError):
            raw = []
    if not isinstance(raw, list):
        return []
    result = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        kind = str(item.get('kind') or '').strip().lower()
        key = 'group_name' if kind == 'group' else 'user_id' if kind == 'user' else ''
        value = str(item.get(key) or '').strip() if key else ''
        if value and (kind, value) not in seen:
            result.append({'kind': kind, key: value})
            seen.add((kind, value))
    return result


def _validated_targets(conn, value):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError('recipient_targets 必须是数组。')
    if len(value) > MAX_TARGETS:
        raise ValueError(f'recipient_targets 最多 {MAX_TARGETS} 项。')
    result = []
    seen = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError('recipient_targets 的每一项必须是对象。')
        kind = str(item.get('kind') or '').strip().lower()
        if kind == 'group':
            group_name = str(item.get('group_name') or '').strip()
            if not group_name:
                raise ValueError('用户组收件对象必须填写 group_name。')
            exists = conn.execute(
                "SELECT 1 FROM users WHERE status = 'active' AND group_name = ? LIMIT 1",
                (group_name,),
            ).fetchone()
            if not exists:
                raise ValueError(f'用户组不存在或没有活跃成员：{group_name}')
            key = ('group', group_name)
            target = {'kind': 'group', 'group_name': group_name}
        elif kind == 'user':
            user_id = str(item.get('user_id') or '').strip()
            if not user_id:
                raise ValueError('用户收件对象必须填写 user_id。')
            exists = conn.execute(
                "SELECT 1 FROM users WHERE status = 'active' AND id = ? LIMIT 1",
                (user_id,),
            ).fetchone()
            if not exists:
                raise ValueError(f'账号不存在或已停用：{user_id}')
            key = ('user', user_id)
            target = {'kind': 'user', 'user_id': user_id}
        else:
            raise ValueError('recipient_targets 的 kind 只能是 group 或 user。')
        if key not in seen:
            result.append(target)
            seen.add(key)
    return result


def _safe(row, inherited=False):
    item = dict(row or {})
    host = str(item.get('host') or '')
    from_address = str(item.get('from_address') or '')
    name = str(item.get('name') or '').strip()
    return {
        'id': str(item.get('id') or ''),
        'display_name': str(item.get('display_name') or name or 'SMTP'),
        'enabled': bool(item.get('enabled')),
        'host': host,
        'port': _int(item.get('port') or 587, 587, 'port'),
        'security': str(item.get('security') or 'starttls'),
        'username': str(item.get('username') or ''),
        'from_address': from_address,
        'from_name': str(item.get('from_name') or 'Nexora'),
        'reply_to': str(item.get('reply_to') or ''),
        'connect_timeout_seconds': _int(
            item.get('connect_timeout_seconds') or 10, 10, 'connect_timeout_seconds',
        ),
        'send_timeout_seconds': _int(
            item.get('send_timeout_seconds') or 20, 20, 'send_timeout_seconds',
        ),
        'rate_limit_per_minute': _int(
            item.get('rate_limit_per_minute') or 60, 60, 'rate_limit_per_minute',
        ),
        'has_password': bool(str(item.get('password_ciphertext') or '').strip()),
        'configured': bool(host.strip() and EMAIL_RE.fullmatch(from_address)),
        'updated_at': _text(item.get('updated_at')),
        'recipient_targets': _targets(item),
        'inherited': bool(inherited),
        'legacy_primary': name.lower() == 'primary',
    }


def _row_by_id(conn, profile_id):
    return conn.execute(
        'SELECT * FROM notification_smtp_configs WHERE tenant_id = ? AND id = ? LIMIT 1',
        (TENANT_ID, str(profile_id)),
    ).fetchone()


def list_profiles(conn):
    rows = conn.execute(
        'SELECT * FROM notification_smtp_configs WHERE tenant_id = ? '
        'ORDER BY updated_at DESC, id',
        (TENANT_ID,),
    ).fetchall()
    return {'items': [_safe(row) for row in rows]}


def get_profile(conn, profile_id):
    row = _row_by_id(conn, profile_id)
    if not row:
        raise LookupError('邮件通道配置不存在。')
    return _safe(row)


def get_raw_profile(conn, profile_id):
    """返回引擎发信需要的原始行（仍然只在本进程内使用）。"""
    row = _row_by_id(conn, profile_id)
    if not row:
        raise LookupError('邮件通道配置不存在。')
    return dict(row)


def _validated_values(payload, existing):
    current = existing or {}
    host = str(payload.get('host', current.get('host', '')) or '').strip()
    from_address = str(
        payload.get('from_address', current.get('from_address', '')) or '',
    ).strip()
    security = str(
        payload.get('security', current.get('security', 'starttls')) or 'starttls',
    ).strip().lower()
    if not host:
        raise ValueError('SMTP 服务器地址必填。')
    if security not in SECURITY_MODES:
        raise ValueError('security 只能是 ssl、starttls 或 none。')
    if not EMAIL_RE.fullmatch(from_address):
        raise ValueError('发件人地址必须是合法邮箱。')
    default_port = 465 if security == 'ssl' else 587
    port = _int(payload.get('port', current.get('port', default_port)), default_port, 'port')
    connect_timeout = _int(
        payload.get('connect_timeout_seconds', current.get('connect_timeout_seconds', 10)),
        10, 'connect_timeout_seconds',
    )
    send_timeout = _int(
        payload.get('send_timeout_seconds', current.get('send_timeout_seconds', 20)),
        20, 'send_timeout_seconds',
    )
    rate_limit = _int(
        payload.get('rate_limit_per_minute', current.get('rate_limit_per_minute', 60)),
        60, 'rate_limit_per_minute',
    )
    if not 1 <= port <= 65535:
        raise ValueError('端口必须在 1–65535 之间。')
    if not 1 <= connect_timeout <= 120 or not 1 <= send_timeout <= 120:
        raise ValueError('连接/发送超时必须在 1–120 秒之间。')
    if not 1 <= rate_limit <= 10000:
        raise ValueError('每分钟发送上限必须在 1–10000 之间。')
    reply_to = str(payload.get('reply_to', current.get('reply_to', '')) or '').strip()
    if reply_to and not EMAIL_RE.fullmatch(reply_to):
        raise ValueError('回信地址必须是合法邮箱。')
    from_name = str(
        payload.get('from_name', current.get('from_name', 'Nexora')) or 'Nexora',
    ).strip()[:120]
    username = str(payload.get('username', current.get('username', '')) or '').strip()[:200]
    enabled = bool(payload.get('enabled', current.get('enabled', False)))
    return {
        'host': host,
        'port': port,
        'security': security,
        'username': username,
        'from_address': from_address,
        'from_name': from_name or 'Nexora',
        'reply_to': reply_to,
        'connect_timeout_seconds': connect_timeout,
        'send_timeout_seconds': send_timeout,
        'rate_limit_per_minute': rate_limit,
        'enabled': enabled,
    }


def save_profile(conn, payload, profile_id=None, user=None):
    payload = payload if isinstance(payload, dict) else {}
    row = _row_by_id(conn, profile_id) if profile_id else None
    if profile_id and not row:
        raise LookupError('邮件通道配置不存在。')
    existing = dict(row) if row else None
    values = _validated_values(payload, existing)
    if payload.get('recipient_targets') is not None:
        targets = _validated_targets(conn, payload.get('recipient_targets'))
    elif existing:
        targets = _targets(existing)
    else:
        targets = []
    if not targets:
        raise ValueError('邮件通道至少要配置一个收件人或用户组。')

    name = str((existing or {}).get('name') or payload.get('name') or '').strip()
    if not name:
        name = f'smtp_{uuid.uuid4().hex[:16]}'
    if not NAME_RE.fullmatch(name):
        raise ValueError('name 只能包含字母、数字、点、下划线或连字符。')
    display_name = str(
        payload.get('display_name', (existing or {}).get('display_name') or name)
        or name,
    ).strip()[:120]
    if not display_name:
        raise ValueError('显示名称必填。')

    password = str(payload.get('password') or '').strip()
    old_ciphertext = str((existing or {}).get('password_ciphertext') or '')
    if password:
        password_ciphertext = _encrypt_password(password)
    elif payload.get('clear_password'):
        password_ciphertext = ''
    else:
        password_ciphertext = old_ciphertext

    now = _now()
    actor = str((user or {}).get('username') or 'system')
    config_id = str((existing or {}).get('id') or f'smtp_{uuid.uuid4().hex[:16]}')
    conn.execute(
        '''INSERT INTO notification_smtp_configs
               (id, tenant_id, name, display_name, enabled, host, port, security,
                username, password_ciphertext, from_address, from_name, reply_to,
                connect_timeout_seconds, send_timeout_seconds, rate_limit_per_minute,
                recipient_targets_json, created_by, created_at, updated_by, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (tenant_id, name) DO UPDATE
               SET display_name = EXCLUDED.display_name,
                   enabled = EXCLUDED.enabled,
                   host = EXCLUDED.host,
                   port = EXCLUDED.port,
                   security = EXCLUDED.security,
                   username = EXCLUDED.username,
                   password_ciphertext = EXCLUDED.password_ciphertext,
                   from_address = EXCLUDED.from_address,
                   from_name = EXCLUDED.from_name,
                   reply_to = EXCLUDED.reply_to,
                   connect_timeout_seconds = EXCLUDED.connect_timeout_seconds,
                   send_timeout_seconds = EXCLUDED.send_timeout_seconds,
                   rate_limit_per_minute = EXCLUDED.rate_limit_per_minute,
                   recipient_targets_json = EXCLUDED.recipient_targets_json,
                   updated_by = EXCLUDED.updated_by,
                   updated_at = EXCLUDED.updated_at''',
        (
            config_id, TENANT_ID, name, display_name, bool(values['enabled']),
            values['host'], values['port'], values['security'], values['username'],
            password_ciphertext, values['from_address'], values['from_name'],
            values['reply_to'], values['connect_timeout_seconds'],
            values['send_timeout_seconds'], values['rate_limit_per_minute'],
            json.dumps(targets, ensure_ascii=False), actor, now, actor, now,
        ),
    )
    conn.commit()
    return get_profile(conn, config_id)


def set_enabled(conn, profile_id, enabled, user=None):
    row = _row_by_id(conn, profile_id)
    if not row:
        raise LookupError('邮件通道配置不存在。')
    conn.execute(
        'UPDATE notification_smtp_configs SET enabled = ?, updated_by = ?, '
        'updated_at = ? WHERE tenant_id = ? AND id = ?',
        (
            bool(enabled), str((user or {}).get('username') or 'system'),
            _now(), TENANT_ID, str(profile_id),
        ),
    )
    conn.commit()
    return get_profile(conn, profile_id)


def delete_profile(conn, profile_id):
    row = _row_by_id(conn, profile_id)
    if not row:
        raise LookupError('邮件通道配置不存在。')
    display_name = str(row['display_name'] or row['name'] or 'SMTP')
    conn.execute(
        'DELETE FROM notification_smtp_configs WHERE tenant_id = ? AND id = ?',
        (TENANT_ID, str(profile_id)),
    )
    conn.commit()
    return {'deleted': True, 'id': str(profile_id), 'display_name': display_name}


def list_recipients(conn):
    rows = [
        dict(row) for row in conn.execute(
            "SELECT id, username, display_name, email, group_name FROM users "
            "WHERE status = 'active' "
            "ORDER BY COALESCE(NULLIF(display_name, ''), username), username",
        ).fetchall()
    ]
    groups = {}
    for row in rows:
        group_name = str(row.get('group_name') or '').strip()
        if group_name:
            groups[group_name] = groups.get(group_name, 0) + 1
    return {
        'groups': [
            {'name': name, 'member_count': count}
            for name, count in sorted(groups.items())
        ],
        'users': [
            {
                'id': str(row.get('id') or ''),
                'username': str(row.get('username') or ''),
                'display_name': str(row.get('display_name') or ''),
                'email': str(row.get('email') or ''),
                'group_name': str(row.get('group_name') or ''),
            }
            for row in rows
        ],
    }
