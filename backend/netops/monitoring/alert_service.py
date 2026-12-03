"""告警中心：列表、摘要、详情与处理动作。

NEXORA 的告警列表逻辑写在 FastAPI 路由里；吸收时把读取与状态变更收敛
到本模块，写操作统一补一条 ``alert_activity`` 流水。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

OPEN_SQL = "COALESCE(ae.resolved_at, '') = ''"
BATCH_LIMIT = 200
BATCH_ACK_STATUSES = ('acknowledged', 'investigating')


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _values(params, key):
    raw = params.get(key)
    if raw in (None, ''):
        return []
    if isinstance(raw, (list, tuple)):
        items = raw
    else:
        items = str(raw).split(',')
    return [str(item).strip() for item in items if str(item).strip()]


def _where(params):
    clauses = []
    values = []
    severities = _values(params, 'severity')
    if severities:
        clauses.append(
            'ae.severity IN (' + ','.join('?' for _ in severities) + ')'
        )
        values.extend(severities)
    statuses = _values(params, 'status')
    if statuses:
        parts = []
        for status in statuses:
            if status == 'open':
                parts.append(f"({OPEN_SQL} AND COALESCE(ae.workflow_status, 'open') <> 'resolved')")
            elif status == 'resolved':
                parts.append(f"COALESCE(ae.resolved_at, '') <> ''")
            else:
                parts.append("ae.workflow_status = ?")
                values.append(status)
            # 只有非枚举值才追加参数，这里统一由上面分支处理。
        clauses.append('(' + ' OR '.join(parts) + ')')
    device_id = str(params.get('device_id') or '').strip()
    if device_id:
        clauses.append('ae.device_id = ?')
        values.append(device_id)
    keyword = str(params.get('keyword') or params.get('search') or '').strip().lower()
    if keyword:
        clauses.append(
            '''(
                LOWER(COALESCE(ae.title, '')) LIKE ?
                OR LOWER(COALESCE(ae.message, '')) LIKE ?
                OR LOWER(COALESCE(ae.dedupe_key, '')) LIKE ?
                OR LOWER(COALESCE(d.hostname, '')) LIKE ?
            )'''
        )
        values.extend([f'%{keyword}%'] * 4)
    start = str(params.get('start') or params.get('start_at') or '').strip()
    if start:
        clauses.append('ae.created_at >= ?')
        values.append(start)
    end = str(params.get('end') or params.get('end_at') or '').strip()
    if end:
        clauses.append('ae.created_at <= ?')
        values.append(end)
    if str(params.get('only_open') or '').lower() in {'1', 'true', 'yes'}:
        clauses.append(OPEN_SQL)
    return (' AND '.join(clauses) if clauses else '1 = 1'), values


def list_alerts(conn, params, page=1, page_size=20):
    where, values = _where(params)
    total = conn.execute(
        f'''
        SELECT COUNT(*) AS count
        FROM alert_events ae
        LEFT JOIN devices d ON d.id = ae.device_id
        WHERE {where}
        ''',
        tuple(values),
    ).fetchone()['count']
    rows = conn.execute(
        f'''
        SELECT ae.id, ae.dedupe_key, ae.source, ae.severity, ae.title,
               ae.message, ae.device_id, ae.interface_name, ae.created_at,
               ae.resolved_at, ae.workflow_status, ae.assignee, ae.ack_by,
               ae.ack_at, ae.note, ae.updated_at, ae.flap_count,
               ae.is_suppressed, ae.correlation_id, ae.storm_id,
               ae.impact_score, ae.suggested_severity,
               d.hostname AS device_hostname, d.ip_address, d.platform
        FROM alert_events ae
        LEFT JOIN devices d ON d.id = ae.device_id
        WHERE {where}
        ORDER BY ae.created_at DESC
        LIMIT ? OFFSET ?
        ''',
        tuple([*values, page_size, (page - 1) * page_size]),
    ).fetchall()
    return [dict(row) for row in rows], int(total or 0)


def summary(conn):
    severity_rows = conn.execute(
        f'''
        SELECT ae.severity, COUNT(*) AS count
        FROM alert_events ae
        WHERE {OPEN_SQL}
        GROUP BY ae.severity
        '''
    ).fetchall()
    status_rows = conn.execute(
        f'''
        SELECT COALESCE(ae.workflow_status, 'open') AS status, COUNT(*) AS count
        FROM alert_events ae
        WHERE {OPEN_SQL}
        GROUP BY COALESCE(ae.workflow_status, 'open')
        '''
    ).fetchall()
    device_row = conn.execute(
        f'''
        SELECT COUNT(DISTINCT ae.device_id) AS count
        FROM alert_events ae
        WHERE {OPEN_SQL} AND COALESCE(ae.device_id, '') <> ''
        '''
    ).fetchone()
    by_severity = {row['severity']: int(row['count'] or 0) for row in severity_rows}
    by_status = {row['status']: int(row['count'] or 0) for row in status_rows}
    return {
        'open_total': sum(by_severity.values()),
        'by_severity': by_severity,
        'critical': by_severity.get('critical', 0),
        'major': by_severity.get('major', 0),
        'warning': by_severity.get('warning', 0),
        'info': by_severity.get('info', 0),
        'by_status': by_status,
        'device_count': int((device_row or {}).get('count') or 0),
    }


def get_alert(conn, alert_id):
    row = conn.execute(
        '''
        SELECT ae.*, d.hostname AS device_hostname, d.ip_address, d.platform
        FROM alert_events ae
        LEFT JOIN devices d ON d.id = ae.device_id
        WHERE ae.id = ?
        ''',
        (alert_id,),
    ).fetchone()
    if not row:
        raise LookupError('告警不存在')
    item = dict(row)
    item['status'] = (
        'resolved' if item.get('resolved_at')
        else (item.get('workflow_status') or 'open')
    )
    return item


def activity(conn, alert_id, limit=100):
    get_alert(conn, alert_id)
    rows = conn.execute(
        '''
        SELECT id, alert_id, event_type, actor_id, from_state, to_state,
               note, metadata_json, created_at
        FROM alert_activity
        WHERE alert_id = ?
        ORDER BY created_at DESC
        LIMIT ?
        ''',
        (alert_id, int(limit)),
    ).fetchall()
    return [dict(row) for row in rows]


def _insert_activity(conn, alert_id, event_type, actor, from_state, to_state, note):
    conn.execute(
        '''
        INSERT INTO alert_activity
        (id, alert_id, event_type, actor_id, from_state, to_state, note,
         metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, '{}', ?)
        ''',
        (
            f'act-{uuid.uuid4().hex[:16]}', alert_id, event_type, actor,
            from_state, to_state, note, _now(),
        ),
    )


def acknowledge(conn, alert_id, actor, note=''):
    alert = get_alert(conn, alert_id)
    if alert.get('resolved_at'):
        raise ValueError('告警已恢复，不能确认')
    current = alert.get('workflow_status') or 'open'
    now = _now()
    conn.execute(
        '''
        UPDATE alert_events
        SET workflow_status = 'acknowledged', ack_by = ?, ack_at = ?,
            note = CASE WHEN ? = '' THEN note ELSE ? END, updated_at = ?
        WHERE id = ?
        ''',
        (actor, now, note, note, now, alert_id),
    )
    _insert_activity(
        conn, alert_id, 'acknowledged', actor, current, 'acknowledged', note,
    )
    conn.commit()
    return get_alert(conn, alert_id)


def assign(conn, alert_id, assignee, actor, note=''):
    alert = get_alert(conn, alert_id)
    if not str(assignee or '').strip():
        raise ValueError('处理人不能为空')
    now = _now()
    conn.execute(
        '''
        UPDATE alert_events SET assignee = ?, updated_at = ? WHERE id = ?
        ''',
        (str(assignee).strip(), now, alert_id),
    )
    _insert_activity(
        conn, alert_id, 'assigned', actor,
        alert.get('workflow_status') or 'open',
        alert.get('workflow_status') or 'open',
        note or f'指派给 {assignee}',
    )
    conn.commit()
    return get_alert(conn, alert_id)


def resolve(conn, alert_id, actor, note='', resolve_type='manual'):
    alert = get_alert(conn, alert_id)
    if alert.get('resolved_at'):
        raise ValueError('告警已恢复')
    now = _now()
    conn.execute(
        '''
        UPDATE alert_events
        SET workflow_status = 'resolved', resolved_at = ?, resolve_type = ?,
            note = CASE WHEN ? = '' THEN note ELSE ? END, updated_at = ?
        WHERE id = ?
        ''',
        (now, resolve_type, note, note, now, alert_id),
    )
    _insert_activity(
        conn, alert_id, 'resolved', actor,
        alert.get('workflow_status') or 'open', 'resolved', note,
    )
    conn.commit()
    return get_alert(conn, alert_id)


MAX_NOTE_LENGTH = 2000


def update_note(conn, alert_id, note, actor):
    """更新告警备注，并追加一条处理流水；空备注表示清空。"""
    alert = get_alert(conn, alert_id)
    text = str(note or '').strip()
    if len(text) > MAX_NOTE_LENGTH:
        raise ValueError(f'备注最多 {MAX_NOTE_LENGTH} 字')
    now = _now()
    conn.execute(
        'UPDATE alert_events SET note = ?, updated_at = ? WHERE id = ?',
        (text, now, alert_id),
    )
    _insert_activity(
        conn, alert_id, 'noted', actor,
        alert.get('workflow_status') or 'open',
        alert.get('workflow_status') or 'open',
        text or '清空备注',
    )
    conn.commit()
    return get_alert(conn, alert_id)


def _batch_ids(alert_ids):
    if not isinstance(alert_ids, (list, tuple)):
        raise ValueError('alert_ids 必须是数组。')
    normalized = []
    for raw in alert_ids:
        value = str(raw or '').strip()
        if value and value not in normalized:
            normalized.append(value)
    if not normalized:
        raise ValueError('请至少选择一条告警。')
    if len(normalized) > BATCH_LIMIT:
        raise ValueError(f'单次最多处理 {BATCH_LIMIT} 条告警。')
    return normalized


def _batch_alert_row(conn, alert_id):
    row = conn.execute(
        'SELECT id, title, workflow_status, resolved_at FROM alert_events WHERE id = ?',
        (alert_id,),
    ).fetchone()
    return dict(row) if row else None


def batch_acknowledge(conn, alert_ids, actor, status='acknowledged', note=''):
    status = str(status or 'acknowledged').strip().lower()
    if status not in BATCH_ACK_STATUSES:
        raise ValueError('批量确认状态仅支持 acknowledged 或 investigating。')
    ids = _batch_ids(alert_ids)
    now = _now()
    updated = 0
    skipped = 0
    for alert_id in ids:
        alert = _batch_alert_row(conn, alert_id)
        if alert is None or alert.get('resolved_at'):
            skipped += 1
            continue
        current = alert.get('workflow_status') or 'open'
        conn.execute(
            '''
            UPDATE alert_events
            SET workflow_status = ?, ack_by = ?, ack_at = COALESCE(ack_at, ?),
                note = CASE WHEN ? = '' THEN note ELSE ? END, updated_at = ?
            WHERE id = ?
            ''',
            (status, actor, now, note, note, now, alert_id),
        )
        _insert_activity(
            conn, alert_id, status, actor, current, status, note,
        )
        updated += 1
    conn.commit()
    return {'updated_count': updated, 'skipped_count': skipped}


def batch_assign(conn, alert_ids, assignee, actor, note=''):
    assignee = str(assignee or '').strip()
    if not assignee:
        raise ValueError('处理人不能为空')
    ids = _batch_ids(alert_ids)
    now = _now()
    updated = 0
    skipped = 0
    for alert_id in ids:
        alert = _batch_alert_row(conn, alert_id)
        if alert is None:
            skipped += 1
            continue
        current = alert.get('workflow_status') or 'open'
        conn.execute(
            'UPDATE alert_events SET assignee = ?, updated_at = ? WHERE id = ?',
            (assignee, now, alert_id),
        )
        _insert_activity(
            conn, alert_id, 'assigned', actor, current, current,
            note or f'指派给 {assignee}',
        )
        updated += 1
    conn.commit()
    return {'updated_count': updated, 'skipped_count': skipped}