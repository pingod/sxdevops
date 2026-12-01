"""网络运维站内消息表。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS netops_user_notifications (
    id text PRIMARY KEY,
    user_id text NOT NULL,
    category text NOT NULL DEFAULT 'system',
    title text NOT NULL,
    body text NOT NULL DEFAULT '',
    link text NOT NULL DEFAULT '',
    ref_type text NOT NULL DEFAULT '',
    ref_id text NOT NULL DEFAULT '',
    dedupe_key text NOT NULL DEFAULT '',
    read_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_netops_user_notifications_user_time
    ON netops_user_notifications (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_netops_user_notifications_user_unread
    ON netops_user_notifications (user_id, read_at);

CREATE UNIQUE INDEX IF NOT EXISTS uq_netops_user_notifications_dedupe
    ON netops_user_notifications (user_id, dedupe_key)
    WHERE dedupe_key <> '';
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_user_notifications;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0019_playbook_approval_snapshot')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
