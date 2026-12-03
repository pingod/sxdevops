"""配置模板审核记录浏览。

审核动作本身由 ``template_service.review_template`` 写入
``config_template_reviews``；本模块只做只读回看，按审核时间倒序返回最近
若干条记录，不返回模板内容或内部列。
"""
from __future__ import annotations

DEFAULT_LIMIT = 50
MAX_LIMIT = 200

_COLUMNS = 'id, template_id, template_version, action, note, reviewer, reviewed_at'


def _limit(value) -> int:
    if value in (None, ''):
        return DEFAULT_LIMIT
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是 1-200 的整数。')
    if limit < 1 or limit > MAX_LIMIT:
        raise ValueError('limit 必须是 1-200 的整数。')
    return limit


def list_reviews(conn, template_id, params=None):
    """返回模板审核记录（审核时间倒序）与总数。"""
    from . import template_service

    template_service.get_template(conn, template_id)
    limit = _limit((params or {}).get('limit'))
    total = conn.execute(
        'SELECT COUNT(*) AS count FROM config_template_reviews '
        'WHERE template_id = ?',
        (template_id,),
    ).fetchone()['count']
    rows = conn.execute(
        f'SELECT {_COLUMNS} FROM config_template_reviews '
        'WHERE template_id = ? '
        'ORDER BY reviewed_at DESC, id DESC LIMIT ?',
        (template_id, limit),
    ).fetchall()
    return {
        'items': [dict(row) for row in rows or []],
        'total': int(total or 0),
        'limit': limit,
    }
