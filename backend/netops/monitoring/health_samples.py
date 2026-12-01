"""设备健康快照采样与覆盖统计。

调度进程按 ``NETOPS_HEALTH_SAMPLE_SECONDS`` 间隔调用引擎
``device_health_service.record_device_health_snapshot``，把设备健康分、
告警计数、接口异常与采集状态写入 ``device_health_samples``；引擎在每次
采样后清理超过 30 天的样本。本模块只做调度入口与覆盖读取，不重新计算评分。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from django.conf import settings

MIN_INTERVAL_SECONDS = 30
MAX_INTERVAL_SECONDS = 3600
DEFAULT_INTERVAL_SECONDS = 60
RETENTION_DAYS = 30


def _service():
    from netops.engine.services import device_health_service

    return device_health_service


def _row_dict(row):
    if row is None:
        return {}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def sample_interval():
    """读取采样间隔并收敛到 30–3600 秒，配置异常时退回 60 秒。"""
    try:
        value = int(getattr(settings, 'NETOPS_HEALTH_SAMPLE_SECONDS', DEFAULT_INTERVAL_SECONDS))
    except (TypeError, ValueError):
        value = DEFAULT_INTERVAL_SECONDS
    return min(max(value, MIN_INTERVAL_SECONDS), MAX_INTERVAL_SECONDS)


def sample_once():
    """调度进程入口：记录一次设备健康快照并返回时间戳与设备数。"""
    result = _service().record_device_health_snapshot() or {}
    return {
        'ts': str(result.get('ts') or ''),
        'sample_count': int(result.get('sample_count') or 0),
    }


def coverage(conn):
    """读取健康样本覆盖：最近采样时间、总量、设备数与 24 小时样本数。"""
    summary = _row_dict(conn.execute(
        '''
        SELECT COUNT(*) AS total_samples,
               COUNT(DISTINCT device_id) AS devices_sampled,
               MAX(ts) AS latest_ts
        FROM device_health_samples
        '''
    ).fetchone())
    cutoff = (
        datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=24)
    ).isoformat()
    recent = _row_dict(conn.execute(
        'SELECT COUNT(*) AS samples_24h FROM device_health_samples WHERE ts >= ?',
        (cutoff,),
    ).fetchone())
    return {
        'latest_ts': summary.get('latest_ts') or None,
        'total_samples': int(summary.get('total_samples') or 0),
        'devices_sampled': int(summary.get('devices_sampled') or 0),
        'samples_24h': int(recent.get('samples_24h') or 0),
        'retention_days': RETENTION_DAYS,
        'sample_interval_seconds': sample_interval(),
        'generated_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }