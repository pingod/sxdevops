"""CMDB 配置项与 nexora.devices 的映射表。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS cmdb_device_mappings (
    id text PRIMARY KEY,
    cmdb_ci_id text NOT NULL,
    cmdb_ci_name text NOT NULL DEFAULT '',
    cmdb_ci_type text NOT NULL DEFAULT '',
    nexora_device_id text NOT NULL,
    nexora_hostname text NOT NULL DEFAULT '',
    nexora_ip_address text NOT NULL DEFAULT '',
    match_method text NOT NULL DEFAULT 'manual',
    source text NOT NULL DEFAULT 'import',
    created_by text NOT NULL DEFAULT '',
    created_at text NOT NULL,
    updated_at text NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cmdb_device_mappings_ci
    ON cmdb_device_mappings (cmdb_ci_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_cmdb_device_mappings_device
    ON cmdb_device_mappings (nexora_device_id);
CREATE INDEX IF NOT EXISTS idx_cmdb_device_mappings_type
    ON cmdb_device_mappings (cmdb_ci_type);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_cmdb_device_mappings_type;
DROP INDEX IF EXISTS idx_cmdb_device_mappings_device;
DROP INDEX IF EXISTS idx_cmdb_device_mappings_ci;
DROP TABLE IF EXISTS cmdb_device_mappings;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0013_reconciliation_ignore_rules')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
