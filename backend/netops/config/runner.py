"""配置备份执行入口：Web 手动触发只入队，worker 统一领取执行。

``config_backup_runs.status`` 增加 ``queued`` 与 ``cancelled`` 两种页面状态：
- Web 触发时写入 ``queued``，立即返回 run_id，不在请求进程里跑备份；
- ``netops_worker`` 每轮原子领取一条排队记录，执行前改为 ``running``；
- worker 重启时把其他 worker 遗留的 ``running`` 记录收敛为 ``failed``，
  避免页面长期显示运行中；排队/执行超时同样收敛为 ``failed``。
"""
from __future__ import annotations

import asyncio
import logging
import os
import socket
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

logger = logging.getLogger('netops.config')

QUEUE_TIMEOUT_ENV = 'NETOPS_BACKUP_QUEUE_TIMEOUT_SECONDS'
RUN_TIMEOUT_ENV = 'NETOPS_BACKUP_RUN_TIMEOUT_SECONDS'
DEFAULT_QUEUE_TIMEOUT = 3600
DEFAULT_RUN_TIMEOUT = 21600

CLAIM_SQL = '''
UPDATE config_backup_runs
SET status = 'running', started_at = ?, heartbeat_at = ?, worker_id = ?
WHERE id = (
    SELECT id FROM config_backup_runs
    WHERE status = 'queued'
    ORDER BY queued_at ASC, created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
RETURNING id, policy_id, author, trigger
'''


def new_run_id():
    return f'run-{uuid.uuid4().hex[:12]}'


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_time(value):
    try:
        parsed = datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _timeout_seconds(name, default):
    try:
        return max(60, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def worker_id():
    configured = str(os.getenv('NETOPS_WORKER_ID') or '').strip()
    if configured:
        return configured
    return f'{socket.gethostname()}-{os.getpid()}'


def enqueue_backup_run(run_id, policy_id=None, author='web', trigger='manual'):
    """写入一条排队记录；实际执行由 worker 领取。"""
    now = _now()
    with engine_connection() as conn:
        conn.execute(
            '''INSERT INTO config_backup_runs
               (id, trigger, author, status, started_at, finished_at,
                total_devices, success_count, failed_count, skipped_count,
                policy_id, policy_snapshot, error_message, created_at,
                queued_at, heartbeat_at, worker_id,
                cancel_requested, cancel_requested_by, cancel_requested_at)
               VALUES (?, ?, ?, 'queued', '', '', 0, 0, 0, 0, ?, '', '', ?,
                       ?, '', '', 0, '', '')''',
            (
                run_id, trigger, author, policy_id or '', now, now,
            ),
        )
        conn.commit()
    return {'status': 'queued', 'run_id': run_id, 'policy_id': policy_id or ''}


def cancel_backup_run(conn, run_id, actor=''):
    """排队中的备份立即取消；运行中的只登记取消请求，执行结束后收敛。"""
    row = conn.execute(
        'SELECT status FROM config_backup_runs WHERE id = ?', (run_id,),
    ).fetchone()
    if not row:
        raise LookupError('备份运行记录不存在')
    status = str(row['status'] or '')
    now = _now()
    if status == 'queued':
        conn.execute(
            '''UPDATE config_backup_runs
               SET status = 'cancelled', finished_at = ?,
                   error_message = '排队中已取消',
                   cancel_requested = 1, cancel_requested_by = ?,
                   cancel_requested_at = ?
               WHERE id = ? AND status = 'queued' ''',
            (now, actor, now, run_id),
        )
        conn.commit()
        return {'success': True, 'status': 'cancelled', 'run_id': run_id}
    if status == 'running':
        conn.execute(
            '''UPDATE config_backup_runs
               SET cancel_requested = 1, cancel_requested_by = ?,
                   cancel_requested_at = ?
               WHERE id = ? AND status = 'running' ''',
            (actor, now, run_id),
        )
        conn.commit()
        return {'success': True, 'status': 'cancelling', 'run_id': run_id}
    raise ValueError('备份已结束，无法取消')


def claim_next_run(conn, current_worker=''):
    """原子领取一条排队记录；没有可领取记录时返回 None。"""
    now = _now()
    row = conn.execute(
        CLAIM_SQL, (now, now, current_worker or worker_id()),
    ).fetchone()
    conn.commit()
    return dict(row) if row else None


def _mark_timeout(conn, run_id, message, now):
    conn.execute(
        '''UPDATE config_backup_runs
           SET status = 'failed', finished_at = ?, error_message = ?
           WHERE id = ? AND status IN ('queued', 'running')''',
        (now, message, run_id),
    )


def recover_stale_runs(conn, now=None, current_worker=''):
    """把排队/执行超时的记录收敛为 failed，返回处理条数。"""
    now_dt = now or datetime.now(timezone.utc)
    now_text = now_dt.replace(microsecond=0).isoformat()
    rows = conn.execute(
        '''SELECT id, status, queued_at, started_at, heartbeat_at, worker_id
           FROM config_backup_runs WHERE status IN ('queued', 'running')''',
    ).fetchall()
    queue_timeout = _timeout_seconds(QUEUE_TIMEOUT_ENV, DEFAULT_QUEUE_TIMEOUT)
    run_timeout = _timeout_seconds(RUN_TIMEOUT_ENV, DEFAULT_RUN_TIMEOUT)
    recovered = 0
    for raw in rows:
        row = dict(raw)
        status = str(row.get('status') or '')
        if status == 'running' and current_worker and row.get('worker_id') == current_worker:
            continue
        reference = row.get('queued_at') if status == 'queued' else (
            row.get('heartbeat_at') or row.get('started_at')
        )
        parsed = _parse_time(reference)
        if parsed is None:
            continue
        timeout = queue_timeout if status == 'queued' else run_timeout
        if (now_dt - parsed).total_seconds() <= timeout:
            continue
        message = (
            '排队超时：未在限定时间内开始执行'
            if status == 'queued'
            else '执行超时：worker 未在限定时间内完成'
        )
        _mark_timeout(conn, row['id'], message, now_text)
        recovered += 1
    if recovered:
        conn.commit()
    return recovered


def recover_orphaned_runs(conn, current_worker='', now=None):
    """worker 启动时收敛其他 worker 遗留的 running 记录。"""
    rows = conn.execute(
        '''SELECT id FROM config_backup_runs
           WHERE status = 'running' AND worker_id <> ?''',
        (current_worker or worker_id(),),
    ).fetchall()
    now_text = (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
    recovered = 0
    for raw in rows:
        row = dict(raw)
        _mark_timeout(conn, row['id'], 'worker 重启，执行中断', now_text)
        recovered += 1
    if recovered:
        conn.commit()
    return recovered


def finalize_run(conn, run_id):
    """执行结束后处理取消请求或引擎未落最终状态的情况。"""
    row = conn.execute(
        'SELECT status, cancel_requested FROM config_backup_runs WHERE id = ?',
        (run_id,),
    ).fetchone()
    if not row:
        return None
    item = dict(row)
    status = str(item.get('status') or '')
    now = _now()
    if status in ('queued', 'running'):
        _mark_timeout(
            conn, run_id,
            '引擎未写入最终状态，备份可能被中断，请查看设备结果后重试。', now,
        )
    elif int(item.get('cancel_requested') or 0) and status in ('completed', 'partial'):
        conn.execute(
            '''UPDATE config_backup_runs
               SET status = 'cancelled',
                   error_message = '已按请求取消；已完成的设备结果保留。'
               WHERE id = ?''',
            (run_id,),
        )
    conn.commit()
    return status


def run_backup(run_id, policy_id=None, author='web'):
    """在当前进程执行一次配置备份；只由 worker 调用。"""
    from netops.core.db import ensure_engine_environment

    ensure_engine_environment()
    from netops.engine.config_backup_runner import run_scheduled_backup

    asyncio.run(run_scheduled_backup(
        run_id=run_id, policy_id=policy_id, author=author,
    ))


def mark_run_failed(run_id, policy_id=None, author='web', error='', trigger='manual'):
    """引擎在写入运行记录前就失败时补一条 failed，避免前端一直等不到任务。"""
    now = _now()
    with engine_connection() as conn:
        existing = conn.execute(
            'SELECT status FROM config_backup_runs WHERE id = ?', (run_id,),
        ).fetchone()
        if existing:
            if existing['status'] not in ('queued', 'running'):
                return False
            conn.execute(
                '''UPDATE config_backup_runs
                   SET status = 'failed', finished_at = ?, error_message = ?
                   WHERE id = ?''',
                (now, str(error)[:500], run_id),
            )
            conn.commit()
            return True
        conn.execute(
            '''INSERT INTO config_backup_runs
               (id, trigger, author, status, started_at, finished_at,
                total_devices, success_count, failed_count, skipped_count,
                policy_id, policy_snapshot, error_message, created_at)
               VALUES (?, ?, ?, 'failed', ?, ?, 0, 0, 0, 0, ?, '', ?, ?)''',
            (run_id, trigger, author, now, now, policy_id or '', str(error)[:500], now),
        )
        conn.commit()
    return True


def process_queue_once(current_worker='', limit=2):
    """worker 单轮：先收敛超时记录，再按顺序领取并执行排队备份。"""
    current_worker = current_worker or worker_id()
    with engine_connection() as conn:
        recover_stale_runs(conn, current_worker=current_worker)
    processed = 0
    for _ in range(max(1, int(limit or 1))):
        with engine_connection() as conn:
            row = claim_next_run(conn, current_worker)
        if not row:
            break
        run_id = row['id']
        try:
            run_backup(
                run_id,
                policy_id=row.get('policy_id') or None,
                author=row.get('author') or 'web',
            )
        except Exception as exc:  # noqa: BLE001 - 单条失败继续下一条
            logger.exception('配置备份执行失败 run=%s', run_id)
            try:
                mark_run_failed(
                    run_id,
                    policy_id=row.get('policy_id') or None,
                    author=row.get('author') or 'web',
                    error=exc,
                    trigger=row.get('trigger') or 'manual',
                )
            except Exception:  # noqa: BLE001 - 补记录失败不阻塞队列
                logger.exception('配置备份失败记录写入失败 run=%s', run_id)
        finally:
            with engine_connection() as conn:
                finalize_run(conn, run_id)
        processed += 1
    return processed
