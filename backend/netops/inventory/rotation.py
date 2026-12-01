"""凭据密码轮换的历史查询与定时计划判断。"""
from __future__ import annotations

import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings

ROTATION_ROLES = ('normal', 'admin', 'enable')
ROTATION_PAGE_SIZE = 20
ROTATION_MAX_PAGE_SIZE = 100

_sweep_lock = threading.Lock()
_last_sweep_date = None


def _job_row(row):
    return row if isinstance(row, dict) else dict(row)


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
