"""TACACS 记账日志自动采集：记录去重状态与增量读取偏移。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS pam_tacacs_accounting_records (
    id text PRIMARY KEY,
    tenant_id text NOT NULL DEFAULT '',
    source text NOT NULL DEFAULT '',
    line_hash text NOT NULL,
    occurred_at text NOT NULL DEFAULT '',
    host text NOT NULL DEFAULT '',
    username text NOT NULL DEFAULT '',
    tty text NOT NULL DEFAULT '',
    record_type text NOT NULL DEFAULT '',
    action text NOT NULL DEFAULT '',
    task_id text NOT NULL DEFAULT '',
    state text NOT NULL DEFAULT 'unmatched',
    command_event_id text NOT NULL DEFAULT '',
    reconciliation_id text NOT NULL DEFAULT '',
    details_json text NOT NULL DEFAULT '{}',
    raw_safe text NOT NULL DEFAULT '',
    created_at text NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_pam_tacacs_accounting_line
    ON pam_tacacs_accounting_records (line_hash);
CREATE INDEX IF NOT EXISTS idx_pam_tacacs_accounting_time
    ON pam_tacacs_accounting_records (occurred_at);
CREATE INDEX IF NOT EXISTS idx_pam_tacacs_accounting_state
    ON pam_tacacs_accounting_records (state);

CREATE TABLE IF NOT EXISTS pam_tacacs_collector_state (
    source text PRIMARY KEY,
    offset_bytes bigint NOT NULL DEFAULT 0,
    lines_read bigint NOT NULL DEFAULT 0,
    last_run_at text NOT NULL DEFAULT '',
    last_result_json text NOT NULL DEFAULT '{}'
);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS pam_tacacs_collector_state;
DROP TABLE IF EXISTS pam_tacacs_accounting_records;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0026_pam_upload_sessions')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]