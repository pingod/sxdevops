"""库存总量概览（只读）。

对齐引擎 ``interfaces.api_get_inventory_summary`` 的口径：设备总数、接口
总数、运行中的接口数、其余接口数与 CRC 错误累计。引擎端点直接读
``interfaces.crc_errors``，但本仓库的 nexora schema 没有这一列；这里改为
汇总 ``interface_telemetry_1m.fcs_sum``（FCS/CRC 错误增量），语义一致且
不会因缺列报错。

只做聚合计数，不返回任何设备或接口明细列，因此不会带出管理 IP、MAC、
凭据引用或厂商原始异常。
"""
from __future__ import annotations

from datetime import datetime, timezone

UP_STATUS_EXPR = "LOWER(TRIM(COALESCE(oper_status, ''))) = 'up'"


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
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return 0


def build_summary(conn, now=None):
    """聚合设备与接口计数；只返回计数，不含任何明细列。"""
    devices_count = _as_int(_scalar(conn.execute(
        'SELECT COUNT(*) AS cnt FROM devices',
    ).fetchone()))
    interfaces_count = _as_int(_scalar(conn.execute(
        'SELECT COUNT(*) AS cnt FROM interfaces',
    ).fetchone()))
    interfaces_up_count = _as_int(_scalar(conn.execute(
        f'SELECT COUNT(*) AS cnt FROM interfaces WHERE {UP_STATUS_EXPR}',
    ).fetchone()))
    total_crc_errors = _as_int(_scalar(conn.execute(
        'SELECT SUM(COALESCE(fcs_sum, 0)) AS cnt FROM interface_telemetry_1m',
    ).fetchone()))

    interfaces_up_count = max(0, min(interfaces_up_count, interfaces_count))
    return {
        'devices_count': devices_count,
        'interfaces_count': interfaces_count,
        'interfaces_up_count': interfaces_up_count,
        'interfaces_down_count': max(0, interfaces_count - interfaces_up_count),
        'total_crc_errors': total_crc_errors,
        'generated_at': (
            (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat()
        ),
    }
