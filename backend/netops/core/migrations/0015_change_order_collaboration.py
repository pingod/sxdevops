"""变更工单协作：审批意见/评论与附件上传人。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS change_order_comments (
    id text PRIMARY KEY,
    order_id text NOT NULL REFERENCES change_orders(id) ON DELETE CASCADE,
    author_id text NOT NULL DEFAULT '',
    author_username text NOT NULL DEFAULT '',
    comment_type text NOT NULL DEFAULT 'comment',
    content text NOT NULL DEFAULT '',
    created_at text NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_change_order_comments_order
    ON change_order_comments (order_id, created_at);
ALTER TABLE change_order_control_sheet_attachments
    ADD COLUMN IF NOT EXISTS uploaded_by text NOT NULL DEFAULT '';
"""

REVERSE_SQL = """
ALTER TABLE change_order_control_sheet_attachments
    DROP COLUMN IF EXISTS uploaded_by;
DROP INDEX IF EXISTS idx_change_order_comments_order;
DROP TABLE IF EXISTS change_order_comments;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0014_cmdb_device_mappings')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
