"""配置备份存储用途的默认绑定。

NEXORA 的 data migration 会插入这两条记录，schema 快照只包含表结构，因此
在新库上补一次幂等 seed；否则首次备份会报 “Storage usage configuration was not found”。
"""
from django.db import migrations

SEED_SQL = """
INSERT INTO storage_usage_bindings
    (purpose, provider_mode, provider_id, bucket_override, key_prefix, updated_at)
VALUES
    ('config_backup', 'default', NULL, NULL, 'config', CURRENT_TIMESTAMP::TEXT),
    ('pam_recording', 'default', NULL, NULL, 'pam', CURRENT_TIMESTAMP::TEXT)
ON CONFLICT (purpose) DO NOTHING;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0001_nexora_schema')]

    operations = [
        migrations.RunSQL(SEED_SQL, reverse_sql=migrations.RunSQL.noop),
    ]