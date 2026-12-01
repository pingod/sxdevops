"""设备批量导入后台任务。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_device_import_jobs (
    id text PRIMARY KEY,
    status text NOT NULL DEFAULT 'queued',
    filename text NOT NULL DEFAULT '',
    total integer NOT NULL DEFAULT 0,
    created_count integer NOT NULL DEFAULT 0,
    updated_count integer NOT NULL DEFAULT 0,
    skipped_count integer NOT NULL DEFAULT 0,
    failed_count integer NOT NULL DEFAULT 0,
    on_duplicate text NOT NULL DEFAULT 'skip',
    dry_run boolean NOT NULL DEFAULT false,
    errors_json text NOT NULL DEFAULT '[]',
    items_json text NOT NULL DEFAULT '[]',
    created_by text NOT NULL DEFAULT '',
    created_at text NOT NULL DEFAULT '',
    started_at text,
    finished_at text,
    message text NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_netops_device_import_jobs_status
    ON netops_device_import_jobs (status, created_at DESC);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_device_import_jobs;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0023_config_template_push_runs')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
