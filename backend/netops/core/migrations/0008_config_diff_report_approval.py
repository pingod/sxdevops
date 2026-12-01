"""Diff 报告审批字段。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS approval_status text DEFAULT 'pending' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS approval_note text DEFAULT '' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS approved_by text DEFAULT '' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS approved_at text DEFAULT '' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS rejected_by text DEFAULT '' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS rejected_at text DEFAULT '' NOT NULL;
ALTER TABLE config_diff_reports
    ADD COLUMN IF NOT EXISTS rejected_reason text DEFAULT '' NOT NULL;
CREATE INDEX IF NOT EXISTS idx_diff_reports_approval
    ON config_diff_reports (approval_status, generated_at);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_diff_reports_approval;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS rejected_reason;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS rejected_at;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS rejected_by;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS approved_at;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS approved_by;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS approval_note;
ALTER TABLE config_diff_reports DROP COLUMN IF EXISTS approval_status;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('netops_core', '0007_playbook_execution_guards'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
