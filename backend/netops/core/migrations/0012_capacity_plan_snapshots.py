"""容量规划快照：保存容量总览、风险评分与趋势所需的日汇总。

引擎基线已有按设备/接口保存的 ``capacity_snapshots``，这里使用独立表
``capacity_plan_snapshots`` 保存整网容量规划快照，两者互不影响。
"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS capacity_plan_snapshots (
    id text PRIMARY KEY,
    snapshot_date text NOT NULL,
    captured_at text NOT NULL,
    source text NOT NULL DEFAULT 'manual',
    created_by text NOT NULL DEFAULT '',
    summary_json text NOT NULL DEFAULT '{}',
    payload_json text NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_capacity_plan_snapshots_date
    ON capacity_plan_snapshots (snapshot_date, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_capacity_plan_snapshots_source
    ON capacity_plan_snapshots (snapshot_date, source);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_capacity_plan_snapshots_source;
DROP INDEX IF EXISTS idx_capacity_plan_snapshots_date;
DROP TABLE IF EXISTS capacity_plan_snapshots;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0011_alert_rule_settings_default')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
