"""设备主动发现：单台同步执行与批量入队。

发现复用引擎 ``discovery_service.DiscoveryService``，只读取设备命令输出并
生成观察与对账发现，不修改设备、接口或 IPAM 的权威字段；批量模式把目标
交给统一作业队列，由 worker 逐台执行。
"""
from __future__ import annotations

MAX_BATCH = 50


def _discovery_service():
    from netops.engine.services.discovery_service import DiscoveryService

    return DiscoveryService()


def _job_service():
    from netops.engine.services import job_service

    return job_service


def _device_ids(device_ids):
    if not isinstance(device_ids, (list, tuple)):
        raise ValueError('device_ids 必须是数组。')
    normalized = []
    for raw in device_ids:
        value = str(raw or '').strip()
        if value and value not in normalized:
            normalized.append(value)
    if not normalized:
        raise ValueError('请至少选择一台设备。')
    if len(normalized) > MAX_BATCH:
        raise ValueError(f'单次最多发现 {MAX_BATCH} 台设备。')
    return normalized


def discover_device(device_id, actor, user=None):
    """同步发现单台设备；失败时只返回通用提示，不回显底层异常。"""
    device_id = str(device_id or '').strip()
    if not device_id:
        raise ValueError('设备 ID 不能为空。')
    result = _discovery_service().discover_device(
        device_id,
        requested_by=actor,
        requested_by_user=user,
    ) or {}
    payload = {
        'success': bool(result.get('success')),
        'device_id': device_id,
        'discovery_run_id': str(result.get('discovery_run_id') or ''),
        'reconciliation_run_id': str(result.get('reconciliation_run_id') or ''),
        'observations': int(result.get('observations') or 0),
        'findings': int(result.get('findings') or 0),
        'authoritative_write': False,
    }
    if payload['success']:
        payload['platform'] = str(result.get('platform') or '')
    else:
        payload['error'] = '设备发现失败，请检查平台档案、已发布命令与设备凭据。'
    return payload


def start_discovery(device_ids, actor):
    """把多台设备加入统一作业队列，返回作业摘要。"""
    ids = _device_ids(device_ids)
    job = _job_service().create_job(
        job_type='discovery',
        task_name='网络设备主动发现',
        created_by=actor,
        targets=[
            {'target_type': 'device', 'target_id': device_id}
            for device_id in ids
        ],
        steps=['connect', 'collect', 'normalize', 'reconcile'],
        concurrency_limit=min(10, len(ids)),
        retry_limit=1,
        timeout_seconds=600,
        scope={'device_ids': ids},
    )
    return {
        'job_id': str((job or {}).get('id') or ''),
        'status': str((job or {}).get('status') or ''),
        'device_ids': ids,
        'device_count': len(ids),
    }