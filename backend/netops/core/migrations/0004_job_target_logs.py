"""作业目标实时日志。

worker 在领取、完成或失败每个 ``job_targets`` 行时写入一条日志，Web 端按
``seq`` 游标增量读取并推送。表不参与上游 NEXORA schema 快照，属于
SxDevOps 侧新增差量。
"""
from django.db import migrations


FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS job_target_logs (
    id text PRIMARY KEY,
    job_id text NOT NULL,
    target_row_id text NOT NULL DEFAULT '',
    target_id text NOT NULL DEFAULT '',
    stream text NOT NULL DEFAULT 'stdout',
    level text NOT NULL DEFAULT 'info',
    message text NOT NULL,
    created_at text NOT NULL,
    seq bigserial,
    CONSTRAINT job_target_logs_job_id_fkey
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_job_target_logs_job_seq
    ON job_target_logs (job_id, seq);
CREATE INDEX IF NOT EXISTS idx_job_target_logs_target
    ON job_target_logs (job_id, target_row_id, seq);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_job_target_logs_target;
DROP INDEX IF EXISTS idx_job_target_logs_job_seq;
DROP TABLE IF EXISTS job_target_logs;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0003_playbook_execution_change_order'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]