"""拓扑采集编排：设备选择、后台执行与记录查询。

采集本身复用引擎 ``topology_service``；这里只负责把 DRF 请求转换为一次
带租约的后台运行，并保证单台设备失败不会中断整次采集。
"""
from __future__ import annotations

import asyncio
import logging
import threading

logger = logging.getLogger(__name__)


def _engine():
    from netops.engine.services import topology_service

    return topology_service


def start_discovery(*, scope, site_id='', device_ids=None, requested_by='system', idempotency_key=''):
    service = _engine()
    selection = service.select_topology_discovery_devices(
        scope,
        site_id=site_id,
        device_ids=device_ids,
    )
    selected = selection.get('device_ids') or []
    if not selected:
        raise ValueError('当前范围内没有可采集的在线设备。')

    replay = None
    if idempotency_key:
        replay = service.find_discovery_run_by_idempotency_key(idempotency_key)
        if replay:
            return {
                'replayed': True,
                'run_id': replay.get('id'),
                'run_status': replay.get('status'),
                'device_count': replay.get('total_devices'),
                'scope': replay.get('scope'),
                'site_id': replay.get('site_id') or '',
            }

    lease = service.acquire_topology_discovery_lease()
    if lease is None:
        raise RuntimeError('已有拓扑采集任务在运行，请稍后再试。')
    try:
        run_id = service.create_discovery_run(
            selected,
            requested_by=requested_by,
            scope=selection['scope'],
            site_id=selection.get('site_id') or '',
            scope_payload={
                'scope': selection['scope'],
                'site_id': selection.get('site_id') or '',
                'selected_device_ids': selected,
                'excluded_device_ids': selection.get('excluded_device_ids') or [],
            },
            idempotency_key=idempotency_key,
        )
        existing = service.get_discovery_run(run_id)
        run_status = str(((existing or {}).get('run') or {}).get('status') or 'pending')
        if run_status not in {'pending', 'running'}:
            lease.release()
            return {
                'replayed': True,
                'run_id': run_id,
                'run_status': run_status,
                'device_count': len(selected),
                'scope': selection['scope'],
                'site_id': selection.get('site_id') or '',
            }
        thread = threading.Thread(
            target=_execute_in_background,
            args=(run_id, selected, lease),
            name=f'topology-discovery-{run_id[:8]}',
            daemon=True,
        )
        thread.start()
        return {
            'replayed': False,
            'run_id': run_id,
            'run_status': 'pending',
            'device_count': len(selected),
            'excluded_device_count': len(selection.get('excluded_device_ids') or []),
            'scope': selection['scope'],
            'site_id': selection.get('site_id') or '',
        }
    except Exception:
        lease.release()
        raise


def _execute_in_background(run_id, device_ids, lease):
    from django.db import connections

    service = _engine()
    try:
        asyncio.run(service.execute_discovery_run(
            run_id, device_ids, discovery_lease=lease,
        ))
    except Exception:  # noqa: BLE001 - 后台线程必须吞掉异常并留下日志
        logger.exception('拓扑采集后台执行失败: run=%s', run_id)
    finally:
        try:
            connections.close_all()
        except Exception:  # noqa: BLE001
            pass


def list_runs(limit=20):
    return _engine().list_discovery_runs(limit=max(1, min(int(limit or 20), 100)))


def get_run(run_id, *, device_limit=100, device_offset=0):
    return _engine().get_discovery_run(
        run_id,
        device_limit=device_limit,
        device_offset=device_offset,
    )


def get_evidence(run_id, *, limit=100, offset=0, match_status=None, include_raw=False):
    return _engine().get_discovery_evidence(
        run_id,
        limit=limit,
        offset=offset,
        match_status=match_status or None,
        include_raw=include_raw,
    )


def cancel_run(run_id):
    return _engine().request_cancel_discovery_run(run_id)


def generation_status():
    return _engine().get_topology_generation_status()


def rebuild_graph():
    return {'links': _engine().rebuild_links_from_observations()}
