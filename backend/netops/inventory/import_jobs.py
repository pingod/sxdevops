"""设备批量导入的后台任务。

上传内容只保存在处理进程内存中：进程重启后无法续跑，由调度器把超时
的 `queued/running` 任务标记为失败并要求重新上传。
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone

from netops.core.db import engine_connection

from .device_import import apply_import, prepare_import
from .device_tools import parse_device_import_file

ASYNC_MAX_BYTES = 25 * 1024 * 1024
ASYNC_MAX_ROWS = 20000
MAX_STORED_ITEMS = 2000
MAX_STORED_ERRORS = 2000
JOB_COLUMNS = (
    'id, status, filename, total, created_count, updated_count, skipped_count, '
    'failed_count, on_duplicate, dry_run, errors_json, items_json, created_by, '
    'created_at, started_at, finished_at, message'
)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _timeout_seconds(name, default):
    try:
        return max(30, int(os.environ.get(name) or default))
    except (TypeError, ValueError):
        return default


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _json_list(value, limit):
    try:
        data = json.loads(value or '[]')
    except (TypeError, ValueError):
        return []
    return data[:limit] if isinstance(data, list) else []


def _payload(row):
    data = row if isinstance(row, dict) else dict(row)
    return {
        'id': str(data.get('id') or ''),
        'status': str(data.get('status') or ''),
        'filename': str(data.get('filename') or ''),
        'total': int(data.get('total') or 0),
        'created': int(data.get('created_count') or 0),
        'updated': int(data.get('updated_count') or 0),
        'skipped': int(data.get('skipped_count') or 0),
        'failed': int(data.get('failed_count') or 0),
        'on_duplicate': str(data.get('on_duplicate') or 'skip'),
        'dry_run': bool(data.get('dry_run')),
        'errors': _json_list(data.get('errors_json'), MAX_STORED_ERRORS),
        'items': _json_list(data.get('items_json'), MAX_STORED_ITEMS),
        'created_by': str(data.get('created_by') or ''),
        'created_at': str(data.get('created_at') or ''),
        'started_at': str(data.get('started_at') or ''),
        'finished_at': str(data.get('finished_at') or ''),
        'message': str(data.get('message') or ''),
    }


def get_import_job(job_id, conn=None):
    if conn is None:
        with engine_connection() as owned:
            return get_import_job(job_id, owned)
    row = conn.execute(
        f'SELECT {JOB_COLUMNS} FROM netops_device_import_jobs WHERE id = ?',
        (str(job_id),),
    ).fetchone()
    return _payload(row) if row else None


def list_import_jobs(limit=20, conn=None):
    if conn is None:
        with engine_connection() as owned:
            return list_import_jobs(limit, owned)
    rows = conn.execute(
        f'SELECT {JOB_COLUMNS} FROM netops_device_import_jobs '
        'ORDER BY created_at DESC LIMIT ?',
        (max(1, min(int(limit or 20), 100)),),
    ).fetchall()
    return {'items': [_payload(row) for row in rows]}


def create_import_job(content, filename, *, on_duplicate='skip', dry_run=False,
                      user=None, conn=None):
    if not content:
        raise ValueError('请上传 CSV/Excel 文件或提供 content 字段。')
    if len(content) > ASYNC_MAX_BYTES:
        raise ValueError('后台导入文件超过 25 MB 限制。')
    job_id = f'imp-{uuid.uuid4().hex[:16]}'
    now = _now()
    username = str((user or {}).get('username') or '')
    if conn is None:
        with engine_connection() as owned:
            return create_import_job(
                content, filename, on_duplicate=on_duplicate, dry_run=dry_run,
                user=user, conn=owned,
            )
    conn.execute(
        '''INSERT INTO netops_device_import_jobs
               (id, status, filename, on_duplicate, dry_run, created_by, created_at)
           VALUES (?, 'queued', ?, ?, ?, ?, ?)''',
        (job_id, str(filename or ''), str(on_duplicate or 'skip'),
         1 if dry_run else 0, username, now),
    )
    conn.commit()
    thread = threading.Thread(
        target=run_import_job,
        args=(job_id, content, filename, on_duplicate, dry_run),
        daemon=True,
        name=f'netops-device-import-{job_id}',
    )
    thread.start()
    return get_import_job(job_id, conn)


def run_import_job(job_id, content, filename, on_duplicate='skip', dry_run=False):
    started = _now()
    with engine_connection() as conn:
        conn.execute(
            "UPDATE netops_device_import_jobs SET status = 'running', started_at = ? "
            "WHERE id = ? AND status = 'queued'",
            (started, job_id),
        )
        conn.commit()
    try:
        records, errors = parse_device_import_file(
            content, filename, max_rows=ASYNC_MAX_ROWS, max_bytes=ASYNC_MAX_BYTES,
        )
        actions, errors = prepare_import(records, errors, on_duplicate=on_duplicate)
        result = apply_import(actions, errors, dry_run=dry_run)
        processed_rows = {action['row'] for action in actions}
        processed_rows |= {error.get('row') for error in result['errors'] if error.get('row')}
        failed_rows = len({error.get('row') for error in result['errors'] if error.get('row')})
        _finish_job(
            job_id,
            status='completed',
            total=len(processed_rows),
            created=result['created'],
            updated=result['updated'],
            skipped=result['skipped'],
            failed=failed_rows,
            errors=result['errors'],
            items=result['items'],
            message='',
        )
    except Exception as exc:  # noqa: BLE001 - 任务失败写入状态
        _finish_job(
            job_id,
            status='failed',
            message=str(exc)[:500] or '导入任务执行失败',
        )


def _finish_job(job_id, *, status, total=0, created=0, updated=0, skipped=0,
                failed=0, errors=None, items=None, message=''):
    with engine_connection() as conn:
        conn.execute(
            '''UPDATE netops_device_import_jobs
                   SET status = ?, total = ?, created_count = ?, updated_count = ?,
                       skipped_count = ?, failed_count = ?, errors_json = ?,
                       items_json = ?, message = ?, finished_at = ?
               WHERE id = ?''',
            (
                status, int(total), int(created), int(updated), int(skipped),
                int(failed),
                json.dumps((errors or [])[:MAX_STORED_ERRORS], ensure_ascii=False),
                json.dumps((items or [])[:MAX_STORED_ITEMS], ensure_ascii=False),
                str(message or ''), _now(), job_id,
            ),
        )
        conn.commit()


def recover_stale_import_jobs(conn, now=None, *, queued_timeout=None, run_timeout=None):
    now = now or datetime.now(timezone.utc)
    queued_timeout = queued_timeout or _timeout_seconds('NETOPS_IMPORT_QUEUED_TIMEOUT', 600)
    run_timeout = run_timeout or _timeout_seconds('NETOPS_IMPORT_RUN_TIMEOUT', 3600)
    rows = conn.execute(
        'SELECT id, status, created_at, started_at FROM netops_device_import_jobs '
        "WHERE status IN ('queued', 'running')",
    ).fetchall()
    recovered = 0
    for raw in rows:
        row = raw if isinstance(raw, dict) else dict(raw)
        status = str(row.get('status') or '')
        reference = _parse_time(row.get('started_at') if status == 'running' else row.get('created_at'))
        if not reference:
            continue
        limit = run_timeout if status == 'running' else queued_timeout
        if now - reference < timedelta(seconds=limit):
            continue
        message = (
            '导入任务执行超时，处理进程可能已重启，设备写入状态未知，请重新上传并核对。'
            if status == 'running'
            else '导入任务排队超时，处理进程可能已重启，请重新上传。'
        )
        conn.execute(
            "UPDATE netops_device_import_jobs SET status = 'failed', message = ?, "
            'finished_at = ? WHERE id = ?',
            (message, _now(), row.get('id')),
        )
        recovered += 1
    if recovered:
        conn.commit()
    return recovered


def recover_stale_jobs():
    with engine_connection() as conn:
        return recover_stale_import_jobs(conn)
