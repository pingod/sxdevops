"""配置治理：模板版本内容与漂移通知策略。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE config_template_versions
    ADD COLUMN IF NOT EXISTS name text DEFAULT '' NOT NULL;
ALTER TABLE config_template_versions
    ADD COLUMN IF NOT EXISTS content text DEFAULT '' NOT NULL;
ALTER TABLE config_template_versions
    ADD COLUMN IF NOT EXISTS rollback text DEFAULT '' NOT NULL;
ALTER TABLE config_template_versions
    ADD COLUMN IF NOT EXISTS published_by text DEFAULT '' NOT NULL;
CREATE INDEX IF NOT EXISTS idx_template_versions_template
    ON config_template_versions (template_id, created_at);

CREATE TABLE IF NOT EXISTS config_drift_notification_policy (
    id text NOT NULL PRIMARY KEY,
    enabled integer DEFAULT 0 NOT NULL,
    cooldown_minutes integer DEFAULT 360 NOT NULL,
    notify_on_recovery integer DEFAULT 0 NOT NULL,
    updated_by text DEFAULT '' NOT NULL,
    updated_at text DEFAULT '' NOT NULL
);
INSERT INTO config_drift_notification_policy (id) VALUES ('default')
    ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS config_drift_notification_log (
    id text NOT NULL PRIMARY KEY,
    device_id text NOT NULL,
    hostname text DEFAULT '' NOT NULL,
    event_type text DEFAULT 'drifted' NOT NULL,
    notified_at text NOT NULL,
    results_json text DEFAULT '[]' NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_drift_notification_device
    ON config_drift_notification_log (device_id, event_type, notified_at);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_drift_notification_device;
DROP TABLE IF EXISTS config_drift_notification_log;
DROP TABLE IF EXISTS config_drift_notification_policy;
DROP INDEX IF EXISTS idx_template_versions_template;
ALTER TABLE config_template_versions DROP COLUMN IF EXISTS published_by;
ALTER TABLE config_template_versions DROP COLUMN IF EXISTS rollback;
ALTER TABLE config_template_versions DROP COLUMN IF EXISTS content;
ALTER TABLE config_template_versions DROP COLUMN IF EXISTS name;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('netops_core', '0008_config_diff_report_approval'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
