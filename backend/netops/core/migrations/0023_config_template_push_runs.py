"""配置模板直接下发记录。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_config_template_push_runs (
    id text PRIMARY KEY,
    template_id text NOT NULL,
    template_version text NOT NULL DEFAULT '',
    device_id text NOT NULL,
    hostname text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'running',
    parameters_json text NOT NULL DEFAULT '{}',
    rendered_hash text NOT NULL DEFAULT '',
    saved boolean NOT NULL DEFAULT false,
    error text NOT NULL DEFAULT '',
    duration_ms integer NOT NULL DEFAULT 0,
    created_by text NOT NULL DEFAULT '',
    created_at text NOT NULL DEFAULT '',
    finished_at text NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_netops_config_push_runs_template
    ON netops_config_template_push_runs (template_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_netops_config_push_runs_device
    ON netops_config_template_push_runs (device_id, created_at DESC);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_config_template_push_runs;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0022_storage_migration_buckets')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
