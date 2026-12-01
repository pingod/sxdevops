"""Playbook 执行审批快照哈希。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE playbook_executions
    ADD COLUMN IF NOT EXISTS approval_snapshot_hash text NOT NULL DEFAULT '';
"""

REVERSE_SQL = """
ALTER TABLE playbook_executions
    DROP COLUMN IF EXISTS approval_snapshot_hash;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0018_librenms_wireless_controllers')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
