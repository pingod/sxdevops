"""终端位置漂移历史（适配层）。

引擎在 ARP / 终端采集发现同一 IP 的接入设备、端口或 VLAN 变化时，向
``endpoint_history`` 写入一条 ``drift`` 记录（旧位置 → 新位置）。本适配层：

- 按调用者资源范围只保留“新接入设备”在授权范围内的记录；
- 关键词、漂移类型与时间窗筛选，服务端分页；
- 旧接入设备不在授权范围内时，旧设备/端口字段置空，避免跨范围泄露。

``detected_at`` 由不同采集路径写入，既有 ``YYYY-MM-DD HH:MM:SS`` 也有
ISO 8601 字符串，因此时间窗在 Python 侧解析后过滤。扫描行数设有上限，
超出时返回 ``truncated=true``。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

MAX_TEXT = 200
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
MAX_PAGE = 100000
MAX_SCAN = 5000
MAX_HOURS = 720
MIN_HOURS = 1

DRIFT_TYPES = ('drift',)

_ENTRY_FIELDS = (
    'id', 'ip', 'mac', 'old_device_id', 'old_device_name', 'old_port', 'old_vlan',
    'new_device_id', 'new_device_name', 'new_port', 'new_vlan', 'drift_type',
    'detected_at',
)

_TIME_FORMATS = ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S')


def _row_get(row, key, index=0):
    if row is None:
        return None
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        pass
    try:
        return row[index]
    except (IndexError, TypeError):
        return None


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    return str(value or '').strip()[:limit]


def _int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def page_params(page, page_size) -> tuple[int, int]:
    try:
        page_no = int(page or 1)
    except (TypeError, ValueError):
        page_no = 1
    try:
        size = int(page_size or DEFAULT_PAGE_SIZE)
    except (TypeError, ValueError):
        size = DEFAULT_PAGE_SIZE
    return min(max(page_no, 1), MAX_PAGE), min(max(size, 1), MAX_PAGE_SIZE)


def normalize_drift_type(value) -> str:
    text = _clean(value, 40).lower()
    if not text or text == 'all':
        return ''
    if text not in DRIFT_TYPES:
        raise ValueError('不支持的漂移类型。')
    return text


def normalize_hours(value) -> int | None:
    """时间窗（小时）；空值表示不限。"""
    if value in (None, ''):
        return None
    try:
        hours = int(value)
    except (TypeError, ValueError):
        raise ValueError('hours 必须是整数小时。') from None
    if hours < MIN_HOURS or hours > MAX_HOURS:
        raise ValueError(f'hours 必须在 {MIN_HOURS}-{MAX_HOURS} 之间。')
    return hours


def _parse_time(value) -> datetime | None:
    raw = _clean(value, 64)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        parsed = None
        for fmt in _TIME_FORMATS:
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _visible_devices(conn, user) -> set[str] | None:
    """返回授权设备集合；``None`` 表示不受限。"""
    from netops.engine.services.rack_scope_service import (
        allowed_resource_scope,
        device_scope_predicate,
    )

    scope = allowed_resource_scope(conn, user if isinstance(user, dict) else {}, 'asset', 'view')
    if scope.site_ids is None and scope.device_group_ids is None:
        return None
    predicate, params = device_scope_predicate(scope, device_alias='d')
    if not predicate:
        return set()
    rows = conn.execute(
        f'SELECT d.id FROM devices d WHERE {predicate}', tuple(params),
    ).fetchall()
    visible = {str(_row_get(row, 'id') or '').strip() for row in rows or []}
    visible.discard('')
    return visible


def list_endpoint_history(conn, user, *, page=1, page_size=DEFAULT_PAGE_SIZE,
                          keyword='', drift_type='', hours=None) -> dict:
    """分页返回终端位置漂移记录。"""
    page_no, size = page_params(page, page_size)
    kind = normalize_drift_type(drift_type)
    window = normalize_hours(hours)
    search = _clean(keyword, MAX_TEXT).lower()

    clauses = ["COALESCE(eh.drift_type, '') IN ('drift')"]
    params: list[Any] = []
    if kind:
        clauses.append('eh.drift_type = ?')
        params.append(kind)
    if search:
        pattern = f'%{search}%'
        columns = ('eh.ip', 'eh.mac', 'eh.old_switch_id', 'eh.new_switch_id')
        clauses.append('(' + ' OR '.join(
            f"lower(COALESCE({column}, '')) LIKE ?" for column in columns
        ) + ')')
        params.extend([pattern] * len(columns))

    rows = conn.execute(
        f"""SELECT eh.id, eh.ip, eh.mac, eh.old_switch_id, eh.old_switch_port,
                   eh.old_vlan, eh.new_switch_id, eh.new_switch_port, eh.new_vlan,
                   eh.drift_type, eh.detected_at
              FROM endpoint_history eh
             WHERE {' AND '.join(clauses)}
             ORDER BY eh.detected_at DESC, eh.id DESC
             LIMIT ?""",
        tuple([*params, MAX_SCAN]),
    ).fetchall() or []
    truncated = len(rows) >= MAX_SCAN

    visible = _visible_devices(conn, user)
    names = _device_names(conn, rows)

    cutoff = None
    if window is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=window)

    entries: list[dict] = []
    for row in rows:
        new_id = _clean(_row_get(row, 'new_switch_id'), MAX_TEXT)
        old_id = _clean(_row_get(row, 'old_switch_id'), MAX_TEXT)
        if visible is not None and new_id not in visible:
            continue
        if cutoff is not None:
            detected = _parse_time(_row_get(row, 'detected_at'))
            if detected is None or detected < cutoff:
                continue
        old_visible = visible is None or (old_id and old_id in visible)
        entries.append({
            'id': _clean(_row_get(row, 'id'), MAX_TEXT),
            'ip': _clean(_row_get(row, 'ip')),
            'mac': _clean(_row_get(row, 'mac')),
            'old_device_id': old_id if old_visible else '',
            'old_device_name': (names.get(old_id) or '') if old_visible else '',
            'old_port': _clean(_row_get(row, 'old_switch_port')) if old_visible else '',
            'old_vlan': _clean(_row_get(row, 'old_vlan')) if old_visible else '',
            'new_device_id': new_id,
            'new_device_name': names.get(new_id) or '',
            'new_port': _clean(_row_get(row, 'new_switch_port')),
            'new_vlan': _clean(_row_get(row, 'new_vlan')),
            'drift_type': _clean(_row_get(row, 'drift_type'), 40),
            'detected_at': _clean(_row_get(row, 'detected_at'), 64),
        })

    total = len(entries)
    start = (page_no - 1) * size
    items = [{field: entry.get(field) or '' for field in _ENTRY_FIELDS}
             for entry in entries[start:start + size]]
    device_ids = {entry['new_device_id'] for entry in entries}
    return {
        'total': total,
        'items': items,
        'page': page_no,
        'page_size': size,
        'scope_limited': visible is not None,
        'device_count': len({value for value in device_ids if value}),
        'hours': window,
        'truncated': truncated,
    }


def _device_names(conn, rows) -> dict[str, str]:
    ids = sorted({
        _clean(_row_get(row, key), MAX_TEXT)
        for row in rows
        for key in ('old_switch_id', 'new_switch_id')
    } - {''})
    if not ids:
        return {}
    placeholders = ','.join('?' for _ in ids)
    found = conn.execute(
        f'SELECT id, hostname FROM devices WHERE id IN ({placeholders})', tuple(ids),
    ).fetchall() or []
    return {
        str(_row_get(row, 'id') or '').strip(): _clean(_row_get(row, 'hostname'))
        for row in found
        if str(_row_get(row, 'id') or '').strip()
    }
