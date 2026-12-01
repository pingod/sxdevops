"""PAM 分片上传会话：支持断点续传与目录上传的授权与进度。"""
from django.db import migrations

FORWARD_SQL = """
CREATE TABLE IF NOT EXISTS pam_upload_sessions (
    id text PRIMARY KEY,
    token_hash text NOT NULL,
    session_id text NOT NULL,
    actor_id text NOT NULL DEFAULT '',
    file_name text NOT NULL,
    remote_path text NOT NULL,
    total_size bigint NOT NULL DEFAULT 0,
    received_bytes bigint NOT NULL DEFAULT 0,
    mfa_verified smallint NOT NULL DEFAULT 0,
    state text NOT NULL DEFAULT 'active',
    created_at text NOT NULL DEFAULT '',
    updated_at text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_pam_upload_sessions_session
    ON pam_upload_sessions (session_id);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS pam_upload_sessions;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0025_template_push_backup')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]