"""告警规则默认设置行：供规则变更历史外键引用。"""
from django.db import migrations

FORWARD_SQL = """
INSERT INTO alert_rule_settings (
    id, interface_down_enabled, interface_util_threshold, cpu_threshold, memory_threshold,
    aggregation_mode, notification_repeat_window_seconds,
    notify_on_active, notify_on_recovery, notify_on_reopen_after_maintenance,
    updated_by, updated_at
) VALUES (
    'default', 1, 85, 90, 90,
    'dedupe_key', 120,
    1, 1, 1,
    'system', to_char(now() at time zone 'utc', 'YYYY-MM-DD"T"HH24:MI:SS.US"+00:00"')
)
ON CONFLICT (id) DO NOTHING;
"""

REVERSE_SQL = """
DELETE FROM alert_rule_history WHERE settings_id = 'default';
DELETE FROM alert_rule_settings WHERE id = 'default';
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0010_config_backup_queue')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
