"""设备实时流量与硬件状态（适配层）。

对齐上游 ``GET /monitoring/device/{device_id}/realtime``：

- 设备按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛，
  不存在或越权抛 ``LookupError``；
- 服务器读 ``device_telemetry_samples``（CPU/内存/IO/TCP/进程与服务），
  交换机读 ``interface_telemetry_raw`` 并剔除虚拟接口，尽量附加
  ``snmp_interface_counter_samples`` 的原始累计计数器；
- 硬件字段不再回退 ``devices`` 表的遗留快照列，只使用可信的硬件部件状态
  与指标后端（VictoriaMetrics）的即时值，取不到就留空；
- 所有行按白名单投影，丢弃租户标识、设备凭据与引擎内部字段。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

MIN_WINDOW_MINUTES = 1
MAX_WINDOW_MINUTES = 180
DEFAULT_WINDOW_MINUTES = 15
MIN_LIMIT = 50
MAX_LIMIT = 2000
DEFAULT_LIMIT = 600
MAX_INTERFACES = 200
MAX_ID = 128

PROVIDER_MODES = ('native', 'victoriametrics', 'shadow')
SERVER_PLATFORMS = frozenset({'linux', 'ubuntu', 'centos', 'debian', 'redhat'})

DEVICE_FIELDS = (
    'id', 'hostname', 'ip_address', 'platform', 'status',
    'cpu_usage', 'memory_usage', 'temp', 'fan_status', 'psu_status',
    'uptime_seconds',
)
SERVER_SAMPLE_FIELDS = (
    'ts', 'cpu_load', 'cpu_util', 'mem_avail', 'swap_util', 'io_wait',
    'io_latency', 'disk_util', 'inode_util', 'tcp_conns', 'tcp_retrans',
    'tcp_estab', 'tcp_time_wait', 'tcp_close_wait', 'tcp_syn_recv',
    'tcp_listen', 'process_health', 'service_sshd', 'service_crond',
    'service_docker',
)
INTERFACE_FIELDS = (
    'ts', 'interface_name', 'status', 'speed_mbps', 'in_bps', 'out_bps',
    'bw_in_pct', 'bw_out_pct', 'in_pkts', 'out_pkts', 'in_errors',
    'out_errors', 'in_discards', 'out_discards', 'fcs_errors',
    'frame_too_long_errors', 'mac_rx_errors', 'symbol_errors',
    'packet_counter_source', 'fcs_source',
)
COUNTER_FIELDS = (
    'in_octets', 'out_octets', 'counter_width', 'counter_source',
    'counter_mode', 'counter_quality', 'counter_quality_reason',
    'in_packets_total', 'out_packets_total', 'counter_sampled_at',
)
HARDWARE_QUERIES = (
    ('cpu_usage_percent', 'cpu_usage'),
    ('memory_usage_percent', 'memory_usage'),
    ('temperature_celsius', 'temp'),
    ('device_uptime_seconds', 'uptime_seconds'),
)


def _service():
    from netops.engine.services import device_health_service

    return device_health_service


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _text(value: Any, limit: int = 200) -> str:
    return str(value or '').strip()[:limit]


def _float(value: Any):
    if value in (None, ''):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float('inf'), float('-inf')):
        return None
    return number


def _int(value: Any):
    number = _float(value)
    return None if number is None else int(number)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _scope_limited(scope) -> bool:
    return not (scope.site_ids is None and scope.device_group_ids is None)


def _bounded_int(params, key, default, minimum, maximum) -> int:
    raw = params.get(key) if hasattr(params, 'get') else None
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f'{key} 必须是 {minimum} 到 {maximum} 之间的整数。'
        ) from None
    if not minimum <= value <= maximum:
        raise ValueError(f'{key} 必须在 {minimum} 到 {maximum} 之间。')
    return value


def window_minutes(params) -> int:
    return _bounded_int(
        params, 'window_minutes', DEFAULT_WINDOW_MINUTES,
        MIN_WINDOW_MINUTES, MAX_WINDOW_MINUTES,
    )


def sample_limit(params) -> int:
    return _bounded_int(params, 'limit', DEFAULT_LIMIT, MIN_LIMIT, MAX_LIMIT)


def provider_mode(params) -> str | None:
    raw = params.get('provider') if hasattr(params, 'get') else None
    mode = _text(raw, 32).lower()
    if not mode:
        return None
    if mode not in PROVIDER_MODES:
        raise ValueError('provider 仅支持 native、victoriametrics 或 shadow。')
    return mode


def _is_virtual_interface(name: Any) -> bool:
    from netops.engine.services.rack_port_profile_service import (
        _is_virtual_interface as engine_is_virtual,
    )

    return engine_is_virtual(str(name or ''))


def _hardware_values(device: dict, mode: str | None) -> dict[str, Any]:
    """尽力读取硬件即时值；不可用时返回空字典，不影响实时流量。

    归一化硬件指标（CPU/内存/温度/sysUpTime）只有 VictoriaMetrics 家族有
    可信来源，原生 provider 对它们恒返回空，因此 native 模式也按上游约定
    改查 VictoriaMetrics，查询失败就留空。
    """
    import os

    from netops.engine.services.metric_provider import (
        extract_instant_metric_value,
        provider_from_environment,
    )

    selected = (
        mode or os.environ.get('MONITORING_METRIC_BACKEND', 'native')
    ).strip().lower()
    if selected not in PROVIDER_MODES:
        selected = 'native'
    lookup_mode = 'victoriametrics' if selected == 'native' else selected
    asset_id = _text(device.get('asset_id') or device.get('id'), MAX_ID)
    if not asset_id:
        return {}
    device_id = _text(device.get('id'), MAX_ID)
    lookup_id = (
        f'{asset_id}|{device_id}'
        if asset_id and device_id and asset_id != device_id
        else asset_id
    )
    provider = provider_from_environment(mode=lookup_mode)
    payloads = provider.batch_instant([
        (metric_key, lookup_id, metric_key) for metric_key, _ in HARDWARE_QUERIES
    ])
    values: dict[str, Any] = {}
    for (_metric_key, field), payload in zip(HARDWARE_QUERIES, payloads or []):
        value = extract_instant_metric_value((payload or {}).get('data'))
        if value is not None:
            values[field] = value
    return values


def _device(device: dict, hardware: dict[str, Any], components: dict) -> dict[str, Any]:
    payload = {key: None for key in DEVICE_FIELDS}
    payload['id'] = _text(device.get('id'), MAX_ID)
    payload['hostname'] = _text(device.get('hostname'))
    payload['ip_address'] = _text(device.get('ip_address'), MAX_ID)
    payload['platform'] = _text(device.get('platform'), 64)
    payload['status'] = _text(device.get('status'), 64)
    for field in ('cpu_usage', 'memory_usage', 'temp', 'uptime_seconds'):
        payload[field] = hardware.get(field)
    payload['fan_status'] = components.get('fan_status')
    payload['psu_status'] = components.get('psu_status')
    return payload


def _is_server(device: dict) -> bool:
    platform = _text(device.get('platform'), 64).lower()
    category = _text(device.get('device_category'), 64).lower()
    return platform in SERVER_PLATFORMS or 'server' in category


def _server_samples(conn, device_id: str, cutoff: str, limit: int) -> list[dict]:
    rows = conn.execute(
        '''
        SELECT ts, cpu_load, cpu_util, mem_avail, swap_util, io_wait, io_latency,
               disk_util, inode_util, tcp_conns, tcp_retrans, tcp_estab,
               tcp_time_wait, tcp_close_wait, tcp_syn_recv, tcp_listen,
               process_health, service_sshd, service_crond, service_docker
          FROM device_telemetry_samples
         WHERE device_id = ? AND ts >= ?
         ORDER BY ts ASC
         LIMIT ?
        ''',
        (device_id, cutoff, limit),
    ).fetchall()
    series = []
    for item in rows or []:
        row = _row(item)
        point = {'ts': _text(row.get('ts'), 64)}
        for field in SERVER_SAMPLE_FIELDS[1:]:
            point[field] = _float(row.get(field))
        series.append(point)
    return series


def _counter_snapshots(conn, device_id: str) -> tuple[dict[str, dict], str | None]:
    """读取最近一次 IF-MIB 累计计数器快照；失败时返回空映射。"""
    try:
        snapshot_row = _row(conn.execute(
            '''SELECT values_json, sampled_at
                 FROM snmp_interface_counter_samples
                WHERE device_id = ?
                ORDER BY updated_at DESC
                LIMIT 1''',
            (device_id,),
        ).fetchone())
    except Exception as exc:  # noqa: BLE001 - 计数器是附加信息，不影响主流程
        logger.debug('Unable to read interface counters for %s: %s', device_id, exc)
        return {}, None
    if not snapshot_row:
        return {}, None
    try:
        snapshots = json.loads(snapshot_row.get('values_json') or '{}')
    except (TypeError, ValueError):
        return {}, None
    by_name: dict[str, dict] = {}
    if isinstance(snapshots, dict):
        for snapshot in snapshots.values():
            if not isinstance(snapshot, dict):
                continue
            name = _text(snapshot.get('name'), 200)
            if name:
                by_name[name] = snapshot
    return by_name, _text(snapshot_row.get('sampled_at'), 64) or None


def _attach_counters(row: dict, snapshot: dict, sampled_at: str | None) -> None:
    row['in_octets'] = _int(snapshot.get('in_octets'))
    row['out_octets'] = _int(snapshot.get('out_octets'))
    row['counter_width'] = _int(snapshot.get('counter_width'))
    row['counter_source'] = _text(snapshot.get('counter_source'), 128) or None
    row['counter_mode'] = _text(snapshot.get('counter_mode'), 64) or None
    row['counter_quality'] = _text(snapshot.get('counter_quality'), 32) or None
    row['counter_quality_reason'] = (
        _text(snapshot.get('counter_quality_reason'), 200) or None
    )
    row['in_packets_total'] = _int(
        snapshot.get('in_packets_total', row.get('in_pkts')),
    )
    row['out_packets_total'] = _int(
        snapshot.get('out_packets_total', row.get('out_pkts')),
    )
    if snapshot.get('packet_counter_source'):
        row['packet_counter_source'] = _text(
            snapshot.get('packet_counter_source'), 128,
        )
    for field in ('fcs_errors', 'frame_too_long_errors', 'mac_rx_errors',
                  'symbol_errors'):
        if snapshot.get(field) is not None:
            row[field] = _int(snapshot.get(field))
    if snapshot.get('fcs_source'):
        row['fcs_source'] = _text(snapshot.get('fcs_source'), 128)
    row['counter_sampled_at'] = sampled_at


def _interface_rows(conn, device_id: str, cutoff: str, limit: int) -> list[dict]:
    rows = conn.execute(
        '''
        SELECT ts, interface_name, status, speed_mbps, in_bps, out_bps,
               bw_in_pct, bw_out_pct, in_pkts, out_pkts, in_errors, out_errors,
               in_discards, out_discards, fcs_errors, frame_too_long_errors,
               mac_rx_errors, symbol_errors, packet_counter_source, fcs_source
          FROM interface_telemetry_raw
         WHERE device_id = ? AND ts >= ?
         ORDER BY ts DESC
         LIMIT ?
        ''',
        (device_id, cutoff, limit),
    ).fetchall()
    counters, sampled_at = _counter_snapshots(conn, device_id)
    projected = []
    for item in rows or []:
        source = _row(item)
        name = _text(source.get('interface_name'), 200)
        if not name or _is_virtual_interface(name):
            continue
        row = {'ts': _text(source.get('ts'), 64)}
        for field in INTERFACE_FIELDS[1:]:
            value = source.get(field)
            if field in {'interface_name', 'status', 'packet_counter_source',
                         'fcs_source'}:
                row[field] = _text(value, 200) or None
            elif field in {'speed_mbps', 'in_bps', 'out_bps', 'bw_in_pct',
                           'bw_out_pct'}:
                row[field] = _float(value)
            else:
                row[field] = _int(value)
        snapshot = counters.get(name)
        if snapshot:
            _attach_counters(row, snapshot, sampled_at)
        else:
            for field in COUNTER_FIELDS:
                row[field] = None
        projected.append(row)
    return projected


def _interface_view(rows: list[dict]) -> tuple[list[dict], dict]:
    latest: dict[str, dict] = {}
    for row in rows:
        name = row.get('interface_name')
        if name and name not in latest:
            latest[name] = dict(row)
    up_rows = sorted(
        (item for item in latest.values()
         if str(item.get('status') or '').lower() == 'up'),
        key=lambda item: str(item.get('interface_name') or ''),
    )[:MAX_INTERFACES]

    summary = {
        'in_bps': 0.0,
        'out_bps': 0.0,
        'in_pkts': 0,
        'out_pkts': 0,
        'errors': 0,
        'drops': 0,
        'crc_errors': 0,
        'up_interfaces': len(up_rows),
    }
    for item in up_rows:
        summary['in_bps'] += item.get('in_bps') or 0.0
        summary['out_bps'] += item.get('out_bps') or 0.0
        summary['in_pkts'] += item.get('in_pkts') or 0
        summary['out_pkts'] += item.get('out_pkts') or 0
        summary['errors'] += (item.get('in_errors') or 0) + (item.get('out_errors') or 0)
        summary['drops'] += (
            (item.get('in_discards') or 0) + (item.get('out_discards') or 0)
        )
        summary['crc_errors'] += item.get('fcs_errors') or 0

    buckets: dict[str, dict] = {}
    for row in rows:
        if str(row.get('status') or '').lower() != 'up':
            continue
        ts = row.get('ts')
        if not ts:
            continue
        bucket = buckets.setdefault(ts, {
            'ts': ts,
            'in_bps': 0.0,
            'out_bps': 0.0,
            'in_pkts': 0,
            'out_pkts': 0,
            'errors': 0,
            'drops': 0,
            'crc_errors': 0,
        })
        bucket['in_bps'] += row.get('in_bps') or 0.0
        bucket['out_bps'] += row.get('out_bps') or 0.0
        bucket['in_pkts'] += row.get('in_pkts') or 0
        bucket['out_pkts'] += row.get('out_pkts') or 0
        bucket['errors'] += (row.get('in_errors') or 0) + (row.get('out_errors') or 0)
        bucket['drops'] += (
            (row.get('in_discards') or 0) + (row.get('out_discards') or 0)
        )
        bucket['crc_errors'] += row.get('fcs_errors') or 0
    series = sorted(buckets.values(), key=lambda item: item['ts'])
    return up_rows, {'summary': summary, 'series': series}


def _load_device(conn, user, device_id: str) -> dict:
    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise LookupError('设备不存在。')
    scope = _scope(conn, user)
    devices = _service().load_devices_for_health(
        conn,
        device_id=device_id,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    if not devices:
        raise LookupError('设备不存在。')
    return _row(devices[0]), scope


def realtime(conn, user, device_id, params=None) -> dict[str, Any]:
    """单设备实时流量与硬件状态；不存在或越权抛 ``LookupError``。"""
    params = params if hasattr(params, 'get') else {}
    minutes = window_minutes(params)
    limit = sample_limit(params)
    mode = provider_mode(params)
    device, scope = _load_device(conn, user, device_id)
    resolved_id = _text(device.get('id') or device_id, MAX_ID)

    from netops.engine.services.snmp_hardware_status_service import (
        current_hardware_component_statuses,
    )

    components = current_hardware_component_statuses(conn, resolved_id)
    try:
        hardware = _hardware_values(device, mode)
    except Exception as exc:  # noqa: BLE001 - 指标后端不可用不影响流量视图
        logger.debug('Realtime hardware metrics unavailable for %s: %s', resolved_id, exc)
        hardware = {}

    cutoff = (
        datetime.now(timezone.utc) - timedelta(minutes=minutes)
    ).replace(microsecond=0).isoformat()
    payload: dict[str, Any] = {
        'device': _device(device, hardware, components),
        'is_server': _is_server(device),
        'window_minutes': minutes,
        'limit': limit,
        'scope_limited': _scope_limited(scope),
        'updated_at': _now(),
    }
    if payload['is_server']:
        payload['series'] = _server_samples(conn, resolved_id, cutoff, limit)
        return payload
    rows = _interface_rows(conn, resolved_id, cutoff, limit)
    latest_interfaces, view = _interface_view(rows)
    payload['latest_interfaces'] = latest_interfaces
    payload['summary'] = view['summary']
    payload['series'] = view['series']
    return payload
