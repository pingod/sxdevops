"""宿主机资源采样与历史读取。

调度进程每分钟把 CPU、内存、磁盘、负载、进程占用与数据库连通性写入
``host_resource_samples``；页面读取最新快照、降采样序列与近期
``system_resource`` 告警。阈值沿用引擎 ``alert_rules`` 中的宿主机规则，
没有规则时使用默认值。本模块不写入 ``alert_events``，只读取已有告警。
"""
from __future__ import annotations

import math
import os
import shutil
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings

ALERT_SOURCE = 'system_resource'
RETENTION_DAYS = 30
MAX_RANGE_HOURS = 24 * 7
TENANT_ID = 'tenant-default'

RULE_TYPES = {
    'cpu_percent': 'host_cpu',
    'memory_percent': 'host_memory',
    'disk_percent': 'host_disk',
}

DEFAULT_RULES = {
    'cpu_percent': {'warn': 75.0, 'critical': 90.0, 'title': '宿主机 CPU 使用率过高'},
    'memory_percent': {'warn': 80.0, 'critical': 90.0, 'title': '宿主机内存使用率过高'},
    'disk_percent': {'warn': 80.0, 'critical': 90.0, 'title': '宿主机磁盘使用率过高'},
}

METRIC_LABELS = {
    'cpu_percent': 'CPU',
    'memory_percent': '内存',
    'disk_percent': '磁盘',
}

SAMPLE_COLUMNS = (
    'ts', 'status', 'cpu_percent', 'memory_percent', 'disk_percent', 'load_1m',
    'process_memory_mb', 'process_cpu_percent', 'memory_used_gb', 'memory_total_gb',
    'disk_used_gb', 'disk_total_gb', 'disk_free_gb', 'uptime_hours',
    'database_ok', 'database_status',
)

NUMERIC_KEYS = (
    'cpu_percent', 'memory_percent', 'disk_percent', 'load_1m',
    'process_memory_mb', 'process_cpu_percent', 'memory_used_gb', 'memory_total_gb',
    'disk_used_gb', 'disk_total_gb', 'disk_free_gb', 'uptime_hours',
)


def _now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def _parse_iso(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None


def _round(value, digits=2):
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _row_dict(row):
    if row is None:
        return {}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _hostname():
    try:
        return socket.gethostname() or ''
    except OSError:
        return ''


def _psutil_module():
    try:
        import psutil
    except ImportError:  # pragma: no cover - 生产依赖已安装，测试环境可缺省
        return None
    return psutil


def _disk_usage():
    """读取应用根目录所在磁盘；失败时返回零值，不抛出。"""
    try:
        usage = shutil.disk_usage(str(Path(settings.BASE_DIR)))
    except OSError:
        return {
            'disk_total_gb': 0.0,
            'disk_used_gb': 0.0,
            'disk_free_gb': 0.0,
            'disk_percent': None,
        }
    total = usage.total
    return {
        'disk_total_gb': round(total / 1024 ** 3, 2),
        'disk_used_gb': round(usage.used / 1024 ** 3, 2),
        'disk_free_gb': round(usage.free / 1024 ** 3, 2),
        'disk_percent': round((usage.used / total) * 100, 1) if total else None,
    }


def collect_host_metrics():
    """采集宿主机进程指标；未安装 psutil 时只返回 ``metrics_available=false``。"""
    psutil = _psutil_module()
    data = {
        'metrics_available': psutil is not None,
        'cpu_percent': None,
        'memory_percent': None,
        'memory_used_gb': None,
        'memory_total_gb': None,
        'load_1m': None,
        'process_memory_mb': None,
        'process_cpu_percent': None,
        'uptime_hours': None,
    }
    if psutil is None:
        return data
    try:
        data['cpu_percent'] = round(float(psutil.cpu_percent(interval=None)), 1)
        memory = psutil.virtual_memory()
        data['memory_percent'] = round(float(memory.percent), 1)
        data['memory_used_gb'] = round(memory.used / 1024 ** 3, 2)
        data['memory_total_gb'] = round(memory.total / 1024 ** 3, 2)
        try:
            data['load_1m'] = round(float(os.getloadavg()[0]), 2)
        except (AttributeError, OSError):
            data['load_1m'] = None
        process = psutil.Process(os.getpid())
        data['process_memory_mb'] = round(process.memory_info().rss / 1024 ** 2, 1)
        data['process_cpu_percent'] = round(float(process.cpu_percent(interval=None)), 1)
        data['uptime_hours'] = round(
            (datetime.now(timezone.utc).timestamp() - float(psutil.boot_time())) / 3600, 1,
        )
    except Exception:  # noqa: BLE001 - 采样失败保留已取到的字段
        data['metrics_available'] = False
    return data


def _database_health(conn):
    try:
        conn.execute('SELECT 1').fetchone()
    except Exception:  # noqa: BLE001 - 只返回状态，不暴露连接串
        return False, 'unavailable'
    return True, 'connected'


def load_thresholds(conn):
    """合并 ``alert_rules`` 中的宿主机阈值；读取失败时退回默认值。"""
    result = {}
    try:
        for metric_key, rule_type in RULE_TYPES.items():
            rows = conn.execute(
                """
                SELECT threshold, severity, enabled
                FROM alert_rules
                WHERE tenant_id = ? AND metric_type = ?
                ORDER BY enabled DESC, updated_at DESC, id
                """,
                (TENANT_ID, rule_type),
            ).fetchall()
            defaults = DEFAULT_RULES[metric_key]
            has_rules = bool(rows)
            warn_threshold = None
            critical_threshold = None
            any_enabled = False
            for raw_row in rows or []:
                row = _row_dict(raw_row)
                if not int(row.get('enabled') or 0):
                    continue
                any_enabled = True
                severity = str(row.get('severity') or '').lower()
                threshold = row.get('threshold')
                if threshold is None:
                    threshold = defaults['critical' if severity == 'critical' else 'warn']
                if severity == 'critical':
                    if critical_threshold is None:
                        critical_threshold = float(threshold)
                elif warn_threshold is None:
                    warn_threshold = float(threshold)
            if not any_enabled:
                warn_threshold = defaults['warn']
                critical_threshold = defaults['critical']
            result[metric_key] = {
                'warn': warn_threshold,
                'critical': critical_threshold,
                'enabled': (not has_rules) or any_enabled,
                'title': defaults['title'],
            }
    except Exception:  # noqa: BLE001 - 规则表不可用时仍可展示指标
        result = {
            key: {**rule, 'enabled': True} for key, rule in DEFAULT_RULES.items()
        }
    return result


def evaluate_status(snapshot, thresholds):
    if not snapshot.get('database_ok'):
        return 'critical'
    critical = False
    degraded = False
    for metric_key, rule in (thresholds or {}).items():
        if not rule.get('enabled', True):
            continue
        value = snapshot.get(metric_key)
        if value is None:
            continue
        critical_threshold = rule.get('critical')
        warn_threshold = rule.get('warn')
        if critical_threshold is not None and value >= critical_threshold:
            critical = True
        elif warn_threshold is not None and value >= warn_threshold:
            degraded = True
    if critical:
        return 'critical'
    if degraded:
        return 'degraded'
    return 'healthy'


def _threshold_alerts(snapshot, thresholds):
    alerts = []
    for metric_key, rule in (thresholds or {}).items():
        if not rule.get('enabled', True):
            continue
        value = snapshot.get(metric_key)
        if value is None:
            continue
        warn_threshold = rule.get('warn')
        critical_threshold = rule.get('critical')
        if critical_threshold is not None and value >= critical_threshold:
            severity = 'critical'
        elif warn_threshold is not None and value >= warn_threshold:
            severity = 'major'
        else:
            continue
        parts = []
        if warn_threshold is not None:
            parts.append(f'关注 ≥ {warn_threshold}%')
        if critical_threshold is not None:
            parts.append(f'严重 ≥ {critical_threshold}%')
        alerts.append({
            'metric_key': metric_key,
            'severity': severity,
            'title': rule.get('title') or METRIC_LABELS[metric_key],
            'message': (
                f"{METRIC_LABELS[metric_key]} 使用率 {float(value):.1f}%"
                + (f"（{'，'.join(parts)}）" if parts else '')
            ),
        })
    if not snapshot.get('database_ok', True):
        alerts.append({
            'metric_key': 'database_status',
            'severity': 'critical',
            'title': '数据库连接异常',
            'message': '数据库连通性检查失败。',
        })
    return alerts


def collect_snapshot(conn):
    """采集并组装一次快照；不写库。"""
    thresholds = load_thresholds(conn)
    database_ok, database_status = _database_health(conn)
    metrics = collect_host_metrics()
    snapshot = {
        **metrics,
        **_disk_usage(),
        'database_ok': database_ok,
        'database_status': database_status,
        'hostname': _hostname(),
        'platform': os.name,
        'updated_at': _now_iso(),
    }
    snapshot['status'] = evaluate_status(snapshot, thresholds)
    snapshot['active_alerts'] = _threshold_alerts(snapshot, thresholds)
    snapshot['active_alert_count'] = len(snapshot['active_alerts'])
    return snapshot


def record_snapshot(conn, snapshot=None):
    """写入一条采样并按保留期清理；返回写入的快照。"""
    snapshot = snapshot or collect_snapshot(conn)
    if not snapshot.get('ts'):
        snapshot['ts'] = snapshot.get('updated_at') or _now_iso()
    values = []
    for column in SAMPLE_COLUMNS:
        value = snapshot.get(column)
        if column == 'database_ok':
            value = 1 if value else 0
        values.append(value)
    placeholders = ', '.join('?' for _ in SAMPLE_COLUMNS)
    conn.execute(
        f"""
        INSERT INTO host_resource_samples ({', '.join(SAMPLE_COLUMNS)})
        VALUES ({placeholders})
        ON CONFLICT (ts) DO UPDATE SET
          status = excluded.status,
          cpu_percent = excluded.cpu_percent,
          memory_percent = excluded.memory_percent,
          disk_percent = excluded.disk_percent,
          load_1m = excluded.load_1m,
          process_memory_mb = excluded.process_memory_mb,
          process_cpu_percent = excluded.process_cpu_percent,
          memory_used_gb = excluded.memory_used_gb,
          memory_total_gb = excluded.memory_total_gb,
          disk_used_gb = excluded.disk_used_gb,
          disk_total_gb = excluded.disk_total_gb,
          disk_free_gb = excluded.disk_free_gb,
          uptime_hours = excluded.uptime_hours,
          database_ok = excluded.database_ok,
          database_status = excluded.database_status
        """,
        tuple(values),
    )
    cutoff = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).replace(microsecond=0)
    conn.execute(
        'DELETE FROM host_resource_samples WHERE ts < ?',
        (cutoff.isoformat().replace('+00:00', 'Z'),),
    )
    conn.commit()
    return snapshot


def _normalize_sample(row):
    data = _row_dict(row)
    sample = {column: data.get(column) for column in SAMPLE_COLUMNS}
    for key in NUMERIC_KEYS:
        sample[key] = _round(sample.get(key))
    sample['database_ok'] = bool(sample.get('database_ok'))
    sample['database_status'] = str(sample.get('database_status') or '')
    sample['metrics_available'] = any(
        sample.get(key) is not None for key in ('cpu_percent', 'memory_percent')
    )
    sample['hostname'] = _hostname()
    sample['platform'] = os.name
    sample['updated_at'] = sample.get('ts') or ''
    parsed = _parse_iso(sample.get('ts'))
    sample['sample_age_seconds'] = (
        max(0, int((datetime.now(timezone.utc) - parsed).total_seconds()))
        if parsed else None
    )
    return sample


def latest(conn):
    row = conn.execute(
        f"""
        SELECT {', '.join(SAMPLE_COLUMNS)}
        FROM host_resource_samples
        ORDER BY ts DESC
        LIMIT 1
        """
    ).fetchone()
    if not row:
        return None
    sample = _normalize_sample(row)
    thresholds = load_thresholds(conn)
    sample['thresholds'] = thresholds
    sample['active_alerts'] = _threshold_alerts(sample, thresholds)
    sample['active_alert_count'] = len(sample['active_alerts'])
    return sample


def _load_series(conn, range_hours):
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=range_hours)).replace(microsecond=0)
    rows = conn.execute(
        f"""
        SELECT {', '.join(SAMPLE_COLUMNS)}
        FROM host_resource_samples
        WHERE ts >= ?
        ORDER BY ts ASC
        """,
        (cutoff.isoformat().replace('+00:00', 'Z'),),
    ).fetchall()
    return [_normalize_sample(row) for row in rows or []]


def downsample(rows, max_points):
    if max_points <= 0 or len(rows) <= max_points:
        return rows
    chunk_size = max(1, math.ceil(len(rows) / max_points))
    severity_rank = {'healthy': 0, 'degraded': 1, 'critical': 2}
    result = []
    for index in range(0, len(rows), chunk_size):
        chunk = rows[index:index + chunk_size]
        latest_row = chunk[-1]
        point = {
            'ts': latest_row.get('ts'),
            'updated_at': latest_row.get('updated_at') or latest_row.get('ts'),
            'status': max(
                (str(item.get('status') or 'healthy') for item in chunk),
                key=lambda value: severity_rank.get(value, 0),
            ),
            'database_ok': any(bool(item.get('database_ok')) for item in chunk),
            'database_status': latest_row.get('database_status') or '',
        }
        for key in NUMERIC_KEYS:
            samples = [float(item[key]) for item in chunk if item.get(key) is not None]
            point[key] = round(sum(samples) / len(samples), 2) if samples else None
        result.append(point)
    return result


def recent_alerts(conn, range_hours):
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=range_hours)).replace(microsecond=0)
    rows = conn.execute(
        """
        SELECT id, severity, title, message, interface_name AS metric_key,
               created_at, resolved_at
        FROM alert_events
        WHERE source = ? AND (resolved_at IS NULL OR created_at >= ?)
        ORDER BY created_at DESC
        LIMIT 20
        """,
        (ALERT_SOURCE, cutoff.isoformat().replace('+00:00', 'Z')),
    ).fetchall()
    return [
        {
            'id': str(item.get('id') or ''),
            'severity': str(item.get('severity') or ''),
            'title': str(item.get('title') or ''),
            'message': str(item.get('message') or ''),
            'metric_key': str(item.get('metric_key') or ''),
            'created_at': item.get('created_at'),
            'resolved_at': item.get('resolved_at'),
        }
        for item in (_row_dict(row) for row in rows or [])
    ]


def sample_once():
    """调度进程入口：打开引擎连接并记录一条采样。"""
    from netops.core.db import engine_connection

    with engine_connection() as conn:
        return record_snapshot(conn)


def payload(conn, range_hours=24):
    """返回页面所需的当前快照、历史序列、告警与阈值。"""
    recorded = False
    current = latest(conn)
    if current is None:
        record_snapshot(conn)
        recorded = True
        current = latest(conn)
    series = _load_series(conn, range_hours)
    if not series and not recorded:
        record_snapshot(conn)
        series = _load_series(conn, range_hours)
    target_points = 60 if range_hours <= 1 else 180 if range_hours <= 24 else 240
    series = downsample(series, target_points)
    return {
        'current': current,
        'series': series,
        'alerts': recent_alerts(conn, range_hours),
        'thresholds': (current or {}).get('thresholds') or {},
        'range_hours': range_hours,
        'resolution_hint': '1m' if range_hours <= 1 else '5m' if range_hours <= 24 else '30m',
        'sample_count': len(series),
        'generated_at': _now_iso(),
    }