"""配置模板全局变量库：参数校验、白名单投影与增删改查。

变量存放在引擎共享的 ``global_vars`` 表，键名唯一。本模块只做本地 CRUD，
不渲染模板、不下发设备；变量值按原样保存与返回，不应存放凭据。
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

MAX_KEY = 64
MAX_VALUE = 4096
MAX_KEYWORD = 120
KEY_PATTERN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')

_COLUMNS = 'id, key, value, created_at, updated_at'


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row_dict(row) -> dict:
    if row is None:
        return {}
    if isinstance(row, dict):
        return dict(row)
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _text(value, limit: int) -> str:
    return str(value if value is not None else '').strip()[:limit]


def _serialize(row) -> dict:
    row = _row_dict(row)
    return {
        'id': str(row.get('id') or ''),
        'key': str(row.get('key') or ''),
        'value': str(row.get('value') if row.get('value') is not None else ''),
        'created_at': str(row.get('created_at') or ''),
        'updated_at': str(row.get('updated_at') or ''),
    }


def _validate_key(raw) -> str:
    key = str(raw if raw is not None else '').strip()
    if not key:
        raise ValueError('变量名不能为空。')
    if len(key) > MAX_KEY:
        raise ValueError(f'变量名不能超过 {MAX_KEY} 字符。')
    if not KEY_PATTERN.match(key):
        raise ValueError('变量名只能以字母或下划线开头，且只包含字母、数字和下划线。')
    return key


def _validate_value(raw) -> str:
    value = str(raw if raw is not None else '')
    if len(value) > MAX_VALUE:
        raise ValueError(f'变量值不能超过 {MAX_VALUE} 字符。')
    return value


def _validate(payload) -> dict:
    if not isinstance(payload, dict):
        raise ValueError('变量参数必须是对象。')
    return {
        'key': _validate_key(payload.get('key')),
        'value': _validate_value(payload.get('value')),
    }


def list_vars(conn, keyword='') -> dict:
    """列出全部全局变量，可选按变量名模糊筛选，按变量名排序。"""
    text = _text(keyword, MAX_KEYWORD)
    if text:
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM global_vars '
            'WHERE LOWER(key) LIKE ? ORDER BY key',
            (f'%{text.lower()}%',),
        ).fetchall()
    else:
        rows = conn.execute(
            f'SELECT {_COLUMNS} FROM global_vars ORDER BY key'
        ).fetchall()
    items = [_serialize(row) for row in rows or []]
    return {'items': items, 'total': len(items)}


def get_var(conn, var_id) -> dict:
    key = str(var_id if var_id is not None else '').strip()
    row = conn.execute(
        f'SELECT {_COLUMNS} FROM global_vars WHERE id = ?', (key,)
    ).fetchone()
    if not row:
        raise LookupError('全局变量不存在。')
    return _serialize(row)


def create_var(conn, payload) -> dict:
    data = _validate(payload)
    duplicate = conn.execute(
        'SELECT id FROM global_vars WHERE LOWER(key) = LOWER(?)', (data['key'],)
    ).fetchone()
    if duplicate:
        raise FileExistsError('变量名已存在。')
    var_id = uuid.uuid4().hex
    now = _now()
    conn.execute(
        'INSERT INTO global_vars (id, key, value, created_at, updated_at) '
        'VALUES (?, ?, ?, ?, ?)',
        (var_id, data['key'], data['value'], now, now),
    )
    conn.commit()
    return {
        'id': var_id,
        'key': data['key'],
        'value': data['value'],
        'created_at': now,
        'updated_at': now,
    }


def update_var(conn, var_id, payload) -> dict:
    key = str(var_id if var_id is not None else '').strip()
    existing = conn.execute(
        'SELECT id, created_at FROM global_vars WHERE id = ?', (key,)
    ).fetchone()
    if not existing:
        raise LookupError('全局变量不存在。')
    data = _validate(payload)
    duplicate = conn.execute(
        'SELECT id FROM global_vars WHERE LOWER(key) = LOWER(?) AND id <> ?',
        (data['key'], key),
    ).fetchone()
    if duplicate:
        raise FileExistsError('变量名已存在。')
    now = _now()
    conn.execute(
        'UPDATE global_vars SET key = ?, value = ?, updated_at = ? WHERE id = ?',
        (data['key'], data['value'], now, key),
    )
    conn.commit()
    return {
        'id': key,
        'key': data['key'],
        'value': data['value'],
        'created_at': str(_row_dict(existing).get('created_at') or ''),
        'updated_at': now,
    }


def delete_var(conn, var_id) -> dict:
    key = str(var_id if var_id is not None else '').strip()
    row = conn.execute(
        'SELECT id, key FROM global_vars WHERE id = ?', (key,)
    ).fetchone()
    if not row:
        raise LookupError('全局变量不存在。')
    conn.execute('DELETE FROM global_vars WHERE id = ?', (key,))
    conn.commit()
    return {
        'success': True,
        'id': key,
        'key': str(_row_dict(row).get('key') or ''),
    }
