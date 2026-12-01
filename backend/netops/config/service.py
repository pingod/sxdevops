"""配置快照与备份运行的查询层（Wave 1 配置管理）。"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

SNAPSHOT_LIST_SQL = '''
    SELECT cs.*, d.ip_address
    FROM config_snapshots cs
    LEFT JOIN devices d ON d.id = cs.device_id
'''

RUN_LIST_SQL = '''
    SELECT r.id, r.trigger, r.author, r.status, r.started_at, r.finished_at,
           r.total_devices, r.success_count, r.failed_count, r.skipped_count,
           r.error_message, r.policy_id, r.policy_snapshot, r.queued_at,
           r.worker_id, r.cancel_requested, r.cancel_requested_by,
           r.cancel_requested_at
    FROM config_backup_runs r
'''


def _row_dict(row):
    return dict(row) if row is not None else None


def _snapshot_where(params):
    clauses = []
    values = []
    device_id = str(params.get('device_id') or '').strip()
    hostname = str(params.get('hostname') or '').strip()
    ip_address = str(params.get('ip_address') or '').strip()
    config_type = str(params.get('config_type') or '').strip()
    query = str(params.get('q') or params.get('search') or '').strip()
    if device_id:
        clauses.append('cs.device_id = ?')
        values.append(device_id)
    if config_type and config_type.lower() != 'all':
        clauses.append('cs.config_type = ?')
        values.append(config_type.lower())
    if hostname:
        clauses.append('LOWER(cs.hostname) LIKE ?')
        values.append(f'%{hostname.lower()}%')
    if ip_address:
        clauses.append("LOWER(COALESCE(d.ip_address, '')) LIKE ?")
        values.append(f'%{ip_address.lower()}%')
    if query:
        fuzzy = f'%{query.lower()}%'
        clauses.append('(LOWER(cs.hostname) LIKE ? OR LOWER(COALESCE(d.ip_address, \'\')) LIKE ?)')
        values.extend([fuzzy, fuzzy])
    return clauses, values


def list_snapshots(conn, params, limit, offset):
    clauses, values = _snapshot_where(params)
    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    total = conn.execute(
        'SELECT COUNT(*) AS c FROM config_snapshots cs '
        'LEFT JOIN devices d ON d.id = cs.device_id' + where_sql,
        tuple(values),
    ).fetchone()['c']
    rows = conn.execute(
        SNAPSHOT_LIST_SQL + where_sql +
        ' ORDER BY cs.timestamp DESC LIMIT ? OFFSET ?',
        tuple([*values, limit, offset]),
    ).fetchall()
    return [_row_dict(row) for row in rows], int(total or 0)


def get_snapshot(conn, snapshot_id):
    row = conn.execute(
        'SELECT cs.*, d.ip_address FROM config_snapshots cs '
        'LEFT JOIN devices d ON d.id = cs.device_id WHERE cs.id = ?',
        (snapshot_id,),
    ).fetchone()
    return _row_dict(row)


def latest_snapshots(conn, limit=20):
    rows = conn.execute(
        SNAPSHOT_LIST_SQL + ' ORDER BY cs.timestamp DESC LIMIT ?', (limit,)
    ).fetchall()
    return [_row_dict(row) for row in rows]


def snapshot_content(row):
    from netops.engine.services.config_snapshot_storage import read_snapshot_content

    return read_snapshot_content(row, strict_storage_errors=True)


def delete_snapshot(conn, snapshot_id):
    from netops.engine.services.config_snapshot_storage import delete_snapshot_object

    row = get_snapshot(conn, snapshot_id)
    if not row:
        return False
    try:
        delete_snapshot_object(row)
    except Exception:  # noqa: BLE001 - 对象已缺失时仍删除元数据
        logger.warning('config snapshot object delete failed: %s', snapshot_id, exc_info=True)
    conn.execute('DELETE FROM config_snapshots WHERE id = ?', (snapshot_id,))
    conn.commit()
    return True


def _run_where(params):
    clauses = []
    values = []
    device_id = str(params.get('device_id') or '').strip()
    status = str(params.get('status') or '').strip()
    policy_id = str(params.get('policy_id') or '').strip()
    start_date = str(params.get('start_date') or params.get('date') or '').strip()
    end_date = str(params.get('end_date') or params.get('date') or '').strip()
    if device_id:
        clauses.append(
            'EXISTS (SELECT 1 FROM config_backup_run_devices rd '
            'WHERE rd.run_id = r.id AND rd.device_id = ?)'
        )
        values.append(device_id)
    if status:
        clauses.append('r.status = ?')
        values.append(status)
    if policy_id:
        clauses.append('r.policy_id = ?')
        values.append(policy_id)
    if start_date:
        clauses.append('SUBSTR(r.started_at, 1, 10) >= ?')
        values.append(start_date)
    if end_date:
        clauses.append('SUBSTR(r.started_at, 1, 10) <= ?')
        values.append(end_date)
    return clauses, values


def list_runs(conn, params, limit, offset):
    clauses, values = _run_where(params)
    where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ''
    total = conn.execute(
        f'SELECT COUNT(*) AS c FROM config_backup_runs r{where_sql}',
        tuple(values),
    ).fetchone()['c']
    rows = conn.execute(
        RUN_LIST_SQL + where_sql
        + " ORDER BY COALESCE(NULLIF(r.started_at, ''), r.queued_at, r.created_at) DESC"
        + ' LIMIT ? OFFSET ?',
        tuple([*values, limit, offset]),
    ).fetchall()
    return [_row_dict(row) for row in rows], int(total or 0)


def get_run(conn, run_id):
    row = conn.execute(
        RUN_LIST_SQL + ' WHERE r.id = ?', (run_id,)
    ).fetchone()
    if not row:
        return None
    run = _row_dict(row)
    devices = conn.execute(
        '''
        SELECT id, run_id, device_id, hostname, ip_address, platform, status,
               reason, detail, snapshot_id, started_at, finished_at, duration_ms
        FROM config_backup_run_devices
        WHERE run_id = ?
        ORDER BY hostname, ip_address
        ''',
        (run_id,),
    ).fetchall()
    run['devices'] = [dict(item) for item in devices]
    return run