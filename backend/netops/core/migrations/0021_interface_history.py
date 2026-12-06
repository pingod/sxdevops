"""接口状态与统计历史表。

引擎 ``InventoryRepository`` 与 ``InventorySynchronizer`` 早已写入
``interface_status_history`` / ``interface_statistics_history``，但基线快照
没有这两张表，写入被静默吞掉，历史始终为空。这里补上最小表结构。
"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS interface_status_history (
    id bigserial PRIMARY KEY,
    interface_id text NOT NULL,
    old_status text NOT NULL DEFAULT '',
    new_status text NOT NULL DEFAULT '',
    reason text NOT NULL DEFAULT '',
    ts timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_interface_status_history_interface_time
    ON interface_status_history (interface_id, ts DESC);

CREATE TABLE IF NOT EXISTS interface_statistics_history (
    id bigserial PRIMARY KEY,
    interface_id text NOT NULL,
    rx_bps bigint NOT NULL DEFAULT 0,
    tx_bps bigint NOT NULL DEFAULT 0,
    rx_utilization real NOT NULL DEFAULT 0,
    tx_utilization real NOT NULL DEFAULT 0,
    input_errors bigint NOT NULL DEFAULT 0,
    output_errors bigint NOT NULL DEFAULT 0,
    crc_errors bigint NOT NULL DEFAULT 0,
    drops bigint NOT NULL DEFAULT 0,
    ts timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_interface_statistics_history_interface_time
    ON interface_statistics_history (interface_id, ts DESC);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS interface_statistics_history;
DROP TABLE IF EXISTS interface_status_history;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0020_netops_user_notifications')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
