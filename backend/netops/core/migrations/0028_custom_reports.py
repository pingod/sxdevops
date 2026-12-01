"""自定义报表定义：保存数据集、列与筛选条件。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_custom_reports (
    id text PRIMARY KEY,
    name text NOT NULL,
    description text NOT NULL DEFAULT '',
    dataset text NOT NULL DEFAULT 'devices',
    columns_json text NOT NULL DEFAULT '[]',
    filters_json text NOT NULL DEFAULT '{}',
    owner_id text NOT NULL DEFAULT '',
    shared smallint NOT NULL DEFAULT 0,
    created_at text NOT NULL DEFAULT '',
    updated_at text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_netops_custom_reports_updated
    ON netops_custom_reports (updated_at);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_custom_reports;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0027_tacacs_collection')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]