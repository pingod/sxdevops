"""配置备份执行统计：今日口径、近 N 日趋势、设备覆盖与最近快照。

数据来源：

- ``config_snapshots``：成功落盘的快照，用于总量、存储占用与最近备份；
- ``config_backup_runs`` + ``config_backup_run_devices``：执行台账，能区分
  失败、跳过与未观测设备，因此今日口径优先取台账，台账为空时回退快照。

服务器资产（``physical_assets.asset_type`` 为 server/host/physical_server）
不在配置备份范围内，统计时统一排除。返回值只包含统计口径所需的字段，
不透出凭据、存储路径或引擎异常。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# 与引擎 ``config_backup_runner._BACKUP_NON_SERVER_ASSET_SQL`` 保持一致：
# 未绑定台账资产或资产类型为空的设备按网络设备处理。
NON_SERVER_ASSET_SQL = (
    "LOWER(COALESCE(NULLIF(TRIM(pa.asset_type), ''), 'network_device')) "
    "NOT IN ('server', 'host', 'physical_server')"
)

SNAPSHOT_FROM_SQL = '''
    FROM config_snapshots cs
    LEFT JOIN devices d ON d.id = cs.device_id
    LEFT JOIN physical_assets pa ON pa.id = d.asset_id
'''

DEVICE_FROM_SQL = '''
    FROM devices d
    LEFT JOIN physical_assets pa ON pa.id = d.asset_id
'''

DEFAULT_HISTORY_DAYS = 7
MAX_HISTORY_DAYS = 30
DEFAULT_RECENT_LIMIT = 20
MAX_RECENT_LIMIT = 50
DEFAULT_DEVICE_LIMIT = 200
MAX_DEVICE_LIMIT = 1000

RECENT_COLUMNS = (
    'id', 'device_id', 'hostname', 'vendor',
    'timestamp', 'trigger', 'author', 'tag', 'size',
)
DEVICE_STAT_COLUMNS = (
    'id', 'hostname', 'ip_address', 'platform', 'status',
    'backup_count', 'latest_backup', 'last_trigger',
)


def _as_int(value, default=0):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return default


def _row(value):
    return dict(value) if value is not None else {}


def _fetch_count(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return _as_int(_row(row).get('c'))


def _daily_history(conn, history_start):
    rows = conn.execute(
        'SELECT SUBSTR(cs.timestamp, 1, 10) AS day, '
        'cs.trigger AS trigger_kind, COUNT(*) AS cnt'
        + SNAPSHOT_FROM_SQL
        + f' WHERE cs.timestamp >= ? AND {NON_SERVER_ASSET_SQL}'
        + ' GROUP BY SUBSTR(cs.timestamp, 1, 10), cs.trigger ORDER BY day',
        (history_start,),
    ).fetchall()
    buckets = {}
    for row in rows:
        item = _row(row)
        day = str(item.get('day') or '').strip()
        if not day:
            continue
        bucket = buckets.setdefault(
            day, {'date': day, 'scheduled': 0, 'manual': 0, 'other': 0, 'total': 0},
        )
        kind = str(item.get('trigger_kind') or '').strip().lower()
        count = _as_int(item.get('cnt'))
        if kind == 'scheduled':
            bucket['scheduled'] += count
        elif kind == 'manual':
            bucket['manual'] += count
        else:
            bucket['other'] += count
        bucket['total'] += count
    return [buckets[day] for day in sorted(buckets)]


def _today_from_snapshots(conn, today_start):
    total = _fetch_count(
        conn,
        'SELECT COUNT(*) AS c' + SNAPSHOT_FROM_SQL
        + f' WHERE cs.timestamp >= ? AND {NON_SERVER_ASSET_SQL}',
        (today_start,),
    )
    scheduled = _fetch_count(
        conn,
        'SELECT COUNT(*) AS c' + SNAPSHOT_FROM_SQL
        + f" WHERE cs.timestamp >= ? AND cs.trigger = 'scheduled' AND {NON_SERVER_ASSET_SQL}",
        (today_start,),
    )
    manual = _fetch_count(
        conn,
        'SELECT COUNT(*) AS c' + SNAPSHOT_FROM_SQL
        + f" WHERE cs.timestamp >= ? AND cs.trigger = 'manual' AND {NON_SERVER_ASSET_SQL}",
        (today_start,),
    )
    return {'total': total, 'scheduled': scheduled, 'manual': manual}


def _today_from_ledger(conn, today_start):
    row = conn.execute(
        '''SELECT COUNT(*) AS total,
                  SUM(CASE WHEN rd.status = 'success' THEN 1 ELSE 0 END) AS success_count,
                  SUM(CASE WHEN rd.status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                  SUM(CASE WHEN rd.status = 'skipped' THEN 1 ELSE 0 END) AS skipped_count,
                  SUM(CASE WHEN r.trigger = 'scheduled' THEN 1 ELSE 0 END) AS scheduled_count,
                  SUM(CASE WHEN r.trigger = 'manual' THEN 1 ELSE 0 END) AS manual_count
           FROM config_backup_run_devices rd
           JOIN config_backup_runs r ON r.id = rd.run_id
           LEFT JOIN devices d ON d.id = rd.device_id
           LEFT JOIN physical_assets pa ON pa.id = d.asset_id
           WHERE r.started_at >= ? AND ''' + NON_SERVER_ASSET_SQL,
        (today_start,),
    ).fetchone()
    item = _row(row)
    return {
        'total': _as_int(item.get('total')),
        'scheduled': _as_int(item.get('scheduled_count')),
        'manual': _as_int(item.get('manual_count')),
        'success': _as_int(item.get('success_count')),
        'failed': _as_int(item.get('failed_count')),
        'skipped': _as_int(item.get('skipped_count')),
    }


def _unobserved_devices(conn, today_start):
    online_rows = conn.execute(
        'SELECT d.id AS id' + DEVICE_FROM_SQL
        + f" WHERE d.status = 'online' AND {NON_SERVER_ASSET_SQL}"
    ).fetchall()
    backed_rows = conn.execute(
        'SELECT DISTINCT cs.device_id AS device_id' + SNAPSHOT_FROM_SQL
        + f' WHERE cs.timestamp >= ? AND {NON_SERVER_ASSET_SQL}',
        (today_start,),
    ).fetchall()
    backed = {_row(row).get('device_id') for row in backed_rows}
    return sum(
        1 for row in online_rows if _row(row).get('id') not in backed
    )


def _device_stats(conn, limit, offset):
    total = _fetch_count(
        conn, 'SELECT COUNT(*) AS c' + DEVICE_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}',
    )
    devices = conn.execute(
        'SELECT d.id AS id, d.hostname AS hostname, d.ip_address AS ip_address, '
        'd.platform AS platform, d.status AS status'
        + DEVICE_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}'
        + ' ORDER BY d.hostname, d.ip_address LIMIT ? OFFSET ?',
        (limit, offset),
    ).fetchall()
    aggregates = conn.execute(
        'SELECT cs.device_id AS device_id, COUNT(*) AS cnt, MAX(cs.timestamp) AS latest'
        + SNAPSHOT_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}'
        + ' GROUP BY cs.device_id'
    ).fetchall()
    agg_map = {
        _row(row).get('device_id'): _row(row) for row in aggregates
    }
    last_trigger_rows = conn.execute(
        'SELECT cs.device_id AS device_id, cs.trigger AS trigger_kind'
        + SNAPSHOT_FROM_SQL
        + ' WHERE cs.timestamp = (SELECT MAX(cs2.timestamp) '
        'FROM config_snapshots cs2 WHERE cs2.device_id = cs.device_id)'
        + f' AND {NON_SERVER_ASSET_SQL}'
    ).fetchall()
    last_trigger = {
        _row(row).get('device_id'): str(_row(row).get('trigger_kind') or '')
        for row in last_trigger_rows
    }
    stats = []
    for row in devices:
        device = _row(row)
        agg = agg_map.get(device.get('id')) or {}
        stats.append({
            'id': device.get('id') or '',
            'hostname': device.get('hostname') or '',
            'ip_address': device.get('ip_address') or '',
            'platform': device.get('platform') or '',
            'status': device.get('status') or '',
            'backup_count': _as_int(agg.get('cnt')),
            'latest_backup': agg.get('latest') or '',
            'last_trigger': last_trigger.get(device.get('id')) or '',
        })
    return stats, total


def _recent_backups(conn, limit):
    rows = conn.execute(
        'SELECT cs.id AS id, cs.device_id AS device_id, cs.hostname AS hostname, '
        'cs.vendor AS vendor, cs.timestamp AS timestamp, '
        'cs.trigger AS trigger_kind, cs.author AS author, cs.tag AS tag, '
        'cs.size AS size'
        + SNAPSHOT_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}'
        + ' ORDER BY cs.timestamp DESC LIMIT ?',
        (limit,),
    ).fetchall()
    recent = []
    for row in rows:
        item = _row(row)
        recent.append({
            'id': item.get('id') or '',
            'device_id': item.get('device_id') or '',
            'hostname': item.get('hostname') or '',
            'vendor': item.get('vendor') or '',
            'timestamp': item.get('timestamp') or '',
            'trigger': item.get('trigger_kind') or '',
            'author': item.get('author') or '',
            'tag': item.get('tag') or '',
            'size': _as_int(item.get('size')),
        })
    return recent


def build_backup_stats(conn, *, history_days=DEFAULT_HISTORY_DAYS,
                       recent_limit=DEFAULT_RECENT_LIMIT,
                       device_limit=DEFAULT_DEVICE_LIMIT,
                       device_offset=0, now=None):
    """汇总备份统计；``now`` 仅用于测试注入固定时间。"""
    moment = now or datetime.now(timezone.utc)
    today_start = moment.replace(
        hour=0, minute=0, second=0, microsecond=0,
    ).isoformat()
    history_start = (moment - timedelta(days=history_days)).isoformat()

    ledger = _today_from_ledger(conn, today_start)
    if ledger['total'] > 0:
        today = {
            'total': ledger['total'],
            'scheduled': ledger['scheduled'],
            'manual': ledger['manual'],
            'success': ledger['success'],
            'failed': ledger['failed'],
            'skipped': ledger['skipped'],
            'unobserved': 0,
        }
        source = 'ledger'
    else:
        fallback = _today_from_snapshots(conn, today_start)
        today = {
            'total': fallback['total'],
            'scheduled': fallback['scheduled'],
            'manual': fallback['manual'],
            'success': fallback['total'],
            'failed': 0,
            'skipped': 0,
            'unobserved': _unobserved_devices(conn, today_start),
        }
        source = 'snapshot'

    total_snapshots = _fetch_count(
        conn,
        'SELECT COUNT(*) AS c' + SNAPSHOT_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}',
    )
    total_devices_backed = _fetch_count(
        conn,
        'SELECT COUNT(DISTINCT cs.device_id) AS c' + SNAPSHOT_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}',
    )
    storage_row = conn.execute(
        'SELECT COALESCE(SUM(cs.size), 0) AS s' + SNAPSHOT_FROM_SQL
        + f' WHERE {NON_SERVER_ASSET_SQL}'
    ).fetchone()
    storage_bytes = _as_int(_row(storage_row).get('s'))

    device_stats, device_total = _device_stats(conn, device_limit, device_offset)

    return {
        'today': today,
        'today_source': source,
        'daily_history': _daily_history(conn, history_start),
        'history_days': history_days,
        'total_snapshots': total_snapshots,
        'total_devices_backed': total_devices_backed,
        'storage_bytes': storage_bytes,
        'device_stats': device_stats,
        'device_stats_total': device_total,
        'device_limit': device_limit,
        'device_offset': device_offset,
        'recent_backups': _recent_backups(conn, recent_limit),
        'generated_at': moment.replace(microsecond=0).isoformat(),
    }
