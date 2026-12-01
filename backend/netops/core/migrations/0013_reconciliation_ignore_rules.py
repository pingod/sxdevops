"""对账忽略规则：把重复出现的发现按签名静默，并保留规则来源与原因。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS reconciliation_ignore_rules (
    id text PRIMARY KEY,
    finding_type text NOT NULL,
    target_type text NOT NULL DEFAULT '',
    target_id text NOT NULL DEFAULT '',
    site_id text NOT NULL DEFAULT '',
    tenant_id text NOT NULL DEFAULT 'tenant-default',
    reason text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'active',
    created_by text NOT NULL DEFAULT '',
    created_at text NOT NULL,
    updated_at text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reconciliation_ignore_rules_signature
    ON reconciliation_ignore_rules (finding_type, target_type, target_id, status);
CREATE INDEX IF NOT EXISTS idx_reconciliation_ignore_rules_scope
    ON reconciliation_ignore_rules (tenant_id, site_id, status);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_reconciliation_ignore_rules_scope;
DROP INDEX IF EXISTS idx_reconciliation_ignore_rules_signature;
DROP TABLE IF EXISTS reconciliation_ignore_rules;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0012_capacity_plan_snapshots')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
