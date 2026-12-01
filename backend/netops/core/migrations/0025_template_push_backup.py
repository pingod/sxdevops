"""配置模板下发的备份快照与回滚结果。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE netops_config_template_push_runs
    ADD COLUMN IF NOT EXISTS backup_snapshot_id text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS rollback_status text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS diff_added integer NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS diff_removed integer NOT NULL DEFAULT 0;
"""

REVERSE_SQL = """
ALTER TABLE netops_config_template_push_runs
    DROP COLUMN IF EXISTS backup_snapshot_id,
    DROP COLUMN IF EXISTS rollback_status,
    DROP COLUMN IF EXISTS diff_added,
    DROP COLUMN IF EXISTS diff_removed;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0024_device_import_jobs')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
