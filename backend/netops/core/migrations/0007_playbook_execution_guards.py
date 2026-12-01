"""Playbook 关联变更工单：MFA 验证记录与命令比对结果。"""
from django.db import migrations


FORWARD_SQL = """
ALTER TABLE playbook_executions
    ADD COLUMN IF NOT EXISTS mfa_verified_at text DEFAULT '' NOT NULL;
ALTER TABLE playbook_executions
    ADD COLUMN IF NOT EXISTS command_check_json text DEFAULT '{}' NOT NULL;
"""

REVERSE_SQL = """
ALTER TABLE playbook_executions DROP COLUMN IF EXISTS command_check_json;
ALTER TABLE playbook_executions DROP COLUMN IF EXISTS mfa_verified_at;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0006_inspection_correlation_rules_priority'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]
