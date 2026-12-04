"""凭据密码轮换的历史查询与定时计划判断。"""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from django.conf import settings

ROTATION_ROLES = ('normal', 'admin', 'enable')
ROTATION_PAGE_SIZE = 20
ROTATION_MAX_PAGE_SIZE = 100
ROTATION_QUEUED_TIMEOUT_ENV = 'NETOPS_ROTATION_QUEUED_TIMEOUT'
ROTATION_RUN_TIMEOUT_ENV = 'NETOPS_ROTATION_RUN_TIMEOUT'
DEFAULT_QUEUED_TIMEOUT = 600
DEFAULT_RUN_TIMEOUT = 3600

logger = logging.getLogger('netops.inventory.rotation')

_sweep_lock = threading.Lock()
_last_sweep_date = None


def _timeout_seconds(name, default):
    try:
        value = int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


def _parse_time(value):
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _job_row(row):
    return row if isinstance(row, dict) else dict(row)


def get_asset_rotation_status(conn, asset_id):
    """按物理资产返回其关联设备的密码轮换状态（只读）。

    对齐上游 ``GET /assets/{asset_id}/rotation-status``：资产不存在时抛
    ``LookupError``（404）；资产未关联设备时返回 ``rotation_status='none'``；
    其余字段按白名单投影，``takeover_error`` 截断到 500 字符。
    """
    key = str(asset_id or '').strip()
    asset = conn.execute(
        'SELECT id FROM physical_assets WHERE id = ?', (key,),
    ).fetchone()
    if not asset:
        raise LookupError('资产不存在。')
    row = conn.execute(
        """SELECT rotation_status, lifecycle_status, password_last_rotated,
                  takeover_error
             FROM devices
            WHERE asset_id = ?
            ORDER BY id
            LIMIT 1""",
        (key,),
    ).fetchone()
    if not row:
        return {
            'asset_id': key,
            'rotation_status': 'none',
            'lifecycle_status': '',
            'password_last_rotated': '',
            'takeover_error': '',
        }
    return {
        'asset_id': key,
        'rotation_status': str(row['rotation_status'] or '').strip(),
        'lifecycle_status': str(row['lifecycle_status'] or 'staging').strip(),
        'password_last_rotated': str(row['password_last_rotated'] or '').strip(),
        'takeover_error': str(row['takeover_error'] or '').strip()[:500],
    }


def list_rotation_jobs(conn, credential_id, *, page=1, page_size=ROTATION_PAGE_SIZE):
    page = max(int(page or 1), 1)
    page_size = min(max(int(page_size or ROTATION_PAGE_SIZE), 1), ROTATION_MAX_PAGE_SIZE)
    total_row = conn.execute(
        'SELECT COUNT(*) AS cnt FROM credential_password_sync_jobs WHERE credential_id = ?',
        (credential_id,),
    ).fetchone()
    total = int(total_row['cnt'] if total_row else 0)
    rows = conn.execute(
        """SELECT job_id, credential_id, actor_username, status,
                  central_commit_status, created_at, updated_at, central_committed_at
           FROM credential_password_sync_jobs
           WHERE credential_id = ?
           ORDER BY created_at DESC, job_id DESC
           LIMIT ? OFFSET ?""",
        (credential_id, page_size, (page - 1) * page_size),
    ).fetchall()
    jobs = []
    for row in rows:
        job = _job_row(row)
        counts = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN jt.status = 'succeeded' THEN 1 ELSE 0 END) AS succeeded,
                      SUM(CASE WHEN jt.status = 'failed' THEN 1 ELSE 0 END) AS failed
               FROM credential_password_sync_targets t
               LEFT JOIN job_targets jt ON jt.id = t.job_target_id
               WHERE t.job_id = ?""",
            (job['job_id'],),
        ).fetchone()
        counts = _job_row(counts) if counts else {}
        job['target_count'] = int(counts.get('total') or 0)
        job['succeeded_count'] = int(counts.get('succeeded') or 0)
        job['failed_count'] = int(counts.get('failed') or 0)
        jobs.append(job)
    return {'items': jobs, 'total': total, 'page': page, 'page_size': page_size}


def get_rotation_job(conn, credential_id, job_id):
    row = conn.execute(
        """SELECT job_id, credential_id, actor_username, status,
                  central_commit_status, created_at, updated_at, central_committed_at
           FROM credential_password_sync_jobs
           WHERE job_id = ? AND credential_id = ?""",
        (job_id, credential_id),
    ).fetchone()
    if not row:
        raise LookupError('轮换记录不存在。')
    job = _job_row(row)
    targets = conn.execute(
        """SELECT t.device_id, t.role, t.target_username, t.device_snapshot_json,
                  d.hostname, d.ip_address, jt.status, jt.attempt_count,
                  jt.error_message, jt.started_at, jt.finished_at
           FROM credential_password_sync_targets t
           LEFT JOIN job_targets jt ON jt.id = t.job_target_id
           LEFT JOIN devices d ON d.id = t.device_id
           WHERE t.job_id = ?
           ORDER BY d.hostname, t.device_id""",
        (job_id,),
    ).fetchall()
    job['targets'] = [
        {
            'device_id': item['device_id'],
            'hostname': item.get('hostname') or '',
            'ip_address': item.get('ip_address') or '',
            'role': item['role'],
            'target_username': item.get('target_username') or '',
            'status': item.get('status') or 'unknown',
            'attempt_count': item.get('attempt_count') or 0,
            'error_message': item.get('error_message') or '',
            'started_at': item.get('started_at') or '',
            'finished_at': item.get('finished_at') or '',
        }
        for item in (_job_row(row) for row in targets)
    ]
    job['target_count'] = len(job['targets'])
    job['succeeded_count'] = sum(1 for item in job['targets'] if item['status'] == 'succeeded')
    job['failed_count'] = sum(1 for item in job['targets'] if item['status'] in {'failed', 'timeout'})
    return job


def policy_due(now, policy):
    """策略是否应在当前分钟触发；now 必须是带时区的本地时间。"""
    if not policy or not policy.get('auto_rotate_enabled'):
        return False
    try:
        hour = int(policy.get('schedule_hour', 2))
        minute = int(policy.get('schedule_minute', 0))
    except (TypeError, ValueError):
        return False
    return now.hour == hour and now.minute == minute


def run_scheduled_rotation(now=None):
    """每分钟由调度器调用；同一自然日只执行一次轮换扫描。"""
    global _last_sweep_date
    if now is None:
        now = datetime.now(ZoneInfo(settings.TIME_ZONE))
    from netops.engine.services.password_rotation_service import (
        get_rotation_policy,
        run_rotation_sweep,
    )

    policy = get_rotation_policy()
    if not policy_due(now, policy):
        return {'skipped': True, 'reason': 'not_due'}
    with _sweep_lock:
        if _last_sweep_date == now.date():
            return {'skipped': True, 'reason': 'already_ran'}
        _last_sweep_date = now.date()
        result = run_rotation_sweep()
    return {'skipped': False, **result}


def reset_schedule_guard():
    global _last_sweep_date
    _last_sweep_date = None


def start_rotation_job(job_id):
    """在后台线程执行轮换任务；调度器恢复排队任务时复用同一入口。"""
    from netops.engine.services.credential_password_sync_service import (
        run_credential_password_sync_job,
    )

    def runner():
        try:
            run_credential_password_sync_job(job_id)
        except Exception:  # noqa: BLE001 - 后台任务失败写入作业状态
            logger.exception('credential rotation job failed: %s', job_id)

    threading.Thread(
        target=runner,
        name=f'netops-rotation-{job_id}',
        daemon=True,
    ).start()


def recover_stale_rotation_jobs(conn, now=None, *, queued_timeout=None,
                                run_timeout=None):
    """收敛崩溃进程遗留的轮换任务。

    ``queued`` 且超过排队时限的任务尚未改动设备，重新派发执行；
    ``preflight``/``running`` 的任务可能已改过部分设备，标记为
    ``manual_intervention`` 并释放凭据锁，要求人工核对。
    """
    now_dt = now or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    now_text = now_dt.replace(microsecond=0).isoformat()
    queued_limit = queued_timeout or _timeout_seconds(
        ROTATION_QUEUED_TIMEOUT_ENV, DEFAULT_QUEUED_TIMEOUT,
    )
    run_limit = run_timeout or _timeout_seconds(
        ROTATION_RUN_TIMEOUT_ENV, DEFAULT_RUN_TIMEOUT,
    )
    rows = conn.execute(
        """SELECT job_id, credential_id, status, created_at, updated_at
           FROM credential_password_sync_jobs
           WHERE status IN ('queued', 'preflight', 'running')""",
    ).fetchall()
    resumed = []
    manual = 0
    for raw in rows:
        row = raw if isinstance(raw, dict) else dict(raw)
        status = str(row.get('status') or '')
        reference = _parse_time(row.get('updated_at') or row.get('created_at'))
        if reference is None:
            continue
        limit = queued_limit if status == 'queued' else run_limit
        if (now_dt - reference).total_seconds() <= limit:
            continue
        job_id = row['job_id']
        if status == 'queued':
            conn.execute(
                'UPDATE credential_password_sync_jobs SET updated_at = ? WHERE job_id = ?',
                (now_text, job_id),
            )
            resumed.append(job_id)
            continue
        message = '进程重启，执行中断且设备密码状态未知，请人工核对'
        conn.execute(
            """UPDATE credential_password_sync_jobs
                  SET status = 'manual_intervention',
                      central_commit_status = 'manual_intervention',
                      updated_at = ?
                WHERE job_id = ?""",
            (now_text, job_id),
        )
        conn.execute(
            """UPDATE job_targets
                  SET status = 'failed', error_message = ?, finished_at = ?
                WHERE id IN (
                    SELECT job_target_id FROM credential_password_sync_targets
                     WHERE job_id = ?
                )
                  AND status NOT IN ('succeeded', 'failed', 'cancelled', 'timeout')""",
            (message, now_text, job_id),
        )
        conn.execute(
            'DELETE FROM credential_password_sync_locks WHERE job_id = ?', (job_id,),
        )
        manual += 1
    if resumed or manual:
        conn.commit()
    for job_id in resumed:
        start_rotation_job(job_id)
    return {'resumed': len(resumed), 'manual_intervention': manual}


def recover_stale_jobs():
    """调度器入口：打开引擎连接并收敛遗留任务。"""
    from netops.core.db import engine_connection

    with engine_connection() as conn:
        return recover_stale_rotation_jobs(conn)
