"""物理资产汇总统计（只读）。

对齐引擎 ``assets.asset_summary`` 的口径，但只做聚合计数，不返回任何
资产明细列；因此不会带出密码、SNMP community、Vault 路径或指纹字段。
网络设备与服务器都来自 ``physical_assets``，在线状态优先取关联设备
``devices.status``，缺失时回退到资产状态。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

SEVERITIES = ('critical', 'major', 'warning', 'healthy')
DEFAULT_SOON_DAYS = 90
MAX_SOON_DAYS = 365
MAX_GROUP_ITEMS = 20
TOP_VENDOR_LIMIT = 10

ONLINE_STATUS_EXPR = (
    "LOWER(COALESCE(NULLIF(TRIM(d.status), ''), CASE "
    "WHEN LOWER(COALESCE(pa.status, '')) = 'active' THEN 'online' "
    "WHEN LOWER(COALESCE(pa.status, '')) IN "
    "('inactive', 'maintenance', 'decommissioned') THEN 'offline' "
    "ELSE 'pending' END))"
)
LIFECYCLE_EXPR = (
    "LOWER(COALESCE(NULLIF(TRIM(d.lifecycle_status), ''), pa.lifecycle_status, ''))"
)
ASSET_STATUS_EXPR = "LOWER(COALESCE(pa.status, ''))"
PLATFORM_EXPR = "LOWER(COALESCE(NULLIF(TRIM(pa.platform), ''), 'unknown'))"
SEVERITY_EXPR = f"""CASE
    WHEN {ONLINE_STATUS_EXPR} = 'offline'
      OR {ASSET_STATUS_EXPR} IN ('inactive', 'decommissioned')
      OR {LIFECYCLE_EXPR} = 'decommissioned' THEN 'critical'
    WHEN {ASSET_STATUS_EXPR} = 'maintenance' OR {LIFECYCLE_EXPR} = 'maintenance'
      THEN 'major'
    WHEN (COALESCE(pa.warranty_expiry, '') <> '' AND pa.warranty_expiry <= ?
          AND pa.warranty_expiry >= ?)
      OR {ASSET_STATUS_EXPR} = 'in_storage' OR {LIFECYCLE_EXPR} = 'staging'
      THEN 'warning'
    ELSE 'healthy'
END"""


def _row(row):
    if row is None:
        return {}
    if hasattr(row, 'keys'):
        return {key: row[key] for key in row.keys()}
    try:
        return dict(row)
    except (TypeError, ValueError):
        return {}


def _scalar(row):
    if row is None:
        return 0
    if hasattr(row, 'keys'):
        keys = list(row.keys())
        return row[keys[0]] if keys else 0
    try:
        return row[0]
    except (IndexError, KeyError, TypeError):
        return 0


def _as_int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _text(value):
    return str(value or '').strip()


def normalize_soon_days(value):
    """保修临期窗口，收敛到 1–365 天；非法值抛 ``ValueError`` 供视图转 400。"""
    if value in (None, ''):
        return DEFAULT_SOON_DAYS
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise ValueError('soon_days 必须是整数。') from None
    if days < 1 or days > MAX_SOON_DAYS:
        raise ValueError(f'soon_days 必须在 1–{MAX_SOON_DAYS} 之间。')
    return days


def _date_bounds(soon_days, now=None):
    today = (now or datetime.now(timezone.utc)).date()
    return today.isoformat(), (today + timedelta(days=soon_days)).isoformat()


def _group(conn, sql, params=()):
    """执行分组查询，返回 ``{值: 计数}``，跳过空值。"""
    result = {}
    for row in conn.execute(sql, tuple(params)).fetchall():
        item = _row(row)
        key = _text(item.get('key'))
        if not key:
            continue
        result[key] = _as_int(item.get('cnt'))
    return result


def _top(conn, sql, params=(), limit=MAX_GROUP_ITEMS):
    rows = conn.execute(sql, tuple(params)).fetchall()
    items = []
    for row in rows[:limit]:
        item = _row(row)
        key = _text(item.get('key'))
        if not key:
            continue
        items.append({'value': key, 'count': _as_int(item.get('cnt'))})
    return items


def build_summary(conn, soon_days=DEFAULT_SOON_DAYS, now=None):
    """聚合物理资产概览；只返回计数，不含任何资产明细列。"""
    soon_days = normalize_soon_days(soon_days)
    today_str, future_str = _date_bounds(soon_days, now)

    total = _as_int(_scalar(conn.execute(
        'SELECT COUNT(*) AS cnt FROM physical_assets pa',
    ).fetchone()))
    by_type_counts = _group(
        conn,
        "SELECT COALESCE(NULLIF(pa.asset_type, ''), 'other') AS key, "
        'COUNT(*) AS cnt FROM physical_assets pa GROUP BY 1',
    )
    by_status = _group(
        conn,
        "SELECT pa.status AS key, COUNT(*) AS cnt FROM physical_assets pa "
        "WHERE COALESCE(NULLIF(pa.status, ''), '') <> '' GROUP BY 1",
    )
    warranty_soon = _as_int(_scalar(conn.execute(
        'SELECT COUNT(*) AS cnt FROM physical_assets pa '
        "WHERE COALESCE(pa.warranty_expiry, '') <> '' "
        'AND pa.warranty_expiry <= ? AND pa.warranty_expiry >= ?',
        (future_str, today_str),
    ).fetchone()))

    availability_rows = conn.execute(
        f'''SELECT {ONLINE_STATUS_EXPR} AS online_status,
                   {PLATFORM_EXPR} AS platform,
                   {SEVERITY_EXPR} AS severity,
                   COUNT(DISTINCT pa.id) AS cnt
              FROM physical_assets pa
              LEFT JOIN devices d ON d.asset_id = pa.id
             WHERE COALESCE(NULLIF(pa.asset_type, ''), 'other')
                   IN ('network_device', 'server')
             GROUP BY 1, 2, 3''',
        (future_str, today_str),
    ).fetchall()
    by_online_status = {}
    by_platform = {}
    by_severity = {severity: 0 for severity in SEVERITIES}
    for row in availability_rows:
        item = _row(row)
        count = _as_int(item.get('cnt'))
        online_status = _text(item.get('online_status')).lower() or 'unknown'
        platform = _text(item.get('platform')).lower() or 'unknown'
        severity = _text(item.get('severity')).lower()
        by_online_status[online_status] = by_online_status.get(online_status, 0) + count
        by_platform[platform] = by_platform.get(platform, 0) + count
        if severity in by_severity:
            by_severity[severity] += count

    by_vendor = _top(
        conn,
        "SELECT pa.vendor AS key, COUNT(*) AS cnt FROM physical_assets pa "
        "WHERE COALESCE(NULLIF(pa.vendor, ''), '') <> '' "
        'GROUP BY 1 ORDER BY cnt DESC, 1 LIMIT ?',
        (TOP_VENDOR_LIMIT,),
    )
    by_site = _top(
        conn,
        "SELECT COALESCE(NULLIF(s.site_name, ''), NULLIF(s.site_code, ''), "
        "'unassigned') AS key, COUNT(*) AS cnt "
        'FROM physical_assets pa LEFT JOIN sites s ON s.id = pa.site_id '
        'GROUP BY 1 ORDER BY cnt DESC, 1 LIMIT ?',
        (MAX_GROUP_ITEMS,),
    )
    by_department = _top(
        conn,
        "SELECT pa.department AS key, COUNT(*) AS cnt FROM physical_assets pa "
        "WHERE COALESCE(NULLIF(pa.department, ''), '') <> '' "
        'GROUP BY 1 ORDER BY cnt DESC, 1 LIMIT ?',
        (MAX_GROUP_ITEMS,),
    )

    return {
        'total': total,
        'by_type': {
            'server': by_type_counts.get('server', 0),
            'network_device': by_type_counts.get('network_device', 0),
        },
        'by_status': by_status,
        'by_vendor': by_vendor,
        'by_site': by_site,
        'by_department': by_department,
        'by_online_status': by_online_status,
        'by_platform': by_platform,
        'by_severity': by_severity,
        'warranty_expiring_soon': warranty_soon,
        'warranty_soon_days': soon_days,
        'generated_at': (
            (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
        ),
    }
