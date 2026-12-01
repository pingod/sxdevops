"""作业中心脚本执行：在 ``jobs`` 上记录绑定的脚本与内容快照。

脚本库本身仍在 ``scripts`` 表；作业只保存 ``script_id`` 与创建时的
SHA-256，执行前复核内容未被替换。
"""
from django.db import migrations


FORWARD_SQL = """
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS script_id text;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS script_sha256 text;
"""

REVERSE_SQL = """
ALTER TABLE jobs DROP COLUMN IF EXISTS script_sha256;
ALTER TABLE jobs DROP COLUMN IF EXISTS script_id;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0004_job_target_logs'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]