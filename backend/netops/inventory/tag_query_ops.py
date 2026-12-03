"""按标签查找设备：条件组与表达式两种过滤方式。

对齐上游 ``GET /tags/query`` 与 ``POST /tags/resolve-devices``，复用引擎
``tag_service.resolve_device_ids_by_filter`` / ``resolve_device_ids_by_expression``，
并在返回设备 ID 之外补充设备白名单字段，供页面直接展示。
"""
from __future__ import annotations

MAX_TAGS = 100
MAX_GROUPS = 50
ENRICH_CHUNK = 200


def _service():
    from netops.engine.services import tag_service

    return tag_service


def _flag(value, default):
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


def _tag_ids(value, label, *, allow_empty=False):
    if value is None:
        items = []
    elif isinstance(value, str):
        items = [item for item in value.split(',')]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        raise ValueError(f'{label} 必须是数组或逗号分隔字符串。')
    cleaned = []
    for raw in items:
        text = str(raw or '').strip()
        if not text:
            continue
        if len(text) > 128:
            raise ValueError(f'{label} 中的标签 ID 过长。')
        if text not in cleaned:
            cleaned.append(text)
    if len(cleaned) > MAX_TAGS:
        raise ValueError(f'{label} 最多 {MAX_TAGS} 个标签。')
    if not cleaned and not allow_empty:
        raise ValueError(f'{label} 不能为空。')
    return cleaned


def _attach_devices(conn, device_ids):
    if not device_ids:
        return []
    rows = []
    for offset in range(0, len(device_ids), ENRICH_CHUNK):
        chunk = device_ids[offset:offset + ENRICH_CHUNK]
        placeholders = ', '.join('?' for _ in chunk)
        rows.extend(
            dict(row) for row in conn.execute(
                'SELECT id, hostname, ip_address, platform, status FROM devices '
                f'WHERE id IN ({placeholders})',
                tuple(chunk),
            ).fetchall()
        )
    by_id = {str(row.get('id')): row for row in rows}
    return [by_id[item] for item in device_ids if item in by_id]


def _payload(conn, device_ids):
    ids = [str(item) for item in (device_ids or [])]
    return {
        'device_ids': ids,
        'devices': _attach_devices(conn, ids),
        'total': len(ids),
    }


def query_devices(conn, params):
    params = params or {}
    include = _tag_ids(params.get('tag_ids'), 'tag_ids')
    exclude = _tag_ids(
        params.get('exclude_tag_ids'), 'exclude_tag_ids', allow_empty=True,
    )
    match_all = _flag(params.get('match_all'), True)
    groups = [[tag_id] for tag_id in include] if match_all else [include]
    ids = _service().resolve_device_ids_by_filter(conn, groups, exclude)
    return _payload(conn, ids)


def resolve_devices(conn, payload):
    payload = payload if isinstance(payload, dict) else {}
    expression = payload.get('expression')
    if expression is not None:
        if not isinstance(expression, (dict, list)):
            raise ValueError('expression 必须是对象或数组。')
        ids = _service().resolve_device_ids_by_expression(conn, expression)
        return _payload(conn, ids)

    include_groups = payload.get('include_groups')
    if include_groups is None:
        raise ValueError('必须提供 expression 或 include_groups。')
    if not isinstance(include_groups, (list, tuple)):
        raise ValueError('include_groups 必须是二维数组。')
    if len(include_groups) > MAX_GROUPS:
        raise ValueError(f'include_groups 最多 {MAX_GROUPS} 组。')
    groups = []
    for group in include_groups:
        groups.append(_tag_ids(group, 'include_groups', allow_empty=True))
    exclude = _tag_ids(
        payload.get('exclude_tag_ids'), 'exclude_tag_ids', allow_empty=True,
    )
    ids = _service().resolve_device_ids_by_filter(conn, groups, exclude)
    return _payload(conn, ids)
