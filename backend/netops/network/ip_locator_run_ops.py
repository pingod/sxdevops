"""IP 定位 V2：四阶段 CLI 追踪、持久任务与运行健康（只读为主）。

引擎 ``ip_locator_trace_service`` 实现「L3 路由 → ARP → MAC → 拓扑」四阶段
CLI 追踪，``ip_locator_task_service`` 在 PostgreSQL 的 ``locator_runs`` /
``locator_run_tasks`` / ``locator_query_tasks`` 上实现可轮询的持久任务，
``ip_locator_run_worker_service`` 负责抢占并执行，缓存与会话池服务提供运行
健康摘要。本适配层只负责：

- 参数校验与中文错误收敛（目标 IP、VRF、站点、起始设备、网络域、运行 ID）；
- 按调用者资源范围解析授权设备集合，并在读取/取消前重新校验范围未收缩；
- 持久任务的创建、读取、取消与后台执行；
- 结果、任务行与统计的白名单投影。

不返回租户标识、范围哈希、部署标识、租约字段、授权设备明细、缓存主机端口、
凭据或引擎原始异常。
"""
from __future__ import annotations

import ipaddress
import threading
import uuid

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import APIException

MAX_IP = 64
MAX_TEXT = 128
MAX_RUN_ID = 200
MAX_TEXT_FIELD = 300
MAX_REASON = 500
MAX_ITEMS = 200

_SCOPE_FIELDS = ('site_id', 'network_domain_id', 'vrf', 'start_device_id')

_RUN_FIELDS = (
    'id', 'status', 'target_ip', 'vrf_name', 'site_id', 'start_device_id',
    'mode', 'force_refresh', 'network_domain_id', 'created_at', 'started_at',
    'completed_at', 'deadline_at', 'cancel_requested_at', 'error_code',
    'error_message', 'version',
)

_RESULT_FIELDS = (
    'run_id', 'target_ip', 'vrf', 'status', 'conclusion', 'found', 'source',
    'created_at', 'started_at', 'completed_at', 'trace_status', 'timestamp',
    'evidence_collected_at', 'freshness', 'cache', 'limits', 'mac',
    'mac_display', 'mac_lookup',
)

_L3_HOP_FIELDS = (
    'device_id', 'device', 'vrf', 'prefix', 'protocol', 'next_hop',
    'interface', 'source', 'collected_at', 'age_seconds',
)
_L2_HOP_FIELDS = ('device_id', 'device', 'port', 'vlan', 'mac', 'confidence', 'stop_reason')
_GATEWAY_FIELDS = ('device_id', 'device', 'interface', 'prefix', 'vrf')
_ARP_FIELDS = ('device_id', 'device', 'interface', 'vlan', 'mac', 'ip', 'source', 'collected_at')
_TERMINAL_FIELDS = (
    'device_id', 'device', 'port', 'vlan', 'mac', 'l3_path', 'l2_path', 'confidence',
)
_LOCATION_FIELDS = ('switch_id', 'switch_name', 'port', 'vlan', 'type', 'is_uplink', 'note')
_ARP_SOURCE_FIELDS = ('device_id', 'device', 'interface', 'vlan')

_HEALTH_FIELDS = (
    'backend', 'configured', 'status', 'available', 'degraded', 'latency_ms',
    'checked_at', 'error_kind',
)

_HEALTH_LABELS = {
    'disabled': '未启用',
    'configured_unverified': '已配置待验证',
    'not_configured': '未配置',
    'ok': '正常',
    'healthy': '正常',
    'unavailable': '不可用',
    'cooldown': '熔断冷却中',
}


def _task_service():
    from netops.engine.services import ip_locator_task_service

    return ip_locator_task_service


def _trace_service():
    from netops.engine.services import ip_locator_trace_service

    return ip_locator_trace_service


def _text(value, limit=MAX_TEXT_FIELD):
    return str(value or '')[:limit]


def _clean(value, limit=MAX_TEXT, *, name):
    text = str(value or '').strip()
    if len(text) > limit:
        raise ValueError(f'{name} 长度不能超过 {limit} 个字符。')
    return text


def _pick(item, fields):
    source = item if isinstance(item, dict) else {}
    return {field: source.get(field) for field in fields}


def normalize_target_ip(value):
    raw = str(value or '').strip()
    if not raw:
        raise ValueError('ip 不能为空。')
    if len(raw) > MAX_IP:
        raise ValueError(f'ip 长度不能超过 {MAX_IP} 个字符。')
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError as exc:
        raise ValueError('ip 必须是合法的 IPv4 或 IPv6 地址。') from exc


def normalize_params(data):
    """校验并归一化 trace / runs 共用参数。"""
    data = data if isinstance(data, dict) else {}
    params = {
        'ip': normalize_target_ip(data.get('ip') or data.get('target_ip')),
        'site_id': _clean(data.get('site_id'), name='site_id'),
        'start_device_id': _clean(data.get('start_device_id'), name='start_device_id'),
        'vrf': _clean(data.get('vrf'), name='vrf') or 'default',
        'network_domain_id': _clean(data.get('network_domain_id'), name='network_domain_id'),
        'force_refresh': bool(data.get('force_refresh')),
    }
    if params['network_domain_id']:
        raise ValueError('当前 CMDB 尚无可核验的网络域绑定，请先按站点和 VRF 查询。')
    return params


def normalize_run_id(value):
    raw = str(value or '').strip()
    if not raw:
        raise ValueError('运行 ID 不能为空。')
    if len(raw) > MAX_RUN_ID:
        raise ValueError(f'运行 ID 长度不能超过 {MAX_RUN_ID} 个字符。')
    return raw


def resolve_scope(conn, user, *, site_id='', start_device_id=''):
    """解析授权设备集合；为空或起始设备越权时返回中文 404 语义。"""
    from . import mac_locate_ops

    authorized = mac_locate_ops.resolve_authorized_device_ids(conn, user, site_id)
    if not authorized:
        raise LookupError('当前授权/站点范围内没有可访问的在线网络设备。')
    if start_device_id and start_device_id not in set(authorized):
        raise LookupError('指定起始设备不存在或超出当前授权范围。')
    return authorized


def _scope_hash(user, params, authorized):
    from netops.engine.services.ip_locator_cache_service import IPLocatorCacheService

    return IPLocatorCacheService.scope_hash({
        'tenant_id': str((user or {}).get('tenant_id') or ''),
        'site_id': params['site_id'],
        'network_domain_id': params['network_domain_id'],
        'vrf': params['vrf'],
        'start_device_id': params['start_device_id'],
        'authorized_device_ids': sorted(authorized),
    })


def _deadline_seconds():
    try:
        value = int(getattr(settings, 'IP_LOCATOR_TASK_DEADLINE_SECONDS', 180))
    except (TypeError, ValueError):
        value = 180
    return max(1, min(value, 600))


def _project_scope(scope):
    payload = _pick(scope, _SCOPE_FIELDS)
    return {key: _text(value, MAX_TEXT) for key, value in payload.items()}


def _project_hop(hop, fields):
    if not isinstance(hop, dict):
        return {}
    payload = {}
    for field in fields:
        value = hop.get(field)
        if isinstance(value, (bool, int, float)) or value is None:
            payload[field] = value
        elif isinstance(value, (list, tuple, dict)):
            continue
        else:
            payload[field] = _text(value)
    return payload


def _project_paths(items, fields):
    return [_project_hop(item, fields) for item in (items or [])[:MAX_ITEMS] if isinstance(item, dict)]


def _project_terminal_candidates(items):
    payload = []
    for item in (items or [])[:MAX_ITEMS]:
        if not isinstance(item, dict):
            continue
        entry = _project_hop(item, _TERMINAL_FIELDS)
        entry['l3_path'] = _project_hop(item.get('l3_path'), _L3_HOP_FIELDS)
        entry['l2_path'] = _project_paths(item.get('l2_path'), _L2_HOP_FIELDS)
        payload.append(entry)
    return payload


def project_result(result):
    """把引擎追踪结果收敛为白名单字段。"""
    source = result if isinstance(result, dict) else {}
    payload = {}
    for field in _RESULT_FIELDS:
        value = source.get(field)
        if field in {'found'}:
            payload[field] = bool(value)
        elif field in {'freshness', 'cache', 'limits', 'mac_lookup'}:
            payload[field] = value if isinstance(value, (dict, list)) else {}
        elif field in {'created_at', 'started_at', 'completed_at', 'timestamp', 'evidence_collected_at'}:
            payload[field] = value or None
        else:
            payload[field] = _text(value)
    payload['scope'] = _project_scope(source.get('scope'))
    payload['l3_paths'] = _project_paths(source.get('l3_paths'), _L3_HOP_FIELDS)
    payload['gateway_candidates'] = _project_paths(source.get('gateway_candidates'), _GATEWAY_FIELDS)
    payload['arp_evidence'] = _project_paths(source.get('arp_evidence'), _ARP_FIELDS)
    payload['terminal_candidates'] = _project_terminal_candidates(source.get('terminal_candidates'))
    payload['l2_paths'] = [
        {
            'l3_path': _project_hop(item.get('l3_path'), _L3_HOP_FIELDS),
            'hops': _project_paths(item.get('hops'), _L2_HOP_FIELDS),
        }
        for item in (source.get('l2_paths') or [])[:MAX_ITEMS]
        if isinstance(item, dict)
    ]
    payload['locations'] = _project_paths(source.get('locations'), _LOCATION_FIELDS)
    arp_source = source.get('arp_source')
    payload['arp_source'] = _project_hop(arp_source, _ARP_SOURCE_FIELDS) if isinstance(arp_source, dict) else None
    payload['queried_devices'] = {
        key: [_text(item) for item in (value or [])[:MAX_ITEMS]]
        for key, value in (source.get('queried_devices') or {}).items()
        if key in {'route', 'arp', 'mac', 'lldp'} and isinstance(value, (list, tuple))
    }
    payload['searched_devices'] = {
        key: [_text(item) for item in (value or [])[:MAX_ITEMS]]
        for key, value in (source.get('searched_devices') or {}).items()
        if key in {'arp', 'mac', 'lldp'} and isinstance(value, (list, tuple))
    }
    payload['coverage_gaps'] = [_text(item, MAX_REASON) for item in (source.get('coverage_gaps') or [])[:MAX_ITEMS]]
    payload['errors'] = [_text(item, MAX_REASON) for item in (source.get('errors') or [])[:MAX_ITEMS]]
    payload['warnings'] = [_text(item, MAX_REASON) for item in (source.get('warnings') or [])[:MAX_ITEMS]]
    payload['trace_steps'] = [_text(item, MAX_REASON) for item in (source.get('trace_steps') or [])[:MAX_ITEMS]]
    return payload


def project_run(run):
    """把持久任务行收敛为白名单字段；统计里去掉授权设备明细。"""
    source = run if isinstance(run, dict) else {}
    payload = {field: source.get(field) for field in _RUN_FIELDS}
    for field in ('target_ip', 'vrf_name', 'site_id', 'start_device_id', 'mode',
                  'network_domain_id', 'error_code', 'error_message'):
        payload[field] = _text(payload.get(field))
    payload['force_refresh'] = bool(payload.get('force_refresh'))
    payload['status_label'] = _RUN_STATUS_LABELS.get(str(payload.get('status') or ''), '')
    stats = source.get('stats') if isinstance(source.get('stats'), dict) else {}
    payload['stats'] = {
        'conclusion': _text(stats.get('conclusion')),
        'queried_devices': {
            key: [_text(item) for item in (value or [])[:MAX_ITEMS]]
            for key, value in (stats.get('queried_devices') or {}).items()
            if key in {'route', 'arp', 'mac', 'lldp'} and isinstance(value, (list, tuple))
        },
        'coverage_gaps': [_text(item, MAX_REASON) for item in (stats.get('coverage_gaps') or [])[:MAX_ITEMS]],
    }
    result = source.get('result')
    payload['result'] = project_result(result) if isinstance(result, dict) and result else None
    return payload


_RUN_STATUS_LABELS = {
    'queued': '排队中',
    'running': '执行中',
    'completed': '已完成',
    'partial': '部分完成',
    'failed': '失败',
    'cancelled': '已取消',
    'needs_context': '缺少上下文',
}


def trace(conn, user, data, *, runner=None):
    """同步执行一次四阶段 CLI 定位，返回白名单结果与审计元数据。"""
    import asyncio

    params = normalize_params(data)
    authorized = resolve_scope(
        conn, user,
        site_id=params['site_id'],
        start_device_id=params['start_device_id'],
    )
    trace_service = _trace_service()
    coroutine = trace_service.trace_ip_async(
        params['ip'],
        tenant_id=str((user or {}).get('tenant_id') or ''),
        start_device_id=params['start_device_id'],
        site_id=params['site_id'],
        network_domain_id=params['network_domain_id'],
        vrf=params['vrf'],
        force_refresh=params['force_refresh'],
        deadline_seconds=_deadline_seconds(),
        authorized_device_ids=authorized,
    )
    result = (runner or asyncio.run)(coroutine)
    payload = project_result(result)
    return payload, {
        'authorized_device_count': len(authorized),
        'site_id': params['site_id'],
        'vrf': params['vrf'],
        'force_refresh': params['force_refresh'],
    }


def create_run(conn, user, data):
    """创建一条持久任务，返回归一化后的任务行与执行所需信息。"""
    params = normalize_params(data)
    authorized = resolve_scope(
        conn, user,
        site_id=params['site_id'],
        start_device_id=params['start_device_id'],
    )
    owner_id = str((user or {}).get('id') or (user or {}).get('username') or '').strip()
    if not owner_id:
        raise ValueError('当前账号缺少可用的用户标识，无法创建定位任务。')
    scope_hash = _scope_hash(user, params, authorized)
    task_service = _task_service()
    try:
        run = task_service.create_locator_run(
            owner_id=owner_id,
            target_ip=params['ip'],
            tenant_id=str((user or {}).get('tenant_id') or ''),
            scope_hash=scope_hash,
            network_domain_id=params['network_domain_id'],
            site_id=params['site_id'],
            vrf_name=params['vrf'],
            start_device_id=params['start_device_id'],
            force_refresh=params['force_refresh'],
            authorization_scope_hash=scope_hash,
            deadline_seconds=_deadline_seconds(),
            initial_stats={'authorized_device_ids': list(authorized)},
        )
    except RuntimeError as exc:
        if 'postgres' in str(exc).lower():
            raise LocatorRunUnavailable() from exc
        raise
    except PermissionError as exc:
        raise LookupError('定位任务不存在或无权访问。') from exc
    return params, authorized, run


def _revalidate(conn, user, run, authorized=None):
    """重新校验任务范围：原始授权设备必须仍是当前授权设备的子集。"""
    if not isinstance(run, dict):
        raise LookupError('定位任务不存在或无权访问。')
    stats = run.get('stats') if isinstance(run.get('stats'), dict) else {}
    original = stats.get('authorized_device_ids')
    if not isinstance(original, (list, tuple)) or not original:
        raise LookupError('定位任务不存在或无权访问。')
    if authorized is None:
        try:
            authorized = resolve_scope(
                conn, user,
                site_id=str(run.get('site_id') or ''),
                start_device_id=str(run.get('start_device_id') or ''),
            )
        except LookupError as exc:
            raise LookupError('定位任务不存在或无权访问。') from exc
    if not set(str(item) for item in original).issubset(set(str(item) for item in authorized)):
        raise LookupError('定位任务不存在或无权访问。')
    return authorized


def get_run(conn, user, run_id):
    run_id = normalize_run_id(run_id)
    owner_id = str((user or {}).get('id') or (user or {}).get('username') or '').strip()
    task_service = _task_service()
    try:
        run = task_service.get_locator_run(run_id, owner_id=owner_id)
    except PermissionError as exc:
        raise LookupError('定位任务不存在或无权访问。') from exc
    except RuntimeError as exc:
        if 'postgres' in str(exc).lower():
            raise LocatorRunUnavailable() from exc
        raise
    if not run:
        raise LookupError('定位任务不存在或无权访问。')
    _revalidate(conn, user, run)
    return project_run(run)


