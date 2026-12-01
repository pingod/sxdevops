"""网络运维站内消息。

Django 账号是唯一的收件人来源：写入时使用 ``netops.users.id``（``sx-<username>``
或导入的原始 id），查询时只按当前用户过滤。消息按 ``dedupe_key`` 幂等，
重复的业务事件不会给同一用户重复插入。

本模块只依赖 ``netops.core.db``，不导入引擎，避免在模块导入期触发
``DATABASE_URL`` 校验。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from . import db

CATEGORIES = ('change_order', 'playbook', 'sla', 'system')
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_TITLE = 200
MAX_BODY = 2000
MAX_LINK = 500
MAX_REF = 128
MAX_DEDUPE = 200

_COLUMNS = (
    'id, category, title, body, link, ref_type, ref_id, read_at, created_at'
)


def _user_id(user):
    value = str((user or {}).get('id') or (user or {}).get('user_id') or '').strip()
    if not value:
        raise ValueError('当前账号缺少网络运维用户标识')
    return value


def _text(value, field, limit, *, required=False):
    text = str(value or '').strip()
    if not text:
        if required:
            raise ValueError(f'{field}不能为空')
        return ''
    if len(text) > limit:
        raise ValueError(f'{field}长度不能超过 {limit}')
    return text


def _category(value):
    category = str(value or 'system').strip().lower()
    if category not in CATEGORIES:
        raise ValueError(f'不支持的消息分类: {category}')
    return category


def _iso(value):
    if value is None or value == '':
        return ''
    if isinstance(value, datetime):
        return value.isoformat(timespec='seconds')
    return str(value)


def _item(row):
    data = dict(row)
    return {
        'id': str(data.get('id') or ''),
        'category': str(data.get('category') or 'system'),
        'title': str(data.get('title') or ''),
        'body': str(data.get('body') or ''),
        'link': str(data.get('link') or ''),
        'ref_type': str(data.get('ref_type') or ''),
        'ref_id': str(data.get('ref_id') or ''),
        'read': data.get('read_at') is not None,
        'read_at': _iso(data.get('read_at')),
        'created_at': _iso(data.get('created_at')),
    }


def _insert(conn, user_id, *, category, title, body, link, ref_type, ref_id, dedupe_key):
    cursor = conn.execute(
        '''INSERT INTO netops_user_notifications
           (id, user_id, category, title, body, link, ref_type, ref_id, dedupe_key, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, now())
           ON CONFLICT DO NOTHING''',
        (
            str(uuid.uuid4()), user_id, category, title, body, link,
            ref_type, ref_id, dedupe_key,
        ),
    )
    return 1 if (getattr(cursor, 'rowcount', 0) or 0) > 0 else 0


def _payload(**kwargs):
    return {
        'category': _category(kwargs.get('category')),
        'title': _text(kwargs.get('title'), '消息标题', MAX_TITLE, required=True),
        'body': _text(kwargs.get('body'), '消息内容', MAX_BODY),
        'link': _text(kwargs.get('link'), '跳转地址', MAX_LINK),
        'ref_type': _text(kwargs.get('ref_type'), '业务类型', MAX_REF),
        'ref_id': _text(kwargs.get('ref_id'), '业务标识', MAX_REF),
        'dedupe_key': _text(kwargs.get('dedupe_key'), '去重键', MAX_DEDUPE),
    }


def notify_users(user_ids, *, exclude_user_id='', **kwargs):
    """给指定网络运维用户写站内消息，返回实际新增条数。"""
    payload = _payload(**kwargs)
    excluded = str(exclude_user_id or '').strip()
    recipients = sorted({
        str(user_id or '').strip()
        for user_id in user_ids or []
        if str(user_id or '').strip()
    } - ({excluded} if excluded else set()))
    if not recipients:
        return 0
    inserted = 0
    with db.engine_connection() as conn:
        for user_id in recipients:
            inserted += _insert(conn, user_id, **payload)
        conn.commit()
    return inserted


def user_ids_for_roles(roles):
    """返回指定网络运维角色下的活跃用户 id。"""
    role_names = sorted({
        str(role or '').strip() for role in roles or [] if str(role or '').strip()
    })
    if not role_names:
        return []
    placeholders = ', '.join('?' for _ in role_names)
    with db.engine_connection() as conn:
        rows = conn.execute(
            f"SELECT id FROM users WHERE status = 'active' AND role IN ({placeholders})",
            role_names,
        ).fetchall()
    return [
        str(dict(row).get('id') or '').strip()
        for row in rows
        if str(dict(row).get('id') or '').strip()
    ]


def notify_roles(roles, *, exclude_user_id='', **kwargs):
    """给指定网络运维角色下的活跃用户写站内消息。"""
    payload = _payload(**kwargs)
    role_names = sorted({
        str(role or '').strip() for role in roles or [] if str(role or '').strip()
    })
    if not role_names:
        return 0
    excluded = str(exclude_user_id or '').strip()
    placeholders = ', '.join('?' for _ in role_names)
    inserted = 0
    with db.engine_connection() as conn:
        rows = conn.execute(
            f"SELECT id FROM users WHERE status = 'active' AND role IN ({placeholders})",
            role_names,
        ).fetchall()
        for row in rows:
            user_id = str(dict(row).get('id') or '').strip()
            if not user_id or user_id == excluded:
                continue
            inserted += _insert(conn, user_id, **payload)
        conn.commit()
    return inserted


def _positive_int(value, default):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return number if number > 0 else default


def _truthy(value):
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'on'}


def list_notifications(user, params=None):
    """当前用户的消息分页，返回 ``items/total/unread`` 信封。"""
    params = params if hasattr(params, 'get') else {}
    user_id = _user_id(user)
    page = _positive_int(params.get('page'), 1)
    page_size = min(
        _positive_int(params.get('page_size'), DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE,
    )
    offset = (page - 1) * page_size
    clauses = ['user_id = ?']
    args = [user_id]
    category = str(params.get('category') or '').strip().lower()
    if category:
        clauses.append('category = ?')
        args.append(_category(category))
    if _truthy(params.get('unread') or params.get('unread_only')):
        clauses.append('read_at IS NULL')
    where = ' AND '.join(clauses)
    with db.engine_connection() as conn:
        total = conn.execute(
            f'SELECT COUNT(*) AS total FROM netops_user_notifications WHERE {where}',
            args,
        ).fetchone()
        unread = conn.execute(
            'SELECT COUNT(*) AS total FROM netops_user_notifications '
            'WHERE user_id = ? AND read_at IS NULL',
            [user_id],
        ).fetchone()
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM netops_user_notifications '
            f'WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?',
            [*args, page_size, offset],
        ).fetchall()
    return {
        'items': [_item(row) for row in rows],
        'total': int(dict(total).get('total') or 0) if total else 0,
        'unread': int(dict(unread).get('total') or 0) if unread else 0,
        'page': page,
        'page_size': page_size,
    }


def summary(user):
    """未读汇总与分类计数。"""
    user_id = _user_id(user)
    with db.engine_connection() as conn:
        rows = conn.execute(
            '''SELECT category, COUNT(*) AS total,
                      COUNT(*) FILTER (WHERE read_at IS NULL) AS unread
               FROM netops_user_notifications
               WHERE user_id = ?
               GROUP BY category''',
            [user_id],
        ).fetchall()
    categories = []
    total = 0
    unread = 0
    for row in rows:
        data = dict(row)
        item_total = int(data.get('total') or 0)
        item_unread = int(data.get('unread') or 0)
        total += item_total
        unread += item_unread
        categories.append({
            'category': str(data.get('category') or 'system'),
            'total': item_total,
            'unread': item_unread,
        })
    return {'total': total, 'unread': unread, 'categories': categories}


def mark_read(user, notification_id):
    """把当前用户的一条消息标记为已读；不存在或越权时抛 LookupError。"""
    user_id = _user_id(user)
    message_id = str(notification_id or '').strip()
    if not message_id:
        raise ValueError('消息标识不能为空')
    with db.engine_connection() as conn:
        cursor = conn.execute(
            f'''UPDATE netops_user_notifications
                SET read_at = COALESCE(read_at, now())
                WHERE id = ? AND user_id = ?
                RETURNING {_COLUMNS}''',
            [message_id, user_id],
        )
        row = cursor.fetchone()
        conn.commit()
    if not row:
        raise LookupError('消息不存在')
    return _item(row)


def mark_all_read(user):
    """把当前用户的全部未读消息标记为已读，返回更新条数。"""
    user_id = _user_id(user)
    with db.engine_connection() as conn:
        cursor = conn.execute(
            'UPDATE netops_user_notifications SET read_at = now() '
            'WHERE user_id = ? AND read_at IS NULL',
            [user_id],
        )
        updated = int(getattr(cursor, 'rowcount', 0) or 0)
        conn.commit()
    return {'updated': updated}


def delete_notification(user, notification_id):
    """删除当前用户的一条消息；不存在或越权时抛 LookupError。"""
    user_id = _user_id(user)
    message_id = str(notification_id or '').strip()
    if not message_id:
        raise ValueError('消息标识不能为空')
    with db.engine_connection() as conn:
        cursor = conn.execute(
            'DELETE FROM netops_user_notifications WHERE id = ? AND user_id = ?',
            [message_id, user_id],
        )
        deleted = int(getattr(cursor, 'rowcount', 0) or 0)
        conn.commit()
    if not deleted:
        raise LookupError('消息不存在')
    return {'deleted': 1}


def clear_notifications(user, scope='read'):
    """批量清理当前用户的消息；scope=read 只删除已读，all 删除全部。"""
    user_id = _user_id(user)
    scope = str(scope or 'read').strip().lower()
    if scope not in {'read', 'all'}:
        raise ValueError('清理范围仅支持 read 或 all')
    where = 'user_id = ?'
    params = [user_id]
    if scope == 'read':
        where += ' AND read_at IS NOT NULL'
    with db.engine_connection() as conn:
        cursor = conn.execute(
            f'DELETE FROM netops_user_notifications WHERE {where}', params,
        )
        deleted = int(getattr(cursor, 'rowcount', 0) or 0)
        conn.commit()
    return {'deleted': deleted, 'scope': scope}
