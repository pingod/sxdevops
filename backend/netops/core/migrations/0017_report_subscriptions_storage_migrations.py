"""报表订阅、对象迁移任务与非 S3 存储 Provider。

存储 Provider 的 ``backend`` 约束原先只允许 ``s3``；本迁移放开为
``s3``/``local``，并新增报表订阅、订阅执行记录与对象迁移任务三张表。
"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE storage_provider_configs
    DROP CONSTRAINT IF EXISTS storage_provider_configs_backend_chk;
ALTER TABLE storage_provider_configs
    ADD CONSTRAINT storage_provider_configs_backend_chk
    CHECK (backend IN ('s3', 'local'));

CREATE TABLE IF NOT EXISTS netops_report_subscriptions (
    id text PRIMARY KEY,
    name text NOT NULL,
    range text NOT NULL DEFAULT '7d',
    format text NOT NULL DEFAULT 'csv',
    cadence text NOT NULL DEFAULT 'daily',
    schedule_hour integer NOT NULL DEFAULT 9,
    schedule_minute integer NOT NULL DEFAULT 0,
    weekday integer NOT NULL DEFAULT 1,
    recipients_json text NOT NULL DEFAULT '[]',
    channels_json text NOT NULL DEFAULT '[]',
    enabled boolean NOT NULL DEFAULT TRUE,
    last_run_at timestamp with time zone,
    last_status text NOT NULL DEFAULT '',
    last_error text NOT NULL DEFAULT '',
    created_by text NOT NULL DEFAULT '',
    created_at timestamp with time zone NOT NULL DEFAULT now(),
    updated_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT netops_report_subscriptions_range_chk
        CHECK (range IN ('7d', '30d')),
    CONSTRAINT netops_report_subscriptions_format_chk
        CHECK (format IN ('csv', 'html', 'json')),
    CONSTRAINT netops_report_subscriptions_cadence_chk
        CHECK (cadence IN ('daily', 'weekly')),
    CONSTRAINT netops_report_subscriptions_hour_chk
        CHECK (schedule_hour BETWEEN 0 AND 23 AND schedule_minute BETWEEN 0 AND 59),
    CONSTRAINT netops_report_subscriptions_weekday_chk
        CHECK (weekday BETWEEN 1 AND 7)
);

CREATE TABLE IF NOT EXISTS netops_report_subscription_runs (
    id text PRIMARY KEY,
    subscription_id text NOT NULL,
    subscription_name text NOT NULL DEFAULT '',
    trigger text NOT NULL DEFAULT 'schedule',
    scheduled_for timestamp with time zone NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    range text NOT NULL DEFAULT '7d',
    format text NOT NULL DEFAULT 'csv',
    recipients_json text NOT NULL DEFAULT '[]',
    channels_json text NOT NULL DEFAULT '[]',
    attempts integer NOT NULL DEFAULT 0,
    max_attempts integer NOT NULL DEFAULT 3,
    next_retry_at timestamp with time zone,
    object_key text NOT NULL DEFAULT '',
    summary_json text NOT NULL DEFAULT '{}',
    error text NOT NULL DEFAULT '',
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT netops_report_runs_status_chk
        CHECK (status IN ('pending', 'running', 'success', 'failed', 'cancelled'))
);

CREATE UNIQUE INDEX IF NOT EXISTS netops_report_runs_schedule_uniq
    ON netops_report_subscription_runs (subscription_id, scheduled_for);
CREATE INDEX IF NOT EXISTS netops_report_runs_due_idx
    ON netops_report_subscription_runs (status, next_retry_at, created_at);

CREATE TABLE IF NOT EXISTS netops_storage_migrations (
    id text PRIMARY KEY,
    name text NOT NULL DEFAULT '',
    source_provider_id text NOT NULL,
    source_provider_name text NOT NULL DEFAULT '',
    target_provider_id text NOT NULL,
    target_provider_name text NOT NULL DEFAULT '',
    prefix text NOT NULL DEFAULT '',
    target_prefix text NOT NULL DEFAULT '',
    overwrite boolean NOT NULL DEFAULT FALSE,
    verify boolean NOT NULL DEFAULT TRUE,
    status text NOT NULL DEFAULT 'pending',
    total_objects integer NOT NULL DEFAULT 0,
    processed integer NOT NULL DEFAULT 0,
    copied integer NOT NULL DEFAULT 0,
    skipped integer NOT NULL DEFAULT 0,
    failed integer NOT NULL DEFAULT 0,
    verification_mismatches integer NOT NULL DEFAULT 0,
    total_bytes bigint NOT NULL DEFAULT 0,
    copied_bytes bigint NOT NULL DEFAULT 0,
    last_object text NOT NULL DEFAULT '',
    error text NOT NULL DEFAULT '',
    created_by text NOT NULL DEFAULT '',
    created_at timestamp with time zone NOT NULL DEFAULT now(),
    started_at timestamp with time zone,
    finished_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL DEFAULT now(),
    CONSTRAINT netops_storage_migrations_status_chk
        CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled'))
);

CREATE INDEX IF NOT EXISTS netops_storage_migrations_created_idx
    ON netops_storage_migrations (created_at DESC);
"""

REVERSE_SQL = """
DROP TABLE IF EXISTS netops_storage_migrations;
DROP TABLE IF EXISTS netops_report_subscription_runs;
DROP TABLE IF EXISTS netops_report_subscriptions;

ALTER TABLE storage_provider_configs
    DROP CONSTRAINT IF EXISTS storage_provider_configs_backend_chk;
ALTER TABLE storage_provider_configs
    ADD CONSTRAINT storage_provider_configs_backend_chk
    CHECK (backend = 's3');
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0016_sla_notification_settings')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
