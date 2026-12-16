"""上游 NEXORA schema 增量迁移 m0348–m0370。

vendored 引擎自带的迁移模块按原顺序执行；这里只提供从 Django 游标到
上游 ``?`` 占位符与元组行访问的薄适配层。迁移整体在 Django 事务内执行。
"""
from django.db import migrations

from netops.engine.database.migrations import (
    m0348_user_ai_copilot_grant,
    m0349_ai_message_scope_fingerprint,
    m0350_ai_provider_proxy_auth,
    m0351_spatial_locations_foundation,
    m0352_spatial_plans_and_layouts,
    m0353_fiber_resources_and_tracing,
    m0354_spatial_layout_facility_types,
    m0355_spatial_layout_fiber_tray,
    m0356_snmp_collection_timeout,
    m0357_stack_member_rack_placements,
    m0358_pam_access_endpoints,
    m0359_outbound_probe_packet_counts,
    m0360_wan_endpoint_role_context,
    m0361_wan_endpoint_measurement_samples,
    m0362_wan_probe_executor_context,
    m0363_wan_logical_services,
    m0364_wan_service_schema_repair,
    m0365_recover_renamed_default_site,
    m0366_outbound_probe_unknown_measurements,
    m0367_wan_probe_queue,
    m0368_wan_nqa_results,
    m0369_wan_nqa_h3c_adapter,
    m0370_wan_circuit_archived_at,
)

MIGRATIONS = (
    m0348_user_ai_copilot_grant,
    m0349_ai_message_scope_fingerprint,
    m0350_ai_provider_proxy_auth,
    m0351_spatial_locations_foundation,
    m0352_spatial_plans_and_layouts,
    m0353_fiber_resources_and_tracing,
    m0354_spatial_layout_facility_types,
    m0355_spatial_layout_fiber_tray,
    m0356_snmp_collection_timeout,
    m0357_stack_member_rack_placements,
    m0358_pam_access_endpoints,
    m0359_outbound_probe_packet_counts,
    m0360_wan_endpoint_role_context,
    m0361_wan_endpoint_measurement_samples,
    m0362_wan_probe_executor_context,
    m0363_wan_logical_services,
    m0364_wan_service_schema_repair,
    m0365_recover_renamed_default_site,
    m0366_outbound_probe_unknown_measurements,
    m0367_wan_probe_queue,
    m0368_wan_nqa_results,
    m0369_wan_nqa_h3c_adapter,
    m0370_wan_circuit_archived_at,
)


class _MigrationCursor:
    """上游迁移期望 DB-API 游标：``execute`` 返回自身且使用 ``?`` 占位符。"""

    def __init__(self, cursor):
        self._cursor = cursor

    def execute(self, sql, params=None):
        if params is None:
            self._cursor.execute(sql)
        else:
            self._cursor.execute(sql.replace('?', '%s'), params)
        return self

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()


def apply_upstream_migrations(apps, schema_editor):
    del apps
    connection = schema_editor.connection
    if connection.vendor != 'postgresql':
        raise RuntimeError('NEXORA m0348-m0370 迁移仅支持 PostgreSQL')
    with connection.cursor() as cursor:
        wrapped = _MigrationCursor(cursor)
        for module in MIGRATIONS:
            module.upgrade(wrapped, True)


class Migration(migrations.Migration):
    dependencies = [('netops_core', '0032_interface_history')]

    operations = [
        migrations.RunPython(apply_upstream_migrations, migrations.RunPython.noop),
    ]
