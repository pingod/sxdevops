"""作业目标实时日志与并发队列快照。

日志由 worker 在执行 ``job_targets`` 时写入 ``job_target_logs``；Web 端通过
``seq`` 游标增量读取。队列快照按作业、站点与厂商三个层级汇总并发占用，
并计算排队目标被设备锁、站点并发或厂商并发阻塞的数量。

本模块只做读写与纯计算，不启动线程；WebSocket 消费者轮询 ``job_ws_state``
与 ``list_job_logs``，因此不依赖跨进程 channel layer。
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

from netops.core.db import engine_connection

logger = logging.getLogger('netops.automation')

LOG_LEVELS = ('debug', 'info', 'warning', 'error')
LOG_STREAMS = ('stdout', 'stderr', 'system')
DEFAULT_LOG_LIMIT = 200
MAX_LOG_LIMIT = 500
TARGET_LIMIT = 500
WS_EVENT_LIMIT = 50


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _text(value):
    return str(value or '').strip()


def _json_loads(value, fallback):
    if value in (None, ''):
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


# ──────────────────────────────────────────────
# 目标日志
# ──────────────────────────────────────────────

def build_log_entries(job_id, entries, *, now=None):
    """规范化待写入日志行；空消息与未知级别在这里被丢弃或回落。"""
    job_id = _text(job_id)
    if not job_id:
        raise ValueError('作业 ID 不能为空')
    created_at = now or _now()
    result = []
    for item in entries or []:
        if not isinstance(item, dict):
            continue
        message = _text(item.get('message'))
        if not message:
            continue
        level = _text(item.get('level')).lower()
        stream = _text(item.get('stream')).lower()
        result.append({
            'id': f'job-log-{uuid.uuid4().hex[:16]}',
            'job_id': job_id,
            'target_row_id': _text(item.get('target_row_id')),
            'target_id': _text(item.get('target_id')),
            'stream': stream if stream in LOG_STREAMS else 'stdout',
            'level': level if level in LOG_LEVELS else 'info',
            'message': message[:4000],
            'created_at': created_at,
        })
    return result


def append_logs(job_id, entries):
    """批量写入日志；日志失败不能中断作业执行，只记录告警。"""
    rows = build_log_entries(job_id, entries)
    if not rows:
        return 0
    try:
        with engine_connection() as conn:
            conn.executemany(
                """INSERT INTO job_target_logs
                   (id, job_id, target_row_id, target_id, stream, level, message, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        row['id'], row['job_id'], row['target_row_id'], row['target_id'],
                        row['stream'], row['level'], row['message'], row['created_at'],
                    )
                    for row in rows
                ],
            )
            conn.commit()
    except Exception:  # noqa: BLE001 - 日志失败不影响作业本身
        logger.warning('作业目标日志写入失败: %s', job_id, exc_info=True)
        return 0
    return len(rows)


def list_job_logs(job_id, *, target_id='', after_seq=0, limit=DEFAULT_LOG_LIMIT, tail=False):
    """按游标读取目标日志；``tail=True`` 时先取最新再按时间正序返回。"""
    job_id = _text(job_id)
    if not job_id:
        raise ValueError('作业 ID 不能为空')
    limit = max(1, min(_int(limit, DEFAULT_LOG_LIMIT), MAX_LOG_LIMIT))
    after_seq = max(0, _int(after_seq, 0))
    clauses = ['job_id = ?']
    params = [job_id]
    target_id = _text(target_id)
    if target_id:
        clauses.append('target_id = ?')
        params.append(target_id)
    if after_seq:
        clauses.append('seq > ?')
        params.append(after_seq)
    order = 'DESC' if tail and not after_seq else 'ASC'
    with engine_connection() as conn:
        rows = conn.execute(
            'SELECT seq, id, job_id, target_row_id, target_id, stream, level, message, '
            f"created_at FROM job_target_logs WHERE {' AND '.join(clauses)} "
            f'ORDER BY seq {order} LIMIT ?',
            tuple(params + [limit]),
        ).fetchall()
    items = [dict(row) for row in rows]
    for item in items:
        item['seq'] = _int(item.get('seq'))
    if order == 'DESC':
        items.reverse()
    cursor = max((item['seq'] for item in items), default=after_seq)
    return {
        'items': items,
        'cursor': cursor,
        'after_seq': after_seq,
        'limit': limit,
        'tail': bool(tail),
    }


# ──────────────────────────────────────────────
# 并发队列快照
# ──────────────────────────────────────────────

def _running_counts(conn, column):
    rows = conn.execute(
        f"SELECT {column} AS key, COUNT(*) AS count FROM job_targets "
        f"WHERE status = 'running' AND COALESCE({column}, '') <> '' "
        f'GROUP BY {column}',
        (),
    ).fetchall()
    return {
        str(dict(row).get('key') or ''): _int(dict(row).get('count'))
        for row in rows
        if str(dict(row).get('key') or '')
    }


def queue_extras(job_id):
    """读取站点/厂商全局运行数与正在被其他作业占用的设备。"""
    with engine_connection() as conn:
        site_running = _running_counts(conn, 'site_id')
        vendor_running = _running_counts(conn, 'vendor')
        rows = conn.execute(
            "SELECT DISTINCT target_id FROM job_targets "
            "WHERE status = 'running' AND job_id <> ? AND COALESCE(target_id, '') <> ''",
            (_text(job_id),),
        ).fetchall()
    conflicts = {str(dict(row).get('target_id') or '') for row in rows}
    return site_running, vendor_running, conflicts


def build_queue_snapshot(job, *, site_running=None, vendor_running=None, device_conflicts=None):
    """由作业行与外部占用信息计算队列视图；纯函数，便于单测。"""
    job = dict(job or {})
    counts = {
        _text(key): _int(value)
        for key, value in (job.get('target_status_counts') or {}).items()
    }
    targets = [dict(item) for item in (job.get('targets') or [])]
    if not counts:
        for target in targets:
            status = _text(target.get('status')) or 'queued'
            counts[status] = counts.get(status, 0) + 1
    job_limit = max(1, _int(job.get('concurrency_limit'), 1))
    scope = _json_loads(job.get('scope_json'), {})
    if not isinstance(scope, dict):
        scope = {}
    site_limit = max(1, _int(scope.get('site_concurrency'), job_limit))
    vendor_limit = max(1, _int(scope.get('vendor_concurrency'), job_limit))
    site_running = {
        _text(key): _int(value) for key, value in (site_running or {}).items()
    }
    vendor_running = {
        _text(key): _int(value) for key, value in (vendor_running or {}).items()
    }
    conflicts = {_text(item) for item in (device_conflicts or ()) if _text(item)}

    running = []
    queued = []
    for target in targets:
        if _text(target.get('status')) == 'running':
            running.append({
                'target_row_id': _text(target.get('id')),
                'target_id': _text(target.get('target_id')),
                'target_hostname': _text(target.get('target_hostname')),
                'target_ip': _text(target.get('target_ip')),
                'attempt_count': _int(target.get('attempt_count')),
                'started_at': _text(target.get('started_at')),
                'site_id': _text(target.get('site_id')),
                'vendor': _text(target.get('vendor')),
            })
        elif _text(target.get('status')) == 'queued':
            queued.append(target)
    running.sort(key=lambda item: (item['started_at'], item['target_row_id']))

    job_site_running = {}
    job_vendor_running = {}
    for item in running:
        if item['site_id']:
            job_site_running[item['site_id']] = job_site_running.get(item['site_id'], 0) + 1
        if item['vendor']:
            job_vendor_running[item['vendor']] = job_vendor_running.get(item['vendor'], 0) + 1

    sites = {}
    vendors = {}
    blocked_device = 0
    blocked_site = 0
    blocked_vendor = 0
    eligible = 0
    for target in queued:
        site = _text(target.get('site_id'))
        vendor = _text(target.get('vendor'))
        target_id = _text(target.get('target_id'))
        if site:
            sites[site] = sites.get(site, 0) + 1
        if vendor:
            vendors[vendor] = vendors.get(vendor, 0) + 1
        device_blocked = target_id in conflicts
        site_blocked = bool(site) and site_running.get(site, 0) >= site_limit
        vendor_blocked = bool(vendor) and vendor_running.get(vendor, 0) >= vendor_limit
        if device_blocked:
            blocked_device += 1
        if site_blocked:
            blocked_site += 1
        if vendor_blocked:
            blocked_vendor += 1
        if not (device_blocked or site_blocked or vendor_blocked):
            eligible += 1

    job_running = counts.get('running', len(running))
    job_available = max(0, job_limit - job_running)
    dispatchable = min(eligible, job_available)

    return {
        'job_id': _text(job.get('id')),
        'status': _text(job.get('status')),
        'progress': _int(job.get('progress')),
        'concurrency_limit': job_limit,
        'retry_limit': _int(job.get('retry_limit')),
        'total': _int(job.get('total_targets'), sum(counts.values())),
        'counts': counts,
        'slots': {
            'job': job_limit,
            'running': job_running,
            'available': job_available,
        },
        'limits': {'site': site_limit, 'vendor': vendor_limit},
        'running': running,
        'queued': {
            'total': len(queued),
            'eligible': eligible,
            'dispatchable': dispatchable,
            'blocked_device': blocked_device,
            'blocked_site': blocked_site,
            'blocked_vendor': blocked_vendor,
        },
        'sites': [
            {
                'site_id': key,
                'queued': value,
                'running': job_site_running.get(key, 0),
                'global_running': site_running.get(key, 0),
                'limit': site_limit,
                'blocked': site_running.get(key, 0) >= site_limit,
            }
            for key, value in sorted(sites.items())
        ],
        'vendors': [
            {
                'vendor': key,
                'queued': value,
                'running': job_vendor_running.get(key, 0),
                'global_running': vendor_running.get(key, 0),
                'limit': vendor_limit,
                'blocked': vendor_running.get(key, 0) >= vendor_limit,
            }
            for key, value in sorted(vendors.items())
        ],
        'updated_at': _text(job.get('updated_at')),
    }


def _load_job(job_id):
    from netops.engine.services.job_service import get_job as engine_get_job

    try:
        return engine_get_job(_text(job_id), target_limit=TARGET_LIMIT)
    except ValueError as exc:
        raise LookupError('作业不存在') from exc


def job_queue_snapshot(job_id):
    """REST 使用的队列快照。"""
    job = _load_job(job_id)
    site_running, vendor_running, conflicts = queue_extras(job_id)
    return build_queue_snapshot(
        job,
        site_running=site_running,
        vendor_running=vendor_running,
        device_conflicts=conflicts,
    )


# ──────────────────────────────────────────────
# WebSocket 状态
# ──────────────────────────────────────────────

def _job_summary(job):
    return {
        'id': _text(job.get('id')),
        'task_name': _text(job.get('task_name')),
        'job_type': _text(job.get('job_type')),
        'status': _text(job.get('status')),
        'progress': _int(job.get('progress')),
        'total_targets': _int(job.get('total_targets')),
        'success_count': _int(job.get('success_count')),
        'failed_count': _int(job.get('failed_count')),
        'cancel_requested': _int(job.get('cancel_requested')),
        'concurrency_limit': _int(job.get('concurrency_limit')),
        'retry_limit': _int(job.get('retry_limit')),
        'timeout_seconds': _int(job.get('timeout_seconds')),
        'created_by': _text(job.get('created_by')),
        'created_at': _text(job.get('created_at')),
        'started_at': _text(job.get('started_at')),
        'finished_at': _text(job.get('finished_at')),
        'updated_at': _text(job.get('updated_at')),
        'error_summary': _text(job.get('error_summary')),
        'scope_json': _text(job.get('scope_json')) or '{}',
        'script_id': _text(job.get('script_id')),
        'script_sha256': _text(job.get('script_sha256')),
    }


def _target_summary(target):
    return {
        'id': _text(target.get('id')),
        'target_id': _text(target.get('target_id')),
        'target_type': _text(target.get('target_type')),
        'target_hostname': _text(target.get('target_hostname')),
        'target_ip': _text(target.get('target_ip')),
        'status': _text(target.get('status')),
        'attempt_count': _int(target.get('attempt_count')),
        'started_at': _text(target.get('started_at')),
        'finished_at': _text(target.get('finished_at')),
        'error_message': _text(target.get('error_message')),
        'site_id': _text(target.get('site_id')),
        'vendor': _text(target.get('vendor')),
    }


def _event_summary(event):
    return {
        'id': _text(event.get('id')),
        'event_type': _text(event.get('event_type')),
        'severity': _text(event.get('severity')) or 'info',
        'message': _text(event.get('message')),
        'created_at': _text(event.get('created_at')),
    }


def job_ws_state(job_id):
    """WebSocket 首帧与轮询共用的作业快照；作业不存在时返回 ``None``。"""
    job_id = _text(job_id)
    try:
        job = _load_job(job_id)
    except LookupError:
        return None
    site_running, vendor_running, conflicts = queue_extras(job_id)
    targets = [_target_summary(item) for item in (job.get('targets') or [])]
    events = [
        _event_summary(item) for item in (job.get('events') or [])[:WS_EVENT_LIMIT]
    ]
    return {
        'job': _job_summary(job),
        'targets': targets,
        'events': events,
        'queue': build_queue_snapshot(
            job,
            site_running=site_running,
            vendor_running=vendor_running,
            device_conflicts=conflicts,
        ),
    }