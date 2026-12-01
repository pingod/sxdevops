"""对象迁移任务记录源/目标 Bucket。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE netops_storage_migrations
    ADD COLUMN IF NOT EXISTS source_bucket text NOT NULL DEFAULT '';

ALTER TABLE netops_storage_migrations
    ADD COLUMN IF NOT EXISTS target_bucket text NOT NULL DEFAULT '';
"""

REVERSE_SQL = """
ALTER TABLE netops_storage_migrations DROP COLUMN IF EXISTS source_bucket;
ALTER TABLE netops_storage_migrations DROP COLUMN IF EXISTS target_bucket;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0021_platform_action_templates')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
