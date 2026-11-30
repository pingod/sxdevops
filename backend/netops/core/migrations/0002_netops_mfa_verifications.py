"""记录 MFA 最近验证窗口，供 break-glass 等高风险动作复核。

这是 SxDevOps 引入的桥接表，不属于上游 NEXORA 快照；TOTP 密钥
与防重放时间步仍存放在引擎的 ``users`` / ``config_approval_mfa_steps``。
"""
from django.db import migrations


FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_mfa_verifications (
    user_id text PRIMARY KEY,
    username text NOT NULL DEFAULT '',
    verified_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_netops_mfa_verifications_expires
    ON netops_mfa_verifications (expires_at);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_mfa_verifications;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('netops_core', '0001_nexora_schema'),
    ]

    operations = [
        migrations.RunSQL(
            sql=FORWARD_SQL,
            reverse_sql=REVERSE_SQL,
            state_operations=[],
        ),
    ]