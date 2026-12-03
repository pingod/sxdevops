"""单设备流量趋势（适配层）。

对齐上游 ``GET /monitoring/device/{device_id}/trend``：按时间区间返回设备
流量趋势序列，支持多分辨率与接口过滤。

- 设备先按调用者资源范围（``allowed_resource_scope(asset/view)``）收敛，
  不存在或越权抛 ``LookupError``（视图映射 404）；
- 服务器读 ``device_telemetry_samples``（24 小时内）或
  ``device_telemetry_hourly``（更长时间窗或显式 5m）；
- 网络设备按分辨率读取 ``interface_telemetry_raw``（原始采样）或
  ``interface_telemetry_1m``（分钟聚合），可选 ``interface_name`` 过滤；
  5m 分辨率在内存中按 300 秒分桶聚合，并用空桶补齐时间轴。

本层只做参数校验、SQL 读取与结果整形，不发起网络请求，也不返回租户标识
或设备凭据。VictoriaMetrics / shadow 指标后端不在本端点范围内（上游 V1
的 provider 参数在这里只接受 ``native``）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

MIN_RANGE_HOURS = 1
MAX_RANGE_HOURS = 24 * 30
DEFAULT_RANGE_HOURS = 24
MAX_INTERFACE_NAME = 128
MAX_ID = 128

RESOLUTIONS = ('auto', '5s', '1m', '5m')
PROVIDERS = ('native',)
SERVER_PLATFORMS = frozenset({
    'linux', 'ubuntu', 'centos', 'debian', 'redhat', 'rocky', 'alma',
})

SERVER_SAMPLE_FIELDS = (
    'ts_minute', 'cpu_load', 'cpu_util', 'mem_avail', 'swap_util', 'io_wait',
    'io_latency', 'disk_util', 'inode_util', 'tcp_conns', 'tcp_retrans',
    'tcp_estab', 'tcp_time_wait', 'tcp_close_wait', 'tcp_syn_recv',
    'tcp_listen', 'process_health', 'service_sshd', 'service_crond',
    'service_docker',
)
INTERFACE_METRIC_KEYS = (
    'total_in_bps', 'total_out_bps', 'peak_bw_in_pct', 'peak_bw_out_pct',
    'total_in_pkts', 'total_out_pkts', 'total_errors', 'total_drops',
    'total_crc_errors',
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _params(params):
    return params if hasattr(params, 'get') else {}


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


def _row(row) -> dict[str, Any]:
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _bounded_int(params, key, default, minimum, maximum, label) -> int:
    raw = params.get(key)
    if raw in (None, ''):
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f'{label} 必须是 {minimum} 到 {maximum} 之间的整数。',
        ) from None
    if value < minimum or value > maximum:
        raise ValueError(f'{label} 必须是 {minimum} 到 {maximum} 之间的整数。')
    return value


def range_hours(params=None) -> int:
    return _bounded_int(
        _params(params), 'range_hours', DEFAULT_RANGE_HOURS,
        MIN_RANGE_HOURS, MAX_RANGE_HOURS, 'range_hours',
    )


def resolution(params=None) -> str:
    value = _text(_params(params).get('resolution'), 16).lower() or 'auto'
    if value not in RESOLUTIONS:
        raise ValueError('resolution 仅支持 auto、5s、1m 或 5m。')
    return value


def provider(params=None) -> str:
    value = _text(_params(params).get('provider'), 32).lower() or 'native'
    if value not in PROVIDERS:
        raise ValueError('provider 目前仅支持 native。')
    return value


def interface_name(params=None) -> str | None:
    raw = _params(params).get('interface_name')
    if raw is None:
        return None
    value = _text(raw, MAX_INTERFACE_NAME)
    if not value:
        return None
    return value


def _parse_ts(raw, label) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).strip().replace('Z', '+00:00'))
    except (TypeError, ValueError):
        raise ValueError(f'{label} 必须是 ISO 8601 时间。') from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0)


def time_window(params=None, hours: int | None = None):
    params = _params(params)
    hours = range_hours(params) if hours is None else hours
    end = _parse_ts(params.get('end_time'), 'end_time')
    start = _parse_ts(params.get('start_time'), 'start_time')
    if end is None:
        end = _now()
    if start is None:
        start = end - timedelta(hours=hours)
    start = start.replace(microsecond=0)
    end = end.replace(microsecond=0)
    if start >= end:
        raise ValueError('start_time 必须早于 end_time。')
    return start, end


def _align_bucket_range(start_dt: datetime, end_dt: datetime, step_seconds: int):
    start_ts = int(start_dt.timestamp())
    end_ts = int(end_dt.timestamp())
    aligned_start = ((start_ts + step_seconds - 1) // step_seconds) * step_seconds
    aligned_end = (end_ts // step_seconds) * step_seconds
    return (
        datetime.fromtimestamp(aligned_start, tz=timezone.utc),
        datetime.fromtimestamp(aligned_end, tz=timezone.utc),
    )


def fill_missing_buckets(rows, start_dt, end_dt, step_seconds):
    """按步长补齐空桶，保证折线图时间轴连续。"""
    if step_seconds <= 0:
        return rows
    aligned_start, aligned_end = _align_bucket_range(start_dt, end_dt, step_seconds)
    if aligned_start > aligned_end:
        return []
    rows_by_ts = {str(row.get('ts_minute')): row for row in rows if row.get('ts_minute')}
    filled = []
    cursor = aligned_start
    while cursor <= aligned_end:
        key = cursor.replace(microsecond=0).isoformat()
        existing = rows_by_ts.get(key)
        if existing is not None:
            filled.append(existing)
        else:
            point = {'ts_minute': key}
            for metric_key in INTERFACE_METRIC_KEYS:
                point[metric_key] = None
            filled.append(point)
        cursor += timedelta(seconds=step_seconds)
    return filled


def downsample(rows, bucket_seconds: int):
    """按固定秒数分桶聚合；流量取均值、峰值取最大、计数取和。"""
    if bucket_seconds <= 60:
        return rows
    buckets: dict[int, list[dict]] = {}
    for row in rows:
        raw_ts = row.get('ts_minute')
        if not raw_ts:
            continue
        try:
            parsed = datetime.fromisoformat(str(raw_ts).replace('Z', '+00:00'))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        bucket = (int(parsed.timestamp()) // bucket_seconds) * bucket_seconds
        buckets.setdefault(bucket, []).append(row)
    result = []
    for bucket, points in sorted(buckets.items()):
        item: dict[str, Any] = {
            'ts_minute': datetime.fromtimestamp(
                bucket, tz=timezone.utc,
            ).replace(microsecond=0).isoformat(),
        }
        for key in ('total_in_bps', 'total_out_bps'):
            values = [float(point[key]) for point in points if point.get(key) is not None]
            item[key] = sum(values) / len(values) if values else None
        for key in ('peak_bw_in_pct', 'peak_bw_out_pct'):
            values = [float(point[key]) for point in points if point.get(key) is not None]
            item[key] = max(values) if values else None
        for key in (
            'total_in_pkts', 'total_out_pkts', 'total_errors',
            'total_drops', 'total_crc_errors',
        ):
            values = [int(point[key]) for point in points if point.get(key) is not None]
            item[key] = sum(values) if values else None
        result.append(item)
    return result


def _scope(conn, user):
    from netops.engine.services.rack_scope_service import allowed_resource_scope

    return allowed_resource_scope(
        conn, user if isinstance(user, dict) else {}, 'asset', 'view',
    )


def _load_device(conn, user, device_id: str) -> dict:
    from netops.engine.services import device_health_service

    device_id = _text(device_id, MAX_ID)
    if not device_id:
        raise LookupError('设备不存在。')
    scope = _scope(conn, user)
    devices = device_health_service.load_devices_for_health(
        conn,
        device_id=device_id,
        tenant_id=scope.tenant_id,
        site_ids=scope.site_ids,
        device_group_ids=scope.device_group_ids,
    )
    if not devices:
        raise LookupError('设备不存在。')
    return _row(devices[0])


def _is_server(device: dict) -> bool:
    platform = str(device.get('platform') or '').lower()
    category = str(device.get('device_category') or '').lower()
    return platform in SERVER_PLATFORMS or 'server' in category


def _device_payload(device: dict) -> dict[str, Any]:
    return {
        'id': _text(device.get('id'), MAX_ID),
        'hostname': _text(device.get('hostname')),
        'ip_address': _text(device.get('ip_address'), MAX_ID),
        'platform': _text(device.get('platform'), 64),
        'status': _text(device.get('status'), 64),
    }


def _server_series(conn, device_id, start_iso, end_iso, hours, target_resolution):
    use_raw = hours <= 24 and target_resolution != '5m'
    if use_raw:
        rows = conn.execute(
            '''
            SELECT ts AS ts_minute, cpu_load, cpu_util, mem_avail, swap_util,
                   io_wait, io_latency, disk_util, inode_util, tcp_conns,
                   tcp_retrans, tcp_estab, tcp_time_wait, tcp_close_wait,
                   tcp_syn_recv, tcp_listen, process_health, service_sshd,
                   service_crond, service_docker
            FROM device_telemetry_samples
            WHERE device_id = ? AND ts >= ? AND ts <= ?
            ORDER BY ts ASC
            ''',
            (device_id, start_iso, end_iso),
        ).fetchall()
    else:
        rows = conn.execute(
            '''
            SELECT ts_hour AS ts_minute, avg_cpu_load AS cpu_load,
                   avg_cpu_util AS cpu_util, avg_mem_avail AS mem_avail,
                   avg_swap_util AS swap_util, avg_io_wait AS io_wait,
                   avg_io_latency AS io_latency, avg_disk_util AS disk_util,
                   avg_inode_util AS inode_util, avg_tcp_conns AS tcp_conns,
                   avg_tcp_retrans AS tcp_retrans, avg_tcp_estab AS tcp_estab,
                   avg_tcp_time_wait AS tcp_time_wait,
                   avg_tcp_close_wait AS tcp_close_wait,
                   avg_tcp_syn_recv AS tcp_syn_recv,
                   avg_tcp_listen AS tcp_listen,
                   avg_process_health AS process_health,
                   0 AS service_sshd, 0 AS service_crond, 0 AS service_docker
            FROM device_telemetry_hourly
            WHERE device_id = ? AND ts_hour >= ? AND ts_hour <= ?
            ORDER BY ts_hour ASC
            ''',
            (device_id, start_iso, end_iso),
        ).fetchall()
    series = []
    for row in rows:
        item = _row(row)
        payload = {'ts_minute': _text(item.get('ts_minute'), 64)}
        for key in SERVER_SAMPLE_FIELDS:
            if key == 'ts_minute':
                continue
            payload[key] = _int(item.get(key)) if key.startswith('service_') or key in (
                'tcp_conns', 'tcp_estab', 'tcp_time_wait', 'tcp_close_wait',
                'tcp_syn_recv', 'tcp_listen', 'process_health',
            ) else _float(item.get(key))
        series.append(payload)
    return series, '1m' if use_raw else '5m'


def _interface_query(conn, device_id, start_iso, end_iso, name, resolution):
    intf_clause = 'AND interface_name = ?' if name else ''
    params = [device_id, start_iso, end_iso] + ([name] if name else [])
    if resolution == '5m':
        rows = conn.execute(
            f'''
            SELECT ts_minute,
                   SUM(COALESCE(avg_in_bps, 0)) AS total_in_bps,
                   SUM(COALESCE(avg_out_bps, 0)) AS total_out_bps,
                   MAX(COALESCE(max_bw_in_pct, 0)) AS peak_bw_in_pct,
                   MAX(COALESCE(max_bw_out_pct, 0)) AS peak_bw_out_pct,
                   SUM(COALESCE(in_pkts_sum, 0)) AS total_in_pkts,
                   SUM(COALESCE(out_pkts_sum, 0)) AS total_out_pkts,
                   SUM(COALESCE(err_delta_sum, 0)) AS total_errors,
                   SUM(COALESCE(discard_delta_sum, 0)) AS total_drops,
                   SUM(COALESCE(fcs_sum, 0)) AS total_crc_errors
            FROM interface_telemetry_1m
            WHERE device_id = ? AND ts_minute >= ? AND ts_minute <= ? {intf_clause}
            GROUP BY ts_minute
            ORDER BY ts_minute ASC
            ''',
            tuple(params),
        ).fetchall()
        return rows
    if resolution == '1m':
        rows = conn.execute(
            f'''
            SELECT ts_minute,
                   SUM(COALESCE(avg_in_bps, 0)) AS total_in_bps,
                   SUM(COALESCE(avg_out_bps, 0)) AS total_out_bps,
                   MAX(COALESCE(max_bw_in_pct, 0)) AS peak_bw_in_pct,
                   MAX(COALESCE(max_bw_out_pct, 0)) AS peak_bw_out_pct,
                   SUM(COALESCE(in_pkts_sum, 0)) AS total_in_pkts,
                   SUM(COALESCE(out_pkts_sum, 0)) AS total_out_pkts,
                   SUM(COALESCE(err_delta_sum, 0)) AS total_errors,
                   SUM(COALESCE(discard_delta_sum, 0)) AS total_drops,
                   SUM(COALESCE(fcs_sum, 0)) AS total_crc_errors
            FROM interface_telemetry_1m
            WHERE device_id = ? AND ts_minute >= ? AND ts_minute <= ? {intf_clause}
            GROUP BY ts_minute
            ORDER BY ts_minute ASC
            ''',
            tuple(params),
        ).fetchall()
        return rows
    raw_clause = 'AND interface_name = ?' if name else ''
    raw_params = (device_id, start_iso, end_iso) + ((name,) if name else ())
    return conn.execute(
        f'''
        SELECT ts AS ts_minute,
               SUM(COALESCE(in_bps, 0)) AS total_in_bps,
               SUM(COALESCE(out_bps, 0)) AS total_out_bps,
               MAX(COALESCE(bw_in_pct, 0)) AS peak_bw_in_pct,
               MAX(COALESCE(bw_out_pct, 0)) AS peak_bw_out_pct,
               SUM(COALESCE(in_pkts, 0)) AS total_in_pkts,
               SUM(COALESCE(out_pkts, 0)) AS total_out_pkts,
               SUM(COALESCE(in_errors, 0) + COALESCE(out_errors, 0)) AS total_errors,
               SUM(COALESCE(in_discards, 0) + COALESCE(out_discards, 0)) AS total_drops,
               SUM(COALESCE(fcs_errors, 0)) AS total_crc_errors
        FROM interface_telemetry_raw
        WHERE device_id = ? AND ts >= ? AND ts <= ? {raw_clause}
        GROUP BY ts
        ORDER BY ts ASC
        ''',
        raw_params,
    ).fetchall()


def _interface_series(rows) -> list[dict[str, Any]]:
    series = []
    for row in rows:
        item = _row(row)
        payload = {'ts_minute': _text(item.get('ts_minute'), 64)}
        for key in ('total_in_bps', 'total_out_bps'):
            payload[key] = _float(item.get(key))
        for key in ('peak_bw_in_pct', 'peak_bw_out_pct'):
            payload[key] = _float(item.get(key))
        for key in (
            'total_in_pkts', 'total_out_pkts', 'total_errors',
            'total_drops', 'total_crc_errors',
        ):
            payload[key] = _int(item.get(key))
        series.append(payload)
    return series


def trend(conn, user, device_id, params=None) -> dict[str, Any]:
    """单设备流量趋势；设备不存在或越权抛 ``LookupError``。"""
    params = _params(params)
    hours = range_hours(params)
    target_resolution = resolution(params)
    provider(params)
    name = interface_name(params)
    start_dt, end_dt = time_window(params, hours)
    start_iso = start_dt.isoformat()
    end_iso = end_dt.isoformat()
    device = _load_device(conn, user, device_id)
    resolved_id = _text(device.get('id') or device_id, MAX_ID)

    payload: dict[str, Any] = {
        'device': _device_payload(device),
        'range_hours': hours,
        'start_time': start_iso,
        'end_time': end_iso,
        'interface_name': name,
        'generated_at': _now().isoformat(),
    }

    if _is_server(device):
        series, used_resolution = _server_series(
            conn, resolved_id, start_iso, end_iso, hours, target_resolution,
        )
        payload.update({
            'is_server': True,
            'resolution': used_resolution,
            'series': series,
        })
        return payload

    payload['is_server'] = False
    effective = target_resolution
    if effective == 'auto':
        effective = '5s' if hours <= 24 else '1m'
    if effective == '5m':
        rows = _interface_query(
            conn, resolved_id, start_iso, end_iso, name, '5m',
        )
        series = downsample(_interface_series(rows), 300)
        series = fill_missing_buckets(series, start_dt, end_dt, 300)
    elif effective == '1m':
        rows = _interface_query(
            conn, resolved_id, start_iso, end_iso, name, '1m',
        )
        series = _interface_series(rows)
        if hours > 24:
            series = fill_missing_buckets(series, start_dt, end_dt, 60)
    else:
        rows = _interface_query(
            conn, resolved_id, start_iso, end_iso, name, '5s',
        )
        series = _interface_series(rows)
    payload['resolution'] = effective
    payload['series'] = series
    return payload
