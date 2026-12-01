"""Playbook 执行关联变更工单。

SxDevOps 在 ``playbook_executions`` 上记录绑定关系，便于在执行记录与
审计中追溯来源工单；上游 NEXORA 通过执行快照保存同样的信息。
"""
from django.db import migrations


FORWARD_SQL = """
ALTER TABLE playbook_executions
    ADD COLUMN IF NOT EXISTS change_order_id text;
ALTER TABLE playbook_executions
    ADD COLUMN IF NOT EXISTS change_order_number text;
CREATE INDEX IF NOT EXISTS ix_playbook_executions_change_order
    ON playbook_executions (change_order_id);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS ix_playbook_executions_change_order;
ALTER TABLE playbook_executions DROP COLUMN IF EXISTS change_order_number;
ALTER TABLE playbook_executions DROP COLUMN IF EXISTS change_order_id;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0002_netops_mfa_verifications'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]