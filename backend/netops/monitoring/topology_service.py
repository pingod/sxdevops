"""拓扑布局的按用户保存与读取。"""
from __future__ import annotations

import json
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_layout(conn, user_id):
    row = conn.execute(
        'SELECT layout_json, updated_at FROM topology_layouts WHERE user_id = ?',
        (user_id,),
    ).fetchone()
    if not row:
        return {'user_id': user_id, 'layout': {}, 'updated_at': None}
    try:
        layout = json.loads(row['layout_json'] or '{}')
    except (TypeError, ValueError):
        layout = {}
    return {
        'user_id': user_id,
        'layout': layout if isinstance(layout, dict) else {},
        'updated_at': row['updated_at'],
    }


def save_layout(conn, user_id, payload):
    layout = payload.get('layout') if isinstance(payload, dict) else None
    if layout is None and isinstance(payload, dict):
        layout = payload
    if not isinstance(layout, dict):
        raise ValueError('布局必须是对象')
    now = _now()
    conn.execute(
        '''
        INSERT INTO topology_layouts (user_id, layout_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
          layout_json = excluded.layout_json,
          updated_at = excluded.updated_at
        ''',
        (user_id, json.dumps(layout, ensure_ascii=False), now),
    )
    conn.commit()
    return {'user_id': user_id, 'layout': layout, 'updated_at': now}