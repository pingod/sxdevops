"""Wave 2 配置漂移检测。

扫描在后台线程执行：每个有快照的设备取当前配置与基线（指定基线优先，
否则上一份快照）做归一化 diff，结果写入 ``config_drift_results``。
"""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

from .diff_service import compute_diff

logger = logging.getLogger('netops.config')

_scan_lock = threading.Lock()
_scan_state = {
    'running': False,
    'started_at': None,
    'finished_at': None,
    'error': '',
}


def scan_state():
    with _scan_lock:
        return dict(_scan_state)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _read_content(snapshot):
    from netops.engine.services.config_snapshot_storage import read_snapshot_content

    return read_snapshot_content(snapshot)


def _scan_device(conn, device, now_iso):
    device_id = device['device_id']
    previous = conn.execute(
        '''
        SELECT drift_status FROM config_drift_results
        WHERE device_id = ? ORDER BY checked_at DESC LIMIT 1
        ''',
        (device_id,),
    ).fetchone()
    previous_status = (previous['drift_status'] if previous else '') or ''
    snaps = conn.execute(
        '''
        SELECT * FROM config_snapshots
        WHERE device_id = ?
        ORDER BY "timestamp" DESC LIMIT 2
        ''',
        (device_id,),
    ).fetchall()
    if not snaps:
        return None
    current_snap = dict(snaps[0])
    designated = conn.execute(
        '''
        SELECT cs.* FROM config_baselines cb
        JOIN config_snapshots cs ON cs.id = cb.snapshot_id
        WHERE cb.device_id = ? AND cb.config_type = 'running'
        ''',
        (device_id,),
    ).fetchone()
    if designated:
        baseline_snap = dict(designated)
        baseline_source = 'designated'
    elif len(snaps) >= 2:
        baseline_snap = dict(snaps[1])
        baseline_source = 'previous'
    else:
        conn.execute(
            '''
            INSERT INTO config_drift_results
            (id, device_id, hostname, baseline_snapshot_id, current_snapshot_id,
             drift_status, added_lines, removed_lines, changed_lines,
             diff_summary, checked_at, baseline_source, diff_mode)
            VALUES (?, ?, ?, NULL, ?, 'no_baseline', 0, 0, 0, '', ?, 'none', 'normalized')
            ''',
            (
                f'drift-{uuid.uuid4().hex[:12]}', device_id,
                device['hostname'] or '', current_snap['id'], now_iso,
            ),
        )
        return None
    current_content = _read_content(current_snap)
    baseline_content = _read_content(baseline_snap)
    if not current_content or not baseline_content:
        drift_status = 'error'
        added = removed = changed = 0
    else:
        result = compute_diff(
            baseline_content, current_content, normalize=True,
        )
        added = result['added']
        removed = result['removed']
        changed = result['changed']
        drift_status = 'drifted' if result['has_drift'] else 'compliant'
    conn.execute(
        '''
        INSERT INTO config_drift_results
        (id, device_id, hostname, baseline_snapshot_id, current_snapshot_id,
         drift_status, added_lines, removed_lines, changed_lines,
         diff_summary, checked_at, baseline_source, diff_mode)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, 'normalized')
        ''',
        (
            f'drift-{uuid.uuid4().hex[:12]}', device_id,
            device['hostname'] or '', baseline_snap['id'],
            current_snap['id'], drift_status, added, removed, changed,
            now_iso, baseline_source,
        ),
    )
    event_type = ''
    if drift_status == 'drifted' and previous_status != 'drifted':
        event_type = 'drifted'
    elif drift_status == 'compliant' and previous_status == 'drifted':
        event_type = 'recovered'
    if not event_type:
        return None
    return {
        'event_type': event_type,
        'device_id': device_id,
        'hostname': device.get('hostname') or '',
        'ip_address': device.get('ip_address') or '',
        'added_lines': added,
        'removed_lines': removed,
        'changed_lines': changed,
        'baseline_source': baseline_source,
        'checked_at': now_iso,
    }


def _scan_once():
    from netops.core.db import engine_connection

    try:
        with engine_connection() as conn:
            devices = conn.execute(
                '''
                SELECT DISTINCT cs.device_id, cs.hostname, d.ip_address,
                       d.platform, d.status
                FROM config_snapshots cs
                LEFT JOIN devices d ON d.id = cs.device_id
                WHERE cs.device_id IS NOT NULL AND cs.device_id <> ''
                '''
            ).fetchall()
            now_iso = _now()
            events = []
            for device in devices:
                try:
                    event = _scan_device(conn, device, now_iso)
                    if event:
                        events.append(event)
                except Exception:  # noqa: BLE001 - 单设备失败不阻塞整轮扫描
                    logger.exception(
                        '配置漂移扫描失败: device=%s', device.get('device_id'),
                    )
            conn.commit()
            if events:
                from . import drift_notifications

                for event in events:
                    try:
                        drift_notifications.notify_event(conn, event)
                    except Exception:  # noqa: BLE001 - 通知失败不阻塞扫描结果
                        logger.exception(
                            '配置漂移通知失败: device=%s', event.get('device_id'),
                        )
    except Exception as exc:  # noqa: BLE001 - 后台扫描失败只记录
        logger.exception('配置漂移扫描失败')
        with _scan_lock:
            _scan_state['error'] = str(exc)[:500]
    finally:
        with _scan_lock:
            _scan_state['running'] = False
            _scan_state['finished_at'] = _now()


def start_scan():
    with _scan_lock:
        if _scan_state['running']:
            return False
        _scan_state.update({
            'running': True,
            'started_at': _now(),
            'finished_at': None,
            'error': '',
        })
    threading.Thread(
        target=_scan_once, daemon=True, name='netops-config-drift',
    ).start()
    return True


def latest_results(conn):
    rows = conn.execute(
        '''
        SELECT DISTINCT ON (r.device_id)
               r.device_id, r.hostname, r.drift_status, r.added_lines,
               r.removed_lines, r.changed_lines, r.checked_at,
               r.baseline_snapshot_id, r.current_snapshot_id,
               r.baseline_source, r.diff_mode,
               d.ip_address, d.platform, d.status AS device_status
        FROM config_drift_results r
        LEFT JOIN devices d ON d.id = r.device_id
        ORDER BY r.device_id, r.checked_at DESC
        '''
    ).fetchall()
    items = [dict(row) for row in rows]
    items.sort(key=lambda item: item.get('checked_at') or '', reverse=True)
    return items


def scan(conn, force=False):
    cached = latest_results(conn)
    needs_refresh = bool(force)
    if not needs_refresh:
        if not cached:
            needs_refresh = True
        else:
            latest = max(
                (
                    datetime.fromisoformat(str(item['checked_at']).replace('Z', '+00:00'))
                    for item in cached
                    if item.get('checked_at')
                ),
                default=None,
            )
            if latest is None:
                needs_refresh = True
            else:
                if latest.tzinfo is None:
                    latest = latest.replace(tzinfo=timezone.utc)
                needs_refresh = (
                    datetime.now(timezone.utc) - latest
                ).total_seconds() > 600
    scan_started = start_scan() if needs_refresh else False
    state = scan_state()
    items = [
        {
            'device_id': item.get('device_id'),
            'hostname': item.get('hostname') or '',
            'ip_address': item.get('ip_address') or '',
            'platform': item.get('platform') or '',
            'device_status': item.get('device_status') or '',
            'drift_status': item.get('drift_status') or 'unknown',
            'added_lines': item.get('added_lines') or 0,
            'removed_lines': item.get('removed_lines') or 0,
            'changed_lines': item.get('changed_lines') or 0,
            'last_checked': item.get('checked_at'),
            'baseline_snapshot_id': item.get('baseline_snapshot_id'),
            'current_snapshot_id': item.get('current_snapshot_id'),
            'baseline_source': item.get('baseline_source') or 'previous',
            'diff_mode': item.get('diff_mode') or 'normalized',
        }
        for item in cached
    ]
    return {
        'total': len(items),
        'drifted': sum(1 for item in items if item['drift_status'] == 'drifted'),
        'compliant': sum(1 for item in items if item['drift_status'] == 'compliant'),
        'no_baseline': sum(1 for item in items if item['drift_status'] == 'no_baseline'),
        'items': items,
        'scan_in_progress': state['running'],
        'scan_started': scan_started,
        'last_scan_started_at': state['started_at'],
        'last_scan_finished_at': state['finished_at'],
        'scan_error': state.get('error') or '',
    }


def device_diff(conn, device_id, baseline_id=None, current_id=None, mode='normalized'):
    if mode not in {'raw', 'normalized'}:
        raise ValueError('mode 只能是 raw 或 normalized')
    if not baseline_id or not current_id:
        snaps = conn.execute(
            '''
            SELECT * FROM config_snapshots
            WHERE device_id = ? ORDER BY "timestamp" DESC LIMIT 2
            ''',
            (device_id,),
        ).fetchall()
        if not snaps:
            raise LookupError('该设备没有配置快照')
        current_snap = dict(snaps[0])
        designated = conn.execute(
            '''
            SELECT cs.* FROM config_baselines cb
            JOIN config_snapshots cs ON cs.id = cb.snapshot_id
            WHERE cb.device_id = ? AND cb.config_type = 'running'
            ''',
            (device_id,),
        ).fetchone()
        if designated:
            baseline_snap = dict(designated)
            baseline_source = 'designated'
        elif len(snaps) >= 2:
            baseline_snap = dict(snaps[1])
            baseline_source = 'previous'
        else:
            raise LookupError('没有指定基线，且仅存在一份快照')
    else:
        baseline_row = conn.execute(
            'SELECT * FROM config_snapshots WHERE id = ?', (baseline_id,),
        ).fetchone()
        current_row = conn.execute(
            'SELECT * FROM config_snapshots WHERE id = ?', (current_id,),
        ).fetchone()
        if not baseline_row or not current_row:
            raise LookupError('快照不存在')
        baseline_snap = dict(baseline_row)
        current_snap = dict(current_row)
        if (
            baseline_snap.get('device_id') != device_id
            or current_snap.get('device_id') != device_id
        ):
            raise ValueError('快照必须属于指定设备')
        baseline_source = 'explicit'
    result = compute_diff(
        _read_content(baseline_snap), _read_content(current_snap),
        normalize=mode == 'normalized',
    )
    return {
        'device_id': device_id,
        'hostname': current_snap.get('hostname', ''),
        'mode': mode,
        'baseline_source': baseline_source,
        'baseline': {
            'id': baseline_snap['id'],
            'timestamp': baseline_snap.get('timestamp', ''),
            'trigger': baseline_snap.get('trigger', ''),
        },
        'current': {
            'id': current_snap['id'],
            'timestamp': current_snap.get('timestamp', ''),
            'trigger': current_snap.get('trigger', ''),
        },
        **result,
    }


def device_snapshots(conn, device_id):
    rows = conn.execute(
        '''
        SELECT cs.id, cs.hostname, cs.vendor, cs."timestamp", cs.trigger,
               cs.author, cs.tag, cs.size, cs.integrity_status,
               cs.validation_status, cs.validation_message, cs.config_type,
               cs.collection_source, cs.collection_task_id, cs.change_ticket_id,
               cs.line_count,
               CASE WHEN cb.snapshot_id IS NOT NULL THEN 1 ELSE 0 END AS is_baseline
        FROM config_snapshots cs
        LEFT JOIN config_baselines cb
          ON cb.snapshot_id = cs.id
         AND cb.device_id = cs.device_id
         AND cb.config_type = 'running'
        WHERE cs.device_id = ?
        ORDER BY cs."timestamp" DESC
        ''',
        (device_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def set_baseline(conn, device_id, snapshot_id, description='', actor=''):
    snapshot = conn.execute(
        'SELECT id FROM config_snapshots WHERE id = ? AND device_id = ?',
        (snapshot_id, device_id),
    ).fetchone()
    if not snapshot:
        raise LookupError('该设备不存在此快照')
    conn.execute(
        '''
        INSERT INTO config_baselines
        (id, device_id, config_type, snapshot_id, description, set_by, set_at)
        VALUES (?, ?, 'running', ?, ?, ?, ?)
        ON CONFLICT(device_id, config_type) DO UPDATE SET
          snapshot_id = excluded.snapshot_id,
          description = excluded.description,
          set_by = excluded.set_by,
          set_at = excluded.set_at
        ''',
        (
            f'baseline-{uuid.uuid4().hex[:16]}', device_id, snapshot_id,
            str(description or '').strip(), actor, _now(),
        ),
    )
    conn.commit()
    return {'success': True, 'device_id': device_id, 'snapshot_id': snapshot_id}


def clear_baseline(conn, device_id):
    cursor = conn.execute(
        "DELETE FROM config_baselines WHERE device_id = ? AND config_type = 'running'",
        (device_id,),
    )
    conn.commit()
    return {'success': True, 'deleted': bool(getattr(cursor, 'rowcount', 0))}


def history(conn, device_id='', limit=100):
    sql = '''
        SELECT dr.*, d.ip_address, d.platform
        FROM config_drift_results dr
        LEFT JOIN devices d ON d.id = dr.device_id
    '''
    params = []
    if device_id:
        sql += ' WHERE dr.device_id = ?'
        params.append(device_id)
    sql += ' ORDER BY dr.checked_at DESC LIMIT ?'
    params.append(limit)
    rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]