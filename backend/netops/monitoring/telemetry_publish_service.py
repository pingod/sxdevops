"""Telemetry 采集器配置发布。

设备配置与订阅变更会写入 `telemetry_config_jobs`（`QUEUED`）。本模块把
待发布任务收敛后交给引擎 `process_publish_job`，由引擎生成
`runtime/telemetry/receiver.json` 并回写订阅运行态。接口只返回任务状态、
计数与运行目录元数据，不返回接收器配置中的来源地址或指标映射明细。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

TENANT_ID = 'tenant-default'
MAX_PUBLISH_JOBS = 50
MAX_BATCH = 50


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _row(value):
    return value if isinstance(value, dict) else dict(value)


def _root():
    value = getattr(settings, 'NETOPS_MONITORING_ARTIFACT_ROOT', '')
    if not value:
        value = str(Path(settings.BASE_DIR) / 'netops' / 'data' / 'monitoring' / 'artifacts')
    return Path(value)


def _parse_limit(value, default=20):
    try:
        limit = int(default if value in (None, '') else value)
    except (TypeError, ValueError):
        raise ValueError('limit 必须是整数') from None
    return max(1, min(limit, MAX_BATCH))


def list_publish_jobs(conn, collector_id=None, state=None, limit=50):
    """列出发布任务；不返回 idempotency_key 等内部字段。"""
    limit = _parse_limit(limit, default=MAX_PUBLISH_JOBS)
    clauses = ['j.tenant_id = ?']
    params = [TENANT_ID]
    if collector_id:
        clauses.append('j.collector_id = ?')
        params.append(str(collector_id))
    if state:
        value = str(state).strip().upper()
        if value not in {'QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED'}:
            raise ValueError('不支持的任务状态')
        clauses.append('j.state = ?')
        params.append(value)
    params.append(limit)
    rows = conn.execute(
        f'''SELECT j.id, j.collector_id, j.device_config_id, j.subscription_id,
                   j.action, j.desired_version, j.state, j.attempt,
                   j.error_code, j.created_at, j.updated_at,
                   co.name AS collector_name, co.code AS collector_code
              FROM telemetry_config_jobs j
              LEFT JOIN telemetry_collectors co ON co.id = j.collector_id
             WHERE {' AND '.join(clauses)}
             ORDER BY j.created_at DESC, j.id DESC
             LIMIT ?''',
        tuple(params),
    ).fetchall()
    items = []
    for value in rows:
        item = _row(value)
        items.append({
            'id': str(item.get('id') or ''),
            'collector_id': str(item.get('collector_id') or ''),
            'collector_name': str(item.get('collector_name') or item.get('collector_code') or ''),
            'device_config_id': item.get('device_config_id') or '',
            'subscription_id': item.get('subscription_id') or '',
            'action': str(item.get('action') or ''),
            'desired_version': int(item.get('desired_version') or 0),
            'state': str(item.get('state') or ''),
            'attempt': int(item.get('attempt') or 0),
            'error_code': str(item.get('error_code') or ''),
            'created_at': item.get('created_at') or '',
            'updated_at': item.get('updated_at') or '',
        })
    return {'items': items, 'total': len(items)}


def _pending_jobs(conn, collector_id=None, limit=20):
    payload = list_publish_jobs(conn, collector_id=collector_id, limit=limit)
    return [
        item for item in payload['items']
        if item['state'] in {'QUEUED', 'FAILED'}
    ]


def publish_pending(conn, collector_id=None, limit=20):
    """执行排队/失败待重试的发布任务；单条失败不影响其余任务。"""
    from netops.engine.services import telemetry_config_service

    limit = _parse_limit(limit, default=20)
    jobs = _pending_jobs(conn, collector_id=collector_id, limit=limit)
    items = []
    succeeded = 0
    failed = 0
    for job in jobs:
        try:
            telemetry_config_service.process_publish_job(job['id'])
            items.append({
                'id': job['id'],
                'collector_id': job['collector_id'],
                'status': 'SUCCEEDED',
                'error': '',
            })
            succeeded += 1
        except Exception as exc:  # noqa: BLE001 - 单条发布失败隔离
            items.append({
                'id': job['id'],
                'collector_id': job['collector_id'],
                'status': 'FAILED',
                'error': (str(exc) or '发布失败')[:300],
            })
            failed += 1
    return {
        'processed': len(items),
        'succeeded': succeeded,
        'failed': failed,
        'items': items,
    }


def receiver_config_preview(conn, collector_id):
    """返回接收器配置摘要（来源数量、容量与版本），不返回来源地址明细。"""
    from netops.engine.services import telemetry_config_service

    config = telemetry_config_service._receiver_config(conn, str(collector_id))
    sources = config.get('sources') or []
    return {
        'collector_id': str(config.get('collector_id') or collector_id),
        'version': int(config.get('version') or 0),
        'limits': config.get('limits') or {},
        'accept_insecure': bool(config.get('accept_insecure')),
        'source_count': len(sources),
        'sources': [
            {
                'source_id': str(item.get('source_id') or item.get('id') or ''),
                'source_name': str(item.get('source_name') or item.get('name') or ''),
                'subscription_count': len(item.get('subscriptions') or []),
                'certificate_count': len(item.get('certificate_ids') or []),
            }
            for item in sources
        ],
    }


def published_receiver_status():
    """返回已发布接收器配置文件的存在性、大小、校验和与修改时间。"""
    path = _root() / 'runtime' / 'telemetry' / 'receiver.json'
    try:
        stat = path.stat()
        content = path.read_bytes()
    except OSError:
        return {
            'exists': False,
            'path': str(path),
            'size': 0,
            'sha256': '',
            'modified_at': '',
            'version': 0,
            'source_count': 0,
        }
    version = 0
    source_count = 0
    try:
        payload = json.loads(content.decode('utf-8'))
        version = int(payload.get('version') or 0)
        source_count = len(payload.get('sources') or [])
    except (ValueError, TypeError, UnicodeDecodeError):
        version = 0
        source_count = 0
    return {
        'exists': True,
        'path': str(path),
        'size': stat.st_size,
        'sha256': hashlib.sha256(content).hexdigest(),
        'modified_at': datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        .replace(microsecond=0).isoformat(),
        'version': version,
        'source_count': source_count,
    }