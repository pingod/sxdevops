"""SLA 违约通知开关。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_sla_notification_settings (
    id text PRIMARY KEY,
    enabled boolean NOT NULL DEFAULT TRUE,
    updated_by text NOT NULL DEFAULT '',
    updated_at timestamp with time zone NOT NULL DEFAULT now()
);
INSERT INTO netops_sla_notification_settings (id, enabled)
VALUES ('default', TRUE)
ON CONFLICT (id) DO NOTHING;
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_sla_notification_settings;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0015_change_order_collaboration')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
