"""PAM 命令审批请求表：支持 CONFIRM 命令的申请、MFA 复核与决定记录。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS pam_approval_requests (
    id text PRIMARY KEY,
    tenant_id text NOT NULL,
    session_id text,
    command_event_id text,
    requester_id text NOT NULL,
    approver_id text,
    state text NOT NULL DEFAULT 'pending',
    reason text NOT NULL DEFAULT '',
    mfa_verified integer NOT NULL DEFAULT 0,
    expires_at text,
    decided_at text,
    decision_note text,
    created_at text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pam_approval_requests_tenant_state
    ON pam_approval_requests (tenant_id, state);
CREATE INDEX IF NOT EXISTS idx_pam_approval_requests_session
    ON pam_approval_requests (session_id);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS pam_approval_requests;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0028_custom_reports')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
