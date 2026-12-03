"""AI 安全网关事件与工单表：支撑出站安全事件审计与响应流程。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS ai_security_events (
    id text PRIMARY KEY,
    request_id text NOT NULL,
    tenant_id text NOT NULL,
    workspace_id text,
    site_id text,
    department text,
    document_scope text,
    user_role text,
    user_id_opaque text,
    policy_version text NOT NULL,
    classification text NOT NULL,
    data_region text NOT NULL,
    decision text NOT NULL,
    disposition text NOT NULL,
    provider_id text,
    model_id text,
    finding_categories_json text NOT NULL DEFAULT '[]',
    payload_bytes integer NOT NULL DEFAULT 0,
    error_code text,
    created_at text NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_security_events_tenant_created
    ON ai_security_events (tenant_id, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_security_events_request
    ON ai_security_events (request_id);
CREATE INDEX IF NOT EXISTS ix_ai_security_events_decision
    ON ai_security_events (tenant_id, decision, created_at);

CREATE TABLE IF NOT EXISTS ai_security_incidents (
    id text PRIMARY KEY,
    tenant_id text NOT NULL,
    task_id text,
    request_id text,
    incident_type text NOT NULL,
    severity text NOT NULL DEFAULT 'high',
    category text NOT NULL,
    evidence_json text NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'open',
    created_at text NOT NULL,
    resolved_at text,
    resolved_by text
);
CREATE INDEX IF NOT EXISTS ix_ai_security_incidents_status
    ON ai_security_incidents (status, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_security_incidents_tenant
    ON ai_security_incidents (tenant_id, status, created_at);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS ai_security_incidents;
DROP TABLE IF EXISTS ai_security_events;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0029_pam_approval_requests')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
