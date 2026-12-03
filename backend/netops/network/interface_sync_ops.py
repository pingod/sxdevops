"""CMDB 接口批量采集同步（适配层）。

对齐上游 ``POST /cmdb/interfaces/sync`` 与 ``GET /cmdb/interfaces/sync/{job_id}``：

- 已有同类型执行中/待执行/失败/超时的 ``interface_collection`` 作业时直接复用；
- 只把在线网络设备作为目标，服务器与非网络资产由引擎分类函数排除；
- 作业只入队，由后台 worker 领取执行，请求内不直连设备；
- 详情按白名单投影，不返回 ``scope_json``、凭据或引擎原始事件。
"""
from __future__ import annotations

from typing import Any

from netops.core.views import NetopsConflict

ACTIVE_STATUSES = ('queued', 'running', 'failed', 'timeout')
JOB_TYPE = 'interface_collection'
TASK_NAME = 'CMDB接口状态采集'
COLLECTOR = 'cmdb_cli_snapshot_v1'
TARGET_LIMIT = 100

JOB_FIELDS = (
    'id',
    'job_type',
    'task_name',
    'status',
    'created_by',
    'created_at',
    'started_at',
    'finished_at',
    'updated_at',
    'progress',
    'total_targets',
    'success_count',
    'failed_count',
    'error_summary',
    'concurrency_limit',
    'retry_limit',
    'timeout_seconds',
    'target_status_counts',
    'targets_truncated',
)
TARGET_FIELDS = (
    'target_id',
    'target_type',
    'status',
    'started_at',
    'finished_at',
    'error_message',
    'target_hostname',
    'target_ip',
)
STEP_FIELDS = ('step_name', 'step_order', 'status')


def _service():
    from netops.engine.services import job_service

    return job_service


def _collection_service():
    from netops.engine.services import interface_collection_service

    return interface_collection_service


def _concurrency_limit() -> int:
    from netops.engine.services.network_access_lease_service import (
        CMDB_SSH_GLOBAL_CAPACITY,
    )

    return max(1, int(CMDB_SSH_GLOBAL_CAPACITY))


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _active_job_id(conn) -> str:
    placeholders = ','.join('?' for _ in ACTIVE_STATUSES)
    row = conn.execute(
        f"""SELECT id FROM jobs
            WHERE job_type = ? AND status IN ({placeholders})
            ORDER BY created_at DESC LIMIT 1""",
        (JOB_TYPE, *ACTIVE_STATUSES),
    ).fetchone()
    return str(_row(row).get('id') or '')


def _load_targets(conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT d.id, d.site_id, d.vendor, d.status,
                  COALESCE(NULLIF(pa.asset_type, ''), 'network_device') AS canonical_asset_type,
                  COALESCE(NULLIF(d.device_category, ''), NULLIF(pa.device_category, ''), '') AS canonical_device_category,
                  COALESCE(NULLIF(d.platform, ''), NULLIF(pa.platform, ''), '') AS canonical_platform,
                  COALESCE(NULLIF(d.role, ''), NULLIF(pa.device_role, ''), '') AS canonical_role
           FROM devices d
           LEFT JOIN physical_assets pa ON pa.id = d.asset_id
           WHERE d.status = 'online'
           ORDER BY d.hostname, d.ip_address""",
    ).fetchall()
    eligible = _collection_service().is_online_network_device_for_interface_collection
    targets = []
    for row in rows or []:
        device = _row(row)
        if not eligible(device):
            continue
        targets.append({
            'target_id': device.get('id'),
            'target_type': 'device',
            'site_id': device.get('site_id'),
            'vendor': device.get('vendor'),
        })
    return [target for target in targets if target['target_id']]


def _project_job(job) -> dict[str, Any]:
    item = _row(job)
    payload = {key: item.get(key) for key in JOB_FIELDS}
    payload['id'] = str(payload.get('id') or '')
    payload['task_name'] = str(payload.get('task_name') or '')
    payload['status'] = str(payload.get('status') or '')
    payload['progress'] = int(payload.get('progress') or 0)
    for key in (
        'total_targets', 'success_count', 'failed_count',
        'concurrency_limit', 'retry_limit', 'timeout_seconds',
    ):
        payload[key] = int(payload.get(key) or 0)
    counts = payload.get('target_status_counts')
    payload['target_status_counts'] = (
        {str(key): int(value or 0) for key, value in counts.items()}
        if isinstance(counts, dict) else {}
    )
    payload['targets_truncated'] = bool(payload.get('targets_truncated'))
    payload['targets'] = [
        {key: _row(target).get(key) for key in TARGET_FIELDS}
        for target in item.get('targets') or []
    ]
    payload['steps'] = [
        {key: _row(step).get(key) for key in STEP_FIELDS}
        for step in item.get('steps') or []
    ]
    return payload


def _job_detail(conn, job_id: str) -> dict[str, Any]:
    try:
        job = _service().get_job(
            job_id,
            conn=conn,
            target_statuses=set(ACTIVE_STATUSES),
            target_limit=TARGET_LIMIT,
        )
    except ValueError as exc:
        raise LookupError('接口采集任务不存在。') from exc
    if str(_row(job).get('job_type') or '') != JOB_TYPE:
        raise LookupError('接口采集任务不存在。')
    return _project_job(job)


def start_sync(conn, user=None) -> dict[str, Any]:
    """复用执行中的接口采集作业，否则为全部在线网络设备新建一个作业。"""
    active_id = _active_job_id(conn)
    if active_id:
        job = _job_detail(conn, active_id)
        return {
            'started': False,
            'reused': True,
            'job_id': active_id,
            'collector': COLLECTOR,
            'message': '接口采集任务正在执行中',
            'job': job,
        }

    targets = _load_targets(conn)
    if not targets:
        raise NetopsConflict('当前没有在线网络设备可采集接口状态。')

    username = ''
    if isinstance(user, dict):
        username = str(user.get('username') or '')
    job = _service().create_job(
        job_type=JOB_TYPE,
        task_name=TASK_NAME,
        created_by=username or 'system',
        targets=targets,
        steps=['collect_interface_status'],
        concurrency_limit=_concurrency_limit(),
        retry_limit=0,
        timeout_seconds=180,
        scope={
            'collector': COLLECTOR,
            'cmdb_cli_only': True,
            'site_concurrency': 2,
            'vendor_concurrency': 4,
        },
    )
    projected = _project_job(job)
    return {
        'started': True,
        'reused': False,
        'job_id': projected['id'],
        'collector': COLLECTOR,
        'target_count': len(targets),
        'message': '接口采集任务已入队，等待后台 worker 执行',
        'job': projected,
    }


def sync_status(conn, job_id: str) -> dict[str, Any]:
    """读取接口采集任务的设备级进度。"""
    job_id = str(job_id or '').strip()
    if not job_id:
        raise LookupError('接口采集任务不存在。')
    return _job_detail(conn, job_id)
