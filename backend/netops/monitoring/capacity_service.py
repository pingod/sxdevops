"""容量规划：在线设备利用率、接口热点与 30 天趋势预测。

数据来自 ``interface_telemetry_raw`` / ``interface_telemetry_1m``；预测复用
吸收后的 ``forecast_engine``，不在 Django 侧重写模型。
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone

FORECAST_DAYS = 30


def _engine():
    """延迟导入：引擎模块在导入期要求 DATABASE_URL。"""
    from netops.engine.database import fetch_interface_data
    from netops.engine.services.forecast_engine import (
        ForecastEngine,
        calculate_capacity_score,
    )

    return fetch_interface_data, ForecastEngine, calculate_capacity_score


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _percentile(values, pct):
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * pct
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[int(position)]
    return (
        ordered[low] * (high - position)
        + ordered[high] * (position - low)
    )


def _table_columns(conn, table):
    try:
        rows = conn.execute(
            '''
            SELECT column_name FROM information_schema.columns
            WHERE table_name = ?
            ''',
            (table,),
        ).fetchall()
        if rows:
            return {row['column_name'] for row in rows}
    except Exception:  # noqa: BLE001 - 可选遥测表缺失时按空处理
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
    return set()


def _raw_columns(conn):
    columns = _table_columns(conn, 'interface_telemetry_raw')
    return {
        'in': 'bw_in_pct' if 'bw_in_pct' in columns else 'avg_in_util',
        'out': 'bw_out_pct' if 'bw_out_pct' in columns else 'avg_out_util',
        'speed': 'speed_mbps' if 'speed_mbps' in columns else 'bandwidth_mbps',
        'available': bool(columns),
    }


def _rollup_columns(conn):
    columns = _table_columns(conn, 'interface_telemetry_1m')
    return {
        'in': (
            'max_bw_in_pct' if 'max_bw_in_pct' in columns
            else ('avg_bw_in_pct' if 'avg_bw_in_pct' in columns else 'avg_in_util')
        ),
        'out': (
            'max_bw_out_pct' if 'max_bw_out_pct' in columns
            else ('avg_bw_out_pct' if 'avg_bw_out_pct' in columns else 'avg_out_util')
        ),
        'available': bool(columns),
    }


def _truncate_device(device):
    return {
        key: device.get(key)
        for key in (
            'id', 'hostname', 'ip_address', 'platform', 'status',
            'cpu_usage', 'memory_usage', 'uptime', 'model',
        )
    }


def overview(conn):
    fetch_interface_data, _ForecastEngine, _capacity_score = _engine()
    devices = [
        dict(row) for row in conn.execute(
            '''
            SELECT id, hostname, ip_address, platform, status,
                   cpu_usage, memory_usage, uptime, model
            FROM devices
            WHERE status = 'online'
            ORDER BY cpu_usage DESC
            '''
        ).fetchall()
    ]
    for device in devices:
        device['interface_data'] = fetch_interface_data(conn, device['id'])
    total = len(devices)
    high_cpu = [device for device in devices if (device.get('cpu_usage') or 0) >= 80]
    high_memory = [device for device in devices if (device.get('memory_usage') or 0) >= 80]

    hot_interfaces = []
    columns = _raw_columns(conn)
    if columns['available']:
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        try:
            rows = conn.execute(
                f'''
                SELECT device_id, interface_name,
                       AVG(COALESCE({columns['in']}, 0)) AS avg_in_util,
                       AVG(COALESCE({columns['out']}, 0)) AS avg_out_util,
                       MAX(COALESCE({columns['in']}, 0)) AS peak_in_util,
                       MAX(COALESCE({columns['out']}, 0)) AS peak_out_util,
                       MAX(COALESCE({columns['speed']}, 0)) AS bandwidth_mbps
                FROM interface_telemetry_raw
                WHERE ts >= ?
                GROUP BY device_id, interface_name
                HAVING AVG(COALESCE({columns['in']}, 0)) > 50
                    OR AVG(COALESCE({columns['out']}, 0)) > 50
                ORDER BY GREATEST(
                    MAX(COALESCE({columns['in']}, 0)),
                    MAX(COALESCE({columns['out']}, 0))
                ) DESC
                LIMIT 20
                ''',
                (cutoff,),
            ).fetchall()
        except Exception:  # noqa: BLE001 - 表存在但列不完整时降级为空
            conn.rollback()
            rows = []
        hostnames = {device['id']: device.get('hostname') or '' for device in devices}
        hot_interfaces = [
            {**dict(row), 'hostname': hostnames.get(row['device_id'], '')}
            for row in rows
        ]

    return {
        'total_devices': total,
        'avg_cpu': round(
            sum(device.get('cpu_usage') or 0 for device in devices) / max(total, 1), 1,
        ),
        'avg_memory': round(
            sum(device.get('memory_usage') or 0 for device in devices) / max(total, 1), 1,
        ),
        'high_cpu_count': len(high_cpu),
        'high_memory_count': len(high_memory),
        'high_cpu_devices': [_truncate_device(item) for item in high_cpu[:10]],
        'high_memory_devices': [_truncate_device(item) for item in high_memory[:10]],
        'hot_interfaces': hot_interfaces,
        'all_devices': [_truncate_device(item) for item in devices],
        'generated_at': _now(),
    }


def forecast(conn):
    _fetch_interface_data, _ForecastEngine, calculate_capacity_score = _engine()
    devices = [
        dict(row) for row in conn.execute(
            '''
            SELECT id, hostname, ip_address, platform, cpu_usage, memory_usage
            FROM devices WHERE status = 'online'
            '''
        ).fetchall()
    ]
    if not devices:
        return {
            'total_warnings': 0,
            'critical_count': 0,
            'warning_count': 0,
            'items': [],
        }

    cutoff_day = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    cutoff_week = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    columns = _rollup_columns(conn)
    if not columns['available']:
        return {
            'total_warnings': 0,
            'critical_count': 0,
            'warning_count': 0,
            'items': [],
            'telemetry_available': False,
        }

    try:
        p95_rows = conn.execute(
            f'''
            SELECT device_id, interface_name,
                   COALESCE({columns['in']}, 0) AS bw_in,
                   COALESCE({columns['out']}, 0) AS bw_out
            FROM interface_telemetry_1m
            WHERE ts_minute >= ?
            ''',
            (cutoff_day,),
        ).fetchall()
        stats_rows = conn.execute(
            '''
            SELECT device_id, interface_name,
                   SUM(COALESCE(err_delta_sum, 0)) AS errs,
                   SUM(COALESCE(discard_delta_sum, 0)) AS discards,
                   SUM(COALESCE(in_pkts_sum, 0) + COALESCE(out_pkts_sum, 0)) AS pkts
            FROM interface_telemetry_1m
            WHERE ts_minute >= ?
            GROUP BY device_id, interface_name
            ''',
            (cutoff_week,),
        ).fetchall()
    except Exception:  # noqa: BLE001
        conn.rollback()
        return {
            'total_warnings': 0,
            'critical_count': 0,
            'warning_count': 0,
            'items': [],
            'telemetry_available': False,
        }

    series = defaultdict(lambda: defaultdict(lambda: ([], [])))
    for row in p95_rows:
        bucket = series[row['device_id']][row['interface_name']]
        bucket[0].append(float(row['bw_in'] or 0))
        bucket[1].append(float(row['bw_out'] or 0))

    stats = defaultdict(dict)
    for row in stats_rows:
        stats[row['device_id']][row['interface_name']] = {
            'errs': int(row['errs'] or 0),
            'discards': int(row['discards'] or 0),
            'pkts': int(row['pkts'] or 0),
        }

    warnings = []
    for device in devices:
        device_id = device['id']
        cpu = float(device.get('cpu_usage') or 0)
        memory = float(device.get('memory_usage') or 0)
        worst_score = 100
        worst_risk = 'healthy'
        worst_name = 'N/A'
        worst_p95 = 0.0
        worst_avg = 0.0
        reasons = []
        if cpu >= 80:
            reasons.append(f'CPU 使用率 {cpu:g}%')
        if memory >= 80:
            reasons.append(f'内存使用率 {memory:g}%')

        for interface_name, (in_list, out_list) in series.get(device_id, {}).items():
            p95 = max(_percentile(in_list, 0.95), _percentile(out_list, 0.95))
            item_stats = stats.get(device_id, {}).get(
                interface_name, {'errs': 0, 'discards': 0, 'pkts': 0},
            )
            pkts = item_stats['pkts']
            loss_rate = item_stats['discards'] / pkts if pkts else 0.0
            score, risk = calculate_capacity_score(
                cpu_util=cpu,
                mem_util=memory,
                intf_p95=p95,
                err_count=item_stats['errs'],
                discard_count=item_stats['discards'],
                packet_loss_rate=loss_rate,
            )
            if score < worst_score:
                worst_score = score
                worst_risk = risk
                worst_name = interface_name
                worst_p95 = p95
                combined = in_list + out_list
                worst_avg = sum(combined) / len(combined) if combined else 0.0

        if worst_p95 >= 75:
            reasons.append(f'接口 {worst_name} P95 为 {round(worst_p95, 1)}%')
        if worst_score < 90:
            warnings.append({
                'device_id': device_id,
                'hostname': device.get('hostname') or '',
                'ip_address': device.get('ip_address') or '',
                'platform': device.get('platform') or '',
                'cpu': cpu,
                'memory': memory,
                'peak_link_util': round(worst_p95, 1),
                'avg_link_util': round(worst_avg, 1),
                'risk_level': worst_risk,
                'capacity_score': worst_score,
                'reasons': reasons or [f'容量评分 {worst_score}'],
                'worst_interface': worst_name,
            })

    warnings.sort(key=lambda item: (
        {'critical': 0, 'high': 1, 'warning': 2}.get(item['risk_level'], 3),
        item['capacity_score'],
    ))
    return {
        'total_warnings': len(warnings),
        'critical_count': sum(1 for item in warnings if item['risk_level'] == 'critical'),
        'warning_count': sum(
            1 for item in warnings if item['risk_level'] in {'warning', 'high'}
        ),
        'items': warnings,
        'telemetry_available': True,
    }


def _chassis_spec(device, interfaces):
    ports_count = int(device.get('ports_count') or 0)
    ports_bandwidth = float(device.get('ports_bandwidth_gbps') or 0.0)
    switching = float(device.get('switching_capacity_gbps') or 0.0)
    physical = [
        item for item in interfaces or []
        if not str(item.get('name') or '').lower().startswith(
            ('lo', 'loopback', 'vl', 'vlan', 'tu', 'tunnel')
        )
    ]
    if physical:
        ports_count = len(physical)
        ports_bandwidth = sum(
            float(item.get('speed_mbps') or 0.0) for item in physical
        ) / 1000.0
        switching = ports_bandwidth * 2.0
    if ports_bandwidth > 0 and switching > 0:
        max_forwarding = min(ports_bandwidth, switching / 2.0)
        oversubscription = (2.0 * ports_bandwidth) / switching
    else:
        max_forwarding = ports_bandwidth
        oversubscription = 1.0
    return {
        'ports_count': ports_count,
        'ports_bandwidth_gbps': round(ports_bandwidth, 3),
        'switching_capacity_gbps': round(switching, 3),
        'oversubscription_ratio': round(oversubscription, 2),
        'max_forwarding_capacity_gbps': round(max_forwarding, 3),
        'is_blocking': oversubscription > 1.0,
        'bottleneck_type': (
            'Backplane Capacity'
            if (switching / 2.0) < ports_bandwidth else 'Ports Speed'
        ),
    }


def device_trend(conn, device_id, days=30, top_n=5):
    fetch_interface_data, ForecastEngine, calculate_capacity_score = _engine()
    device_row = conn.execute(
        '''
        SELECT id, hostname, ip_address, cpu_usage, memory_usage,
               COALESCE(ports_count, 0) AS ports_count,
               COALESCE(ports_bandwidth_gbps, 0.0) AS ports_bandwidth_gbps,
               COALESCE(switching_capacity_gbps, 0.0) AS switching_capacity_gbps
        FROM devices WHERE id = ?
        ''',
        (device_id,),
    ).fetchone()
    if not device_row:
        raise LookupError('网络设备不存在')
    device = dict(device_row)
    interfaces = fetch_interface_data(conn, device_id)
    chassis = _chassis_spec(device, interfaces)
    cpu_current = float(device.get('cpu_usage') or 0)
    memory_current = float(device.get('memory_usage') or 0)

    columns = _rollup_columns(conn)
    if not columns['available']:
        raise ValueError('接口遥测汇总表不可用，无法计算容量趋势')

    cutoff = (datetime.now(timezone.utc) - timedelta(days=days + 6)).isoformat()
    try:
        rows = conn.execute(
            f'''
            SELECT ts_minute, SUBSTR(ts_minute, 1, 10) AS day, interface_name,
                   COALESCE({columns['in']}, 0) AS bw_in,
                   COALESCE({columns['out']}, 0) AS bw_out,
                   COALESCE(avg_in_bps, 0) AS avg_in,
                   COALESCE(avg_out_bps, 0) AS avg_out,
                   COALESCE(err_delta_sum, 0) AS errs,
                   COALESCE(discard_delta_sum, 0) AS discards,
                   COALESCE(in_pkts_sum, 0) + COALESCE(out_pkts_sum, 0) AS pkts
            FROM interface_telemetry_1m
            WHERE device_id = ? AND ts_minute >= ?
            ''',
            (device_id, cutoff),
        ).fetchall()
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        raise ValueError(f'读取接口遥测失败：{exc}') from exc

    interface_days = defaultdict(lambda: defaultdict(lambda: ([], [])))
    interface_stats = defaultdict(lambda: {'errs': 0, 'discards': 0, 'pkts': 0})
    minute_totals = defaultdict(float)
    for row in rows:
        name = row['interface_name']
        interface_days[name][row['day']][0].append(float(row['bw_in'] or 0))
        interface_days[name][row['day']][1].append(float(row['bw_out'] or 0))
        stat = interface_stats[name]
        stat['errs'] += int(row['errs'] or 0)
        stat['discards'] += int(row['discards'] or 0)
        stat['pkts'] += int(row['pkts'] or 0)
        minute_totals[row['ts_minute']] += max(
            float(row['avg_in'] or 0.0), float(row['avg_out'] or 0.0),
        )

    today = datetime.now(timezone.utc).date()
    date_list = [
        (today - timedelta(days=offset)).isoformat()
        for offset in range(days + 6 - 1, -1, -1)
    ]
    interface_series = {}
    for name, days_map in interface_days.items():
        series = []
        for day in date_list:
            if day in days_map:
                in_list, out_list = days_map[day]
                series.append(max(
                    _percentile(in_list, 0.95), _percentile(out_list, 0.95),
                ))
            else:
                series.append(series[-1] if series else 0.0)
        interface_series[name] = series

    chassis_series = []
    capacity_gbps = chassis['max_forwarding_capacity_gbps']
    day_chassis = defaultdict(list)
    if capacity_gbps > 0:
        for minute, total_bps in minute_totals.items():
            utilization = (total_bps * 1e-9 / capacity_gbps) * 100.0
            day_chassis[minute[:10]].append(
                min(100.0, max(0.0, utilization))
            )
    for day in date_list:
        if day in day_chassis:
            chassis_series.append(_percentile(day_chassis[day], 0.95))
        else:
            chassis_series.append(chassis_series[-1] if chassis_series else 0.0)

    ranked = sorted(
        (
            (sum(series) / len(series) if series else 0.0, name)
            for name, series in interface_series.items()
        ),
        reverse=True,
    )
    top_interfaces = [name for _score, name in ranked[:top_n]]

    engine = ForecastEngine()
    forecast_dates = [
        (datetime.now(timezone.utc) + timedelta(days=offset)).strftime('%Y-%m-%d')
        for offset in range(1, FORECAST_DAYS + 1)
    ]
    trend_dates = date_list[-30:]

    def build_entry(name, series, errs, discards, pkts):
        prediction = engine.predict_interface_capacity(
            series, forecast_days=FORECAST_DAYS,
        )
        current_p95 = series[-1] if series else 0.0
        loss_rate = discards / pkts if pkts else 0.0
        score, risk = calculate_capacity_score(
            cpu_util=cpu_current,
            mem_util=memory_current,
            intf_p95=current_p95,
            err_count=errs,
            discard_count=discards,
            packet_loss_rate=loss_rate,
        )
        raw_history = prediction['history_raw']
        smooth_history = prediction['history_smoothed']
        trends = []
        for index, day in enumerate(trend_dates):
            raw_value = raw_history[index] if index < len(raw_history) else 0.0
            smooth_value = smooth_history[index] if index < len(smooth_history) else 0.0
            trends.append({
                'date': day,
                'avg_in_util': raw_value,
                'avg_out_util': smooth_value,
                'peak_in_util': raw_value,
                'peak_out_util': smooth_value,
            })
        return {
            'interface_name': name,
            'current_p95_util': round(current_p95, 2),
            'trends': trends,
            'forecast_30d': [
                {'date': day, 'predicted_util': value}
                for day, value in zip(forecast_dates, prediction['predictions'])
            ],
            'slope': prediction['slope'],
            'r2': prediction['r2'],
            'trend_confidence': prediction['trend_confidence'],
            'days_to_80': prediction['days_to_80'],
            'days_to_95': prediction['days_to_95'],
            'risk_level': risk,
            'capacity_score': score,
            'packet_loss_rate': round(loss_rate * 100, 4),
            'error_count': errs,
            'discard_count': discards,
        }

    total_errs = sum(item['errs'] for item in interface_stats.values())
    total_discards = sum(item['discards'] for item in interface_stats.values())
    total_pkts = sum(item['pkts'] for item in interface_stats.values())
    entries = [build_entry(
        'Chassis-Level Capacity (整机接口容量)',
        chassis_series, total_errs, total_discards, total_pkts,
    )]
    for name in top_interfaces:
        stat = interface_stats[name]
        entries.append(build_entry(
            name, interface_series[name],
            stat['errs'], stat['discards'], stat['pkts'],
        ))

    return {
        'device_id': device_id,
        'hostname': device.get('hostname') or '',
        'cpu_usage': cpu_current,
        'memory_usage': memory_current,
        'chassis_spec': chassis,
        'interfaces': entries,
    }