"""Django 用户 -> nexora.users 桥。

Django 是唯一的账号源；引擎只认 ``users`` 表里的 id/username/role。
每次调用引擎前用当前用户 upsert 一行，并把 NEXORA 的用户字典交给 service。
导入的历史数据仍引用 NEXORA 原生 id，这里不改写。
"""
import logging
import secrets

import bcrypt
from django.contrib.auth import get_user_model

from rbac.services import user_has_permissions

from .db import engine_connection

logger = logging.getLogger(__name__)

NETOPS_USER_ID_PREFIX = 'sx-'
ROLE_ADMIN = 'Administrator'
ROLE_OPERATOR = 'Operator'
ROLE_VIEWER = 'Viewer'


def netops_role(user):
    if getattr(user, 'is_superuser', False) or user_has_permissions(user, ['netops.admin']):
        return ROLE_ADMIN
    if user_has_permissions(user, ['netops.operate']):
        return ROLE_OPERATOR
    return ROLE_VIEWER


def netops_user_id(username):
    return f'{NETOPS_USER_ID_PREFIX}{username}'


def _display_name(user):
    return (user.get_full_name() or '').strip() or user.username


def sync_netops_user(user):
    """幂等同步用户行，返回 nexora 侧实际使用的 id。"""
    if not getattr(user, 'is_authenticated', False):
        raise PermissionError('未登录用户不能映射为网络运维账号。')
    username = user.get_username()
    if not username:
        raise ValueError('当前账号缺少用户名，无法映射为网络运维账号。')

    role = netops_role(user)
    status = 'active' if user.is_active else 'disabled'
    display_name = _display_name(user)

    with engine_connection() as conn:
        row = conn.execute(
            'SELECT id, role, status, display_name FROM users WHERE username = ?',
            (username,),
        ).fetchone()
        if row:
            user_id = str(row[0])
            if (row[1], row[2], row[3] or '') != (role, status, display_name):
                conn.execute(
                    'UPDATE users SET role = ?, status = ?, display_name = ? WHERE id = ?',
                    (role, status, display_name, user_id),
                )
                conn.commit()
            return user_id

        user_id = netops_user_id(username)
        # 随机密码：Django 是唯一登录入口，该密码不可用于 NEXORA 表单登录。
        password_hash = bcrypt.hashpw(
            secrets.token_urlsafe(32).encode('utf-8'), bcrypt.gensalt()
        ).decode('utf-8')
        conn.execute(
            'INSERT INTO users '
            '(id, username, password, role, status, display_name, role_profile, '
            ' tenant_id, scope_type, created_at) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, to_char(now(), \'YYYY-MM-DD"T"HH24:MI:SS\')) '
            'ON CONFLICT (id) DO NOTHING',
            (user_id, username, password_hash, role, status, display_name, '', '', 'global'),
        )
        conn.commit()
        existing = conn.execute(
            'SELECT id FROM users WHERE username = ?', (username,)
        ).fetchone()
        if existing:
            return str(existing[0])
        return user_id


def netops_user_dict(user):
    """构造引擎期望的用户字典（会先同步 nexora.users）。"""
    user_id = sync_netops_user(user)
    return {
        'id': user_id,
        'username': user.get_username(),
        'role': netops_role(user),
        'role_profile': '',
        'tenant_id': '',
        'scope_type': 'global',
    }