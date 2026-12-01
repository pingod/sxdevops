"""LibreNMS 无线控制器缓存与实例同步状态。"""
from django.db import migrations

FORWARD_SQL = """
ALTER TABLE librenms_instances
    ADD COLUMN IF NOT EXISTS wireless_sync_status text NOT NULL DEFAULT 'idle',
    ADD COLUMN IF NOT EXISTS wireless_sync_error_code text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS wireless_sync_error_text text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS wireless_last_synced_at timestamp with time zone,
    ADD COLUMN IF NOT EXISTS wireless_controller_count integer NOT NULL DEFAULT 0;
ALTER TABLE librenms_instances
    ADD CONSTRAINT librenms_instances_wireless_sync_status_check
    CHECK (wireless_sync_status = ANY (ARRAY['idle', 'syncing', 'synced', 'failed']));

CREATE TABLE IF NOT EXISTS librenms_wireless_controllers (
    id text PRIMARY KEY,
    instance_id text NOT NULL,
    native_device_id text NOT NULL,
    hostname text NOT NULL DEFAULT '',
    os_key text NOT NULL DEFAULT '',
    hardware text NOT NULL DEFAULT '',
    version text NOT NULL DEFAULT '',
    native_status text NOT NULL DEFAULT '',
    last_polled_at text NOT NULL DEFAULT '',
    created_at text NOT NULL,
    updated_at text NOT NULL,
    CONSTRAINT librenms_wireless_controllers_instance_id_check CHECK (btrim(instance_id) <> ''),
    CONSTRAINT librenms_wireless_controllers_native_device_id_check CHECK (btrim(native_device_id) <> '')
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_librenms_wireless_controllers_native
    ON librenms_wireless_controllers (instance_id, native_device_id);
CREATE INDEX IF NOT EXISTS idx_librenms_wireless_controllers_os
    ON librenms_wireless_controllers (instance_id, os_key);
"""

REVERSE_SQL = """
DROP INDEX IF EXISTS idx_librenms_wireless_controllers_os;
DROP INDEX IF EXISTS uq_librenms_wireless_controllers_native;
DROP TABLE IF EXISTS librenms_wireless_controllers;
ALTER TABLE librenms_instances
    DROP CONSTRAINT IF EXISTS librenms_instances_wireless_sync_status_check;
ALTER TABLE librenms_instances
    DROP COLUMN IF EXISTS wireless_controller_count,
    DROP COLUMN IF EXISTS wireless_last_synced_at,
    DROP COLUMN IF EXISTS wireless_sync_error_text,
    DROP COLUMN IF EXISTS wireless_sync_error_code,
    DROP COLUMN IF EXISTS wireless_sync_status;
"""


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0017_report_subscriptions_storage_migrations')]

    operations = [migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)]
