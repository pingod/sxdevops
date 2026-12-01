"""平台动作参数模板表。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_platform_action_templates (
    id text PRIMARY KEY,
    name text NOT NULL,
    action_code text NOT NULL,
    platform_code text NOT NULL DEFAULT '',
    parameters_json text NOT NULL DEFAULT '{}',
    description text NOT NULL DEFAULT '',
    created_by text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_netops_platform_action_templates_name
    ON netops_platform_action_templates (name);

CREATE INDEX IF NOT EXISTS idx_netops_platform_action_templates_action
    ON netops_platform_action_templates (action_code, platform_code);

CREATE INDEX IF NOT EXISTS idx_netops_platform_action_templates_creator
    ON netops_platform_action_templates (created_by, updated_at DESC);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_platform_action_templates;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0020_netops_user_notifications')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