def cancel_run(conn, user, run_id):
    run_id = normalize_run_id(run_id)
    owner_id = str((user or {}).get('id') or (user or {}).get('username') or '').strip()
    task_service = _task_service()
    try:
        run = task_service.get_locator_run(run_id, owner_id=owner_id)
    except PermissionError as exc:
        raise LookupError('定位任务不存在或无权访问。') from exc
    except RuntimeError as exc:
        if 'postgres' in str(exc).lower():
            raise LocatorRunUnavailable() from exc
        raise
    if not run:
        raise LookupError('定位任务不存在或无权访问。')
    authorized = _revalidate(conn, user, run)
    try:
        cancelled = task_service.cancel_locator_run(run_id, owner_id=owner_id)
    except PermissionError as exc:
        raise LookupError('定位任务不存在或无权访问。') from exc
    except RuntimeError as exc:
        if 'postgres' in str(exc).lower():
            raise LocatorRunUnavailable() from exc
        raise
    if not cancelled:
        raise LookupError('定位任务不存在或无权访问。')
    return authorized, project_run(cancelled)


def health():
    """缓存与 CLI 会话池健康摘要，不含主机端口与凭据。"""
    cache_health = {
        'backend': 'unknown', 'configured': False, 'status': 'unavailable',
        'available': False, 'degraded': True, 'latency_ms': None,
        'checked_at': None, 'error_kind': '',
    }
    try:
        from netops.engine.services.ip_locator_cache_service import get_locator_cache

        raw = get_locator_cache().health_summary(probe=True)
        if isinstance(raw, dict):
            cache_health = {field: raw.get(field) for field in _HEALTH_FIELDS}
    except Exception:  # noqa: BLE001 - 健康页不能因为探测失败而 500
        pass
    cache_health['status_label'] = _HEALTH_LABELS.get(str(cache_health.get('status') or ''), '')
    session_pool = {
        'active_sessions': 0, 'active_commands': 0,
        'idle_timeout_seconds': 0, 'max_sessions': 0,
    }
    try:
        from netops.engine.services.ip_locator_session_pool import get_ip_locator_session_pool

        snapshot = get_ip_locator_session_pool().snapshot()
        if isinstance(snapshot, dict):
            for field in session_pool:
                try:
                    session_pool[field] = max(0, int(snapshot.get(field) or 0))
                except (TypeError, ValueError):
                    session_pool[field] = 0
    except Exception:  # noqa: BLE001
        pass
    return {
        'feature_enabled': True,
        'transport': 'ssh_cli_only',
        'snmp_used': False,
        'redis': cache_health,
        'ssh_session_pool': session_pool,
    }


class LocatorRunUnavailable(APIException):
    """PostgreSQL 不可用：持久定位任务依赖 PostgreSQL 的租约与事务。"""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'IP 定位持久任务依赖 PostgreSQL，当前数据库不可用。'
    default_code = 'ip_locator_run_unavailable'


def _background_execute(run_id):
    from django.db import connections

    try:
        from netops.engine.services import ip_locator_run_worker_service

        ip_locator_run_worker_service.run_locator_run_by_id(run_id)
    except Exception:  # noqa: BLE001 - 后台线程吞掉异常，任务行保留失败状态
        import logging

        logging.getLogger(__name__).exception('IP 定位持久任务执行失败: run=%s', run_id)
    finally:
        try:
            connections.close_all()
        except Exception:  # noqa: BLE001
            pass


def start_run_background(run_id):
    """在守护线程中执行持久任务，202 响应先返回。"""
    run_id = str(run_id or '').strip()
    if not run_id:
        return
    thread = threading.Thread(
        target=_background_execute,
        args=(run_id,),
        name=f'ip-locator-run-{uuid.uuid4().hex[:8]}',
        daemon=True,
    )
    thread.start()
