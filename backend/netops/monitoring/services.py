"""监控总览与设备健康的读取服务。

健康评分复用吸收后的 ``device_health_service``，这里只补充接口汇总、
告警摘要和页面需要的精简字段，不重新实现评分规则。
"""
from __future__ import annotations

from datetime import datetime, timezone

from . import alert_service


def _health():
    """延迟导入：引擎模块在导入期要求 DATABASE_URL，测试与 SQLite 部署需先跳过。"""
    from netops.engine.services import device_health_service

    return device_health_service


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _interface_summary(devices):
    total = up = down = high_util = 0
    in_bps = out_bps = 0.0
    for device in devices:
        for item in device.get('interface_data') or []:
            total += 1
            status = str(item.get('status') or '').lower()
            if status == 'up':
                up += 1
            elif status == 'down':
                down += 1
            if max(
                _as_float(item.get('bw_in_pct')), _as_float(item.get('bw_out_pct')),
            ) >= 85:
                high_util += 1
            in_bps += _as_float(item.get('in_bps'))
            out_bps += _as_float(item.get('out_bps'))
    return {
        'total': total,
        'up': up,
        'down': down,
        'high_utilization': high_util,
        'in_bps': round(in_bps, 2),
        'out_bps': round(out_bps, 2),
    }


def _device_row(device):
    interfaces = device.get('interface_data') or []
    return {
        'id': device.get('id'),
        'hostname': device.get('hostname') or '',
        'ip_address': device.get('ip_address') or '',
        'platform': device.get('platform') or '',
        'role': device.get('role') or '',
        'site': device.get('site') or '',
        'status': device.get('status') or 'unknown',
        'availability_status': device.get('availability_status') or 'unknown',
        'collection_status': device.get('collection_status') or 'unknown',
        'collection_last_success_at': device.get('collection_last_success_at'),
        'health_status': device.get('health_status') or 'unknown',
        'health_score': device.get('health_score'),
        'health_summary': device.get('health_summary') or '',
        'health_reasons': device.get('health_reasons') or [],
        'open_alert_count': device.get('open_alert_count') or 0,
        'critical_open_alerts': device.get('critical_open_alerts') or 0,
        'major_open_alerts': device.get('major_open_alerts') or 0,
        'warning_open_alerts': device.get('warning_open_alerts') or 0,
        'interface_total': len(interfaces),
        'interface_down': sum(
            1 for item in interfaces
            if str(item.get('status') or '').lower() == 'down'
        ),
        'cpu_usage': device.get('cpu_usage'),
        'memory_usage': device.get('memory_usage'),
        'temperature': device.get('temp'),
        'fan_status': device.get('fan_status'),
        'psu_status': device.get('psu_status'),
    }


def overview(conn):
    service = _health()
    devices = service.load_devices_for_health(conn)
    annotated = service.annotate_devices_with_health(conn, devices)
    health = service.build_health_overview(annotated)
    return {
        'health': health,
        'interfaces': _interface_summary(annotated),
        'alerts': alert_service.summary(conn),
        'devices': [_device_row(device) for device in annotated],
        'generated_at': _now(),
    }


def history(conn, range_hours=24):
    return _health().fetch_device_health_history(
        conn, range_hours=int(range_hours or 24),
    )


def device_detail(conn, device_id, range_hours=24):
    service = _health()
    devices = service.load_devices_for_health(conn, device_id=device_id)
    if not devices:
        raise LookupError('网络设备不存在')
    annotated = service.annotate_devices_with_health(conn, devices)
    return {
        'device': _device_row(annotated[0]),
        'interfaces': [
            {
                'name': item.get('name') or '',
                'status': item.get('status') or '',
                'speed_mbps': item.get('speed_mbps') or 0,
                'in_bps': item.get('in_bps') or 0,
                'out_bps': item.get('out_bps') or 0,
                'bw_in_pct': item.get('bw_in_pct') or 0,
                'bw_out_pct': item.get('bw_out_pct') or 0,
            }
            for item in annotated[0].get('interface_data') or []
        ],
        'trend': service.fetch_device_health_trend(
            conn, device_id, int(range_hours or 24),
        ),
    }