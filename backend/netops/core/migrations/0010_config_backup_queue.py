"""配置备份独立队列：排队、worker 归属、心跳与取消字段。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS queued_at text DEFAULT '' NOT NULL;
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS heartbeat_at text DEFAULT '' NOT NULL;
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS worker_id text DEFAULT '' NOT NULL;
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS cancel_requested integer DEFAULT 0 NOT NULL;
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS cancel_requested_by text DEFAULT '' NOT NULL;
ALTER TABLE config_backup_runs ADD COLUMN IF NOT EXISTS cancel_requested_at text DEFAULT '' NOT NULL;
CREATE INDEX IF NOT EXISTS idx_backup_runs_queue
    ON config_backup_runs (status, queued_at, created_at);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_backup_runs_queue;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS cancel_requested_at;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS cancel_requested_by;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS cancel_requested;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS worker_id;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS heartbeat_at;
ALTER TABLE config_backup_runs DROP COLUMN IF EXISTS queued_at;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0009_config_governance')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
