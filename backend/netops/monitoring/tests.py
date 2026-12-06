"""Wave 3 监控、告警、拓扑、WAN 与容量的单元测试（不访问 nexora 数据库）。"""
import json
import os
import tempfile
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import (
    alert_config_service, alert_service, capacity_history_service, capacity_service,
    collector_compile_service, incident_aggregation, incident_service,
    notification_channels, services, snmp_service, telemetry_publish_service,
    topology_overrides, topology_service, wan_line_ops, wan_ops,
)
from netops.core import notification_settings
from netops.monitoring.urls import router


class MonitoringRouteTests(SimpleTestCase):
    def test_monitoring_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {
            'monitoring', 'alerts', 'incidents', 'topology', 'wan-links', 'capacity',
            'telemetry', 'alert-config', 'notification-channels', 'wan-correlations',
            'wan-link-groups', 'wan-reports', 'outbound-probes', 'metrics',
            'collection-plans', 'alert-email-profiles',
        })


class MonitoringSummaryTests(SimpleTestCase):
    def test_interface_summary_counts_up_down_and_high_utilization(self):
        devices = [
            {
                'interface_data': [
                    {'status': 'up', 'bw_in_pct': 90, 'bw_out_pct': 10, 'in_bps': 100, 'out_bps': 50},
                    {'status': 'down', 'bw_in_pct': 0, 'bw_out_pct': 0, 'in_bps': 0, 'out_bps': 0},
                ],
            },
            {
                'interface_data': [
                    {'status': 'up', 'bw_in_pct': 10, 'bw_out_pct': 20, 'in_bps': 25, 'out_bps': 25},
                ],
            },
        ]
        summary = services._interface_summary(devices)
        self.assertEqual(summary['total'], 3)
        self.assertEqual(summary['up'], 2)
        self.assertEqual(summary['down'], 1)
        self.assertEqual(summary['high_utilization'], 1)
        self.assertEqual(summary['in_bps'], 125)
        self.assertEqual(summary['out_bps'], 75)


class AlertFilterTests(SimpleTestCase):
    def test_severity_and_open_status_build_expected_placeholders(self):
        where, values = alert_service._where({'severity': 'critical,major', 'status': 'open'})
        self.assertIn('ae.severity IN (?,?)', where)
        self.assertIn("COALESCE(ae.resolved_at, '') = ''", where)
        self.assertEqual(values, ['critical', 'major'])

    def test_keyword_matches_title_message_and_device(self):
        where, values = alert_service._where({'keyword': 'core'})
        self.assertIn('ae.title', where)
        self.assertIn('d.hostname', where)
        self.assertEqual(values, ['%core%'] * 4)

    def test_resolved_status_uses_resolved_at(self):
        where, values = alert_service._where({'status': 'resolved'})
        self.assertIn("COALESCE(ae.resolved_at, '') <> ''", where)
        self.assertEqual(values, [])


class CapacityTests(SimpleTestCase):
    def test_percentile_interpolates(self):
        self.assertEqual(capacity_service._percentile([], 0.95), 0.0)
        self.assertEqual(capacity_service._percentile([10, 20], 0.5), 15.0)
        self.assertEqual(capacity_service._percentile([5], 0.95), 5)

    def test_chassis_spec_uses_physical_interfaces(self):
        spec = capacity_service._chassis_spec(
            {'ports_count': 1, 'ports_bandwidth_gbps': 1, 'switching_capacity_gbps': 2},
            [
                {'name': 'GigabitEthernet0/1', 'speed_mbps': 1000},
                {'name': 'Loopback0', 'speed_mbps': 0},
            ],
        )
        self.assertEqual(spec['ports_count'], 1)
        self.assertEqual(spec['ports_bandwidth_gbps'], 1.0)
        self.assertEqual(spec['switching_capacity_gbps'], 2.0)
        self.assertFalse(spec['is_blocking'])


class FakeCursor:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class LayoutTests(SimpleTestCase):
    class Conn:
        def __init__(self):
            self.sql = ''
            self.params = ()
            self.committed = False

        def execute(self, sql, params=()):
            self.sql = sql
            self.params = params
            return FakeCursor(None)

        def commit(self):
            self.committed = True

    def test_save_layout_rejects_non_object(self):
        with self.assertRaisesRegex(ValueError, '布局'):
            topology_service.save_layout(self.Conn(), 'sx-tester', {'layout': []})

    def test_save_layout_upserts_and_commits(self):
        conn = self.Conn()
        result = topology_service.save_layout(
            conn, 'sx-tester', {'layout': {'node-1': {'x': 1, 'y': 2}}},
        )
        self.assertIn('ON CONFLICT(user_id)', conn.sql)
        self.assertTrue(conn.committed)
        self.assertEqual(result['user_id'], 'sx-tester')
        self.assertEqual(result['layout']['node-1'], {'x': 1, 'y': 2})

MODULES = [
    {'id': 'module-if', 'module_key': 'if_mib', 'display_name': 'IF-MIB', 'enabled': 1},
    {'id': 'module-sys', 'module_key': 'system', 'display_name': 'System', 'enabled': 0},
]
VARIANTS = [
    {'id': 'variant-if', 'module_id': 'module-if', 'variant_key': 'if_std', 'enabled': 1},
    {'id': 'variant-sys', 'module_id': 'module-sys', 'variant_key': 'sys_std', 'enabled': 1},
]


class SnmpPlanValidationTests(SimpleTestCase):
    def test_plan_config_requires_at_least_one_module(self):
        with self.assertRaisesRegex(ValueError, '至少选择一个'):
            snmp_service.validate_plan_config({'modules': []}, MODULES, VARIANTS)

    def test_plan_config_rejects_unknown_module(self):
        with self.assertRaisesRegex(ValueError, '不存在'):
            snmp_service.validate_plan_config(
                {'modules': [{'module': 'unknown'}]}, MODULES, VARIANTS,
            )

    def test_plan_config_rejects_disabled_module(self):
        with self.assertRaisesRegex(ValueError, '未启用'):
            snmp_service.validate_plan_config(
                {'modules': [{'module': 'system'}]}, MODULES, VARIANTS,
            )

    def test_plan_config_rejects_variant_from_other_module(self):
        with self.assertRaisesRegex(ValueError, '不属于模块'):
            snmp_service.validate_plan_config(
                {'modules': [{'module': 'if_mib', 'variant': 'sys_std'}]},
                MODULES, VARIANTS,
            )

    def test_plan_config_rejects_scrape_timeout_not_shorter_than_interval(self):
        with self.assertRaisesRegex(ValueError, '必须小于'):
            snmp_service.validate_plan_config(
                {'modules': [{'module': 'if_mib', 'interval': 30, 'scrape_timeout': 30}]},
                MODULES, VARIANTS,
            )

    def test_plan_config_normalizes_module_selection(self):
        config = snmp_service.validate_plan_config(
            {'modules': [{'module_key': 'if_mib', 'variant_key': 'if_std', 'interval': 60}]},
            MODULES, VARIANTS,
        )
        self.assertEqual(config['modules'][0]['module'], 'if_mib')
        self.assertEqual(config['modules'][0]['variant'], 'if_std')
        self.assertTrue(config['modules'][0]['enabled'])

    def test_normalize_plan_payload_requires_name(self):
        with self.assertRaisesRegex(ValueError, '名称'):
            snmp_service.normalize_plan_payload(
                {'name': '  ', 'config': {'modules': [{'module': 'if_mib'}]}},
                MODULES, VARIANTS,
            )


class SnmpPlanPreviewTests(SimpleTestCase):
    def _plan(self, modules):
        return {'modules': modules}

    def test_preview_counts_matched_and_unmatched_devices(self):
        devices = [
            {'id': 'd1', 'hostname': 'core-1', 'vendor': 'Huawei', 'platform': 'vrp', 'status': 'online'},
            {'id': 'd2', 'hostname': 'core-2', 'vendor': 'Cisco', 'platform': 'iosxe', 'status': 'online'},
        ]
        preview = snmp_service.build_plan_preview(
            self._plan([{'module': 'if_mib', 'variant': 'if_std'}]),
            devices, MODULES, VARIANTS,
        )
        self.assertEqual(preview['coverage']['target_count'], 2)
        self.assertEqual(preview['coverage']['online_devices'], 2)
        self.assertEqual(preview['coverage']['unmatched_online_devices'], 0)
        self.assertEqual(preview['coverage']['variant_hits'], {'if_std': 2})

    def test_preview_respects_vendor_selector(self):
        devices = [
            {'id': 'd1', 'hostname': 'hw-1', 'vendor': 'Huawei', 'platform': 'vrp'},
            {'id': 'd2', 'hostname': 'cs-1', 'vendor': 'Cisco', 'platform': 'iosxe'},
        ]
        preview = snmp_service.build_plan_preview(
            self._plan([{'module': 'if_mib', 'variant': 'if_std', 'vendor': 'Huawei'}]),
            devices, MODULES, VARIANTS,
        )
        self.assertEqual(preview['coverage']['target_count'], 1)
        self.assertEqual(preview['coverage']['unmatched_online_devices'], 1)
        self.assertEqual(preview['devices'][0]['hostname'], 'hw-1')

    def test_preview_skips_disabled_entries(self):
        devices = [
            {'id': 'd1', 'hostname': 'core-1', 'vendor': 'Huawei', 'platform': 'vrp'},
        ]
        preview = snmp_service.build_plan_preview(
            self._plan([{'module': 'if_mib', 'variant': 'if_std', 'enabled': False}]),
            devices, MODULES, VARIANTS,
        )
        self.assertEqual(preview['coverage']['target_count'], 0)
        self.assertEqual(preview['coverage']['unmatched_online_devices'], 1)


class VariantCursor:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows or []
        self.rowcount = 1

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class VariantConn:
    """按 SQL 分支返回内存数据的假连接，覆盖变体 CRUD 的读写路径。"""

    def __init__(self):
        self.modules = {
            'module-if': {
                'id': 'module-if', 'module_key': 'if_mib', 'display_name': 'IF-MIB',
                'enabled': 1, 'built_in': 0,
            },
        }
        self.variants = {
            'variant-if': {
                'id': 'variant-if', 'module_id': 'module-if', 'variant_key': 'if_std',
                'display_name': '标准接口', 'status': 'PUBLISHED', 'enabled': 1,
                'max_repetitions': 25, 'retries': 2, 'request_timeout_ms': 3000,
                'scrape_timeout_ms': 20000, 'supported_models': '["S5735"]',
                'supported_version_scope': '[]', 'verified_models': '[]',
                'verified_versions': '[]', 'mib_bundle_id': '', 'mib_hash': '',
                'supported_platforms': '[]', 'oid_config_json': '{}',
                'created_at': '2026-01-01T00:00:00+00:00',
                'updated_at': '2026-01-01T00:00:00+00:00',
            },
        }
        self.plans = []
        self.assignments = 0
        self.committed = False
        self.rolled_back = False
        self.last_sql = ''

    def execute(self, sql, params=()):
        self.last_sql = sql
        text = ' '.join(sql.split())
        if text.startswith('SELECT * FROM snmp_modules WHERE id'):
            return VariantCursor(self.modules.get(params[0]))
        if text.startswith('SELECT * FROM snmp_module_variants WHERE id'):
            return VariantCursor(self.variants.get(params[0]))
        if text.startswith('SELECT * FROM snmp_module_variants ORDER BY'):
            return VariantCursor(rows=list(self.variants.values()))
        if text.startswith('SELECT id, name, config_json FROM monitoring_collection_plans'):
            return VariantCursor(rows=self.plans)
        if text.startswith('SELECT COUNT(*) AS total FROM monitoring_collection_assignments'):
            return VariantCursor({'total': self.assignments})
        if text.startswith('INSERT INTO snmp_module_variants'):
            columns = text.split('(', 1)[1].split(')', 1)[0]
            names = [name.strip() for name in columns.split(',')]
            row = dict(zip(names, params))
            self.variants[row['id']] = row
            return VariantCursor()
        if text.startswith('UPDATE snmp_module_variants SET'):
            set_part = text[len('UPDATE snmp_module_variants SET '):].split(' WHERE ')[0]
            names = [part.split('=')[0].strip() for part in set_part.split(',')]
            row = self.variants[params[-1]]
            for name, value in zip(names, params[:-1]):
                row[name] = value
            return VariantCursor()
        if text.startswith('DELETE FROM snmp_module_variants'):
            self.variants.pop(params[0], None)
            return VariantCursor()
        raise AssertionError(text)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class SnmpVariantServiceTests(SimpleTestCase):
    def test_create_variant_requires_existing_module(self):
        conn = VariantConn()
        with self.assertRaisesRegex(LookupError, '采集模块不存在'):
            snmp_service.create_variant(conn, {
                'module_id': 'module-missing', 'variant_key': 'x', 'display_name': 'X',
            })

    def test_create_variant_normalizes_defaults_and_lists(self):
        conn = VariantConn()
        result = snmp_service.create_variant(conn, {
            'module_id': 'module-if',
            'variant_key': 'if_huawei',
            'display_name': '华为接口',
            'supported_models': 'S5735, CE6865',
            'supported_platforms': ['huawei_vrp'],
        })
        self.assertEqual(result['status'], 'DRAFT')
        self.assertTrue(result['enabled'])
        self.assertEqual(result['supported_models'], ['S5735', 'CE6865'])
        self.assertEqual(result['supported_platforms'], ['huawei_vrp'])
        self.assertEqual(result['max_repetitions'], 25)
        self.assertTrue(conn.committed)
        self.assertIn('if_huawei', {row['variant_key'] for row in conn.variants.values()})

    def test_create_variant_rejects_unknown_status_and_bad_timeout(self):
        conn = VariantConn()
        with self.assertRaisesRegex(ValueError, 'DRAFT'):
            snmp_service.create_variant(conn, {
                'module_id': 'module-if', 'variant_key': 'x', 'display_name': 'X',
                'status': 'ENABLED',
            })
        with self.assertRaisesRegex(ValueError, '采集超时'):
            snmp_service.create_variant(conn, {
                'module_id': 'module-if', 'variant_key': 'y', 'display_name': 'Y',
                'request_timeout_ms': 5000, 'scrape_timeout_ms': 5000,
            })

    def test_update_variant_updates_fields_and_keeps_variant_key(self):
        conn = VariantConn()
        result = snmp_service.update_variant(conn, 'variant-if', {
            'display_name': '标准接口 v2',
            'status': 'TESTED',
            'enabled': False,
            'variant_key': 'should_be_ignored',
        })
        self.assertEqual(result['display_name'], '标准接口 v2')
        self.assertEqual(result['status'], 'TESTED')
        self.assertFalse(result['enabled'])
        self.assertEqual(result['variant_key'], 'if_std')

    def test_update_variant_rejects_empty_payload_and_bad_timeout(self):
        conn = VariantConn()
        with self.assertRaisesRegex(ValueError, '没有可更新'):
            snmp_service.update_variant(conn, 'variant-if', {})
        with self.assertRaisesRegex(ValueError, '采集超时'):
            snmp_service.update_variant(conn, 'variant-if', {'request_timeout_ms': 20000})

    def test_delete_variant_blocks_plan_and_assignment_references(self):
        conn = VariantConn()
        conn.plans = [{
            'id': 'plan-1', 'name': '接口采集',
            'config_json': '{"modules": [{"module": "if_mib", "variant": "if_std"}]}',
        }]
        with self.assertRaisesRegex(ValueError, '接口采集'):
            snmp_service.delete_variant(conn, 'variant-if')
        conn.plans = []
        conn.assignments = 2
        with self.assertRaisesRegex(ValueError, '2 条采集分配'):
            snmp_service.delete_variant(conn, 'variant-if')
        conn.assignments = 0
        result = snmp_service.delete_variant(conn, 'variant-if')
        self.assertTrue(result['deleted'])
        self.assertNotIn('variant-if', conn.variants)

    def test_list_variants_parses_arrays_and_omits_raw_oid_config(self):
        conn = VariantConn()
        payload = snmp_service.list_variants(conn)
        item = payload['items'][0]
        self.assertEqual(item['supported_models'], ['S5735'])
        self.assertNotIn('oid_config_json', item)


class AlertSilenceValidationTests(SimpleTestCase):
    def test_silence_requires_reason(self):
        with self.assertRaisesRegex(ValueError, '原因'):
            alert_config_service.validate_silence_payload({
                'reason': ' ', 'starts_at': '2026-01-01T00:00:00+00:00',
                'ends_at': '2026-01-01T01:00:00+00:00',
            })

    def test_silence_rejects_end_before_start(self):
        with self.assertRaisesRegex(ValueError, '结束时间'):
            alert_config_service.validate_silence_payload({
                'reason': '维护', 'starts_at': '2026-01-01T01:00:00+00:00',
                'ends_at': '2026-01-01T00:00:00+00:00',
            })

    def test_silence_normalizes_scope_arrays(self):
        result = alert_config_service.validate_silence_payload({
            'reason': '维护',
            'starts_at': '2026-01-01T00:00:00Z',
            'ends_at': '2026-01-01T01:00:00Z',
            'scope': {'device_ids': [' d1 ', '', 'd2'], 'alert_types': ['link_down']},
        })
        self.assertEqual(result['scope']['device_ids'], ['d1', 'd2'])
        self.assertEqual(result['scope']['alert_types'], ['link_down'])
        self.assertTrue(result['starts_at'].endswith('+00:00'))

    def test_silence_rejects_unknown_scope_field(self):
        with self.assertRaisesRegex(ValueError, '不支持'):
            alert_config_service.validate_silence_payload({
                'reason': '维护',
                'starts_at': '2026-01-01T00:00:00Z',
                'ends_at': '2026-01-01T01:00:00Z',
                'scope': {'site': 'x'},
            })


class AlertSilenceWindowBoundaryTests(SimpleTestCase):
    """静默窗口边界：起止时刻包含，窗口前后不抑制。"""

    candidates = [{
        'id': 'silence-boundary',
        'tenant_id': 'tenant-default',
        'scope': {'device_ids': ['d1']},
        'reason': '维护',
        'starts_at': '2026-01-01T10:00:00+00:00',
        'ends_at': '2026-01-01T11:00:00+00:00',
    }]

    def _match(self, now_iso, device_id='d1'):
        from netops.engine.services.alert_control_service import find_active_silence_for_alert

        now = datetime.fromisoformat(now_iso)
        return find_active_silence_for_alert(
            {'device_id': device_id, 'tenant_id': 'tenant-default'},
            now=now,
            candidates=self.candidates,
        )

    def test_silence_matches_start_and_end_boundaries(self):
        self.assertIsNotNone(self._match('2026-01-01T10:00:00+00:00'))
        self.assertIsNotNone(self._match('2026-01-01T10:30:00+00:00'))
        self.assertIsNotNone(self._match('2026-01-01T11:00:00+00:00'))

    def test_silence_misses_outside_window_and_other_device(self):
        self.assertIsNone(self._match('2026-01-01T09:59:59+00:00'))
        self.assertIsNone(self._match('2026-01-01T11:00:01+00:00'))
        self.assertIsNone(self._match('2026-01-01T10:30:00+00:00', device_id='d2'))


class CapacitySnapshotSummaryTests(SimpleTestCase):
    def test_summary_counts_risks_and_top_devices(self):
        summary = capacity_history_service.build_summary(
            {
                'total_devices': 3,
                'avg_cpu': 61.5,
                'avg_memory': 70.2,
                'high_cpu_count': 1,
                'high_memory_count': 2,
                'hot_interfaces': [{'interface_name': 'Gi0/1'}],
            },
            {
                'telemetry_available': True,
                'items': [
                    {'device_id': 'd1', 'hostname': 'sw1', 'risk_level': 'critical',
                     'capacity_score': 30, 'reasons': ['CPU 使用率 95%']},
                    {'device_id': 'd2', 'hostname': 'sw2', 'risk_level': 'warning',
                     'capacity_score': 80, 'reasons': ['接口 P95 为 88%']},
                    {'device_id': 'd3', 'hostname': 'sw3', 'risk_level': 'warning',
                     'capacity_score': 85, 'reasons': []},
                ],
            },
        )
        self.assertEqual(summary['total_devices'], 3)
        self.assertEqual(summary['hot_interface_count'], 1)
        self.assertEqual(summary['risk_device_count'], 3)
        self.assertEqual(summary['critical_risk_count'], 1)
        self.assertEqual(summary['warning_risk_count'], 2)
        self.assertEqual(summary['top_risk_devices'][0]['hostname'], 'sw1')

    def test_summary_handles_empty_payloads(self):
        summary = capacity_history_service.build_summary({}, None)
        self.assertEqual(summary['total_devices'], 0)
        self.assertEqual(summary['risk_device_count'], 0)
        self.assertEqual(summary['top_risk_devices'], [])


class TopologyIconUrlTests(SimpleTestCase):
    def test_icon_content_url_uses_netops_api_prefix(self):
        from netops.monitoring.views import _rewrite_icon_urls

        payload = _rewrite_icon_urls({
            'icons': [{'id': 'icon-1', 'content_url': '/api/topology/icons/icon-1/content'}],
        })
        self.assertEqual(
            payload['icons'][0]['content_url'],
            '/api/netops/topology/icons/icon-1/content/',
        )


class IncidentPermissionFeatureTests(SimpleTestCase):
    def test_incident_permissions_follow_monitoring_module(self):
        from netops import features

        self.assertTrue(features.permission_enabled('netops.incident.view'))
        self.assertTrue(features.permission_enabled('netops.incident.manage'))


class IncidentStateMachineTests(SimpleTestCase):
    def test_open_incident_can_be_acknowledged_investigated_or_resolved(self):
        for target in ('acknowledged', 'investigating', 'resolved'):
            self.assertEqual(incident_service.ensure_transition('open', target), target)

    def test_acknowledged_incident_cannot_reopen(self):
        with self.assertRaisesRegex(ValueError, '不允许'):
            incident_service.ensure_transition('acknowledged', 'open')

    def test_resolved_incident_is_terminal(self):
        for target in ('open', 'acknowledged', 'investigating'):
            with self.assertRaisesRegex(ValueError, '不允许'):
                incident_service.ensure_transition('resolved', target)
        self.assertEqual(incident_service.ensure_transition('resolved', 'resolved'), 'resolved')

    def test_same_status_is_idempotent(self):
        self.assertEqual(
            incident_service.ensure_transition('investigating', 'investigating'),
            'investigating',
        )

    def test_unknown_status_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '不支持'):
            incident_service.ensure_transition('open', 'closed')

    def test_resolved_incident_cannot_be_assigned(self):
        with self.assertRaisesRegex(ValueError, '不能改派'):
            incident_service.ensure_assignable('resolved')
        self.assertEqual(incident_service.ensure_assignable('investigating'), 'investigating')


class IncidentLinkedTicketTests(SimpleTestCase):
    class Cursor:
        def __init__(self, rows):
            self._rows = rows

        def fetchall(self):
            return self._rows

    class Conn:
        def __init__(self, rows):
            self.rows = rows
            self.sql = ''
            self.params = ()

        def execute(self, sql, params=()):
            self.sql = sql
            self.params = params
            return IncidentLinkedTicketTests.Cursor(self.rows)

    def test_linked_tickets_filters_by_source_incident(self):
        conn = self.Conn([{'id': 't1', 'ticket_number': 'INC-1', 'status': 'open'}])
        tickets = incident_service.linked_tickets(conn, 'incident-1')
        self.assertIn('source_incident_id = ?', conn.sql)
        self.assertEqual(conn.params, ('incident-1', 20))
        self.assertEqual(tickets[0]['ticket_number'], 'INC-1')



class _ChannelCursor:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _ChannelConn:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((' '.join(sql.split()), params))
        if 'FROM global_notification_channels' in sql:
            platform = params[0] if params else None
            rows = self.rows
            if platform:
                rows = [row for row in rows if row.get('platform') == platform]
            return _ChannelCursor(rows)
        if sql.startswith('INSERT INTO global_notification_channels'):
            platform, webhook, enabled, secret, username, updated_at = params
            self.rows = [row for row in self.rows if row.get('platform') != platform]
            self.rows.append({
                'platform': platform, 'webhook_url': webhook, 'enabled': enabled,
                'secret': secret, 'creator_username': username,
                'updated_at': updated_at,
            })
        elif sql.startswith('DELETE FROM global_notification_channels'):
            self.rows = [row for row in self.rows if row.get('platform') != params[0]]
        return _ChannelCursor([])

    def commit(self):
        self.commits += 1


class NotificationChannelTests(SimpleTestCase):
    def test_list_masks_webhook_and_secret(self):
        conn = _ChannelConn([{
            'platform': 'feishu', 'webhook_url': 'https://open.feishu.cn/open-apis/bot/v2/hook/token',
            'enabled': 1, 'secret': 'top-secret', 'creator_username': 'admin',
            'updated_at': '2026-12-01T08:00:00+00:00',
        }])
        payload = notification_channels.list_channels(conn)
        items = {item['platform']: item for item in payload['items']}
        self.assertEqual(set(items), set(notification_channels.CHANNELS))
        self.assertTrue(items['feishu']['enabled'])
        self.assertTrue(items['feishu']['has_secret'])
        self.assertEqual(items['feishu']['webhook_preview'], 'https://open.feishu.cn/***')
        self.assertNotIn('token', str(payload))
        self.assertNotIn('top-secret', str(payload))
        self.assertFalse(items['dingtalk']['webhook_configured'])

    def test_save_requires_valid_platform_and_webhook(self):
        conn = _ChannelConn()
        with self.assertRaisesMessage(ValueError, '不支持的通知渠道'):
            notification_channels.save_channel('slack', {'enabled': True}, {}, conn)
        with self.assertRaisesMessage(ValueError, 'Webhook 地址'):
            notification_channels.save_channel(
                'feishu', {'enabled': True, 'webhook_url': 'file:///etc/passwd'}, {}, conn,
            )
        with self.assertRaisesMessage(ValueError, 'Webhook 地址'):
            notification_channels.save_channel('feishu', {'enabled': True}, {}, conn)

    def test_save_keeps_existing_secret_and_webhook(self):
        conn = _ChannelConn([{
            'platform': 'feishu', 'webhook_url': 'https://open.feishu.cn/hook/existing',
            'enabled': 0, 'secret': 'old-secret', 'creator_username': 'admin',
            'updated_at': '2026-12-01T08:00:00+00:00',
        }])
        payload = notification_channels.save_channel(
            'feishu', {'enabled': True, 'secret': ''}, {'username': 'tester'}, conn,
        )
        self.assertTrue(payload['enabled'])
        self.assertTrue(payload['has_secret'])
        insert = [item for item in conn.statements if item[0].startswith('INSERT INTO global_notification_channels')]
        self.assertEqual(len(insert), 1)
        self.assertIn('old-secret', insert[0][1])
        self.assertEqual(insert[0][1][4], 'tester')
        self.assertEqual(conn.commits, 1)

    def test_clear_secret_removes_stored_secret(self):
        conn = _ChannelConn([{
            'platform': 'dingtalk', 'webhook_url': 'https://oapi.dingtalk.com/robot/send',
            'enabled': 1, 'secret': 'old-secret', 'creator_username': 'admin',
            'updated_at': '2026-12-01T08:00:00+00:00',
        }])
        payload = notification_channels.save_channel(
            'dingtalk', {'enabled': True, 'clear_secret': True}, {}, conn,
        )
        self.assertFalse(payload['has_secret'])
        insert = [item for item in conn.statements if item[0].startswith('INSERT INTO global_notification_channels')]
        self.assertEqual(insert[0][1][3], '')

    def test_delete_channel(self):
        conn = _ChannelConn()
        payload = notification_channels.delete_channel('wechat', conn)
        self.assertEqual(payload, {'platform': 'wechat', 'deleted': True})
        self.assertEqual(conn.commits, 1)

    def test_channel_permissions(self):
        from netops.monitoring.alert_config_views import NotificationChannelViewSet

        self.assertEqual(
            NotificationChannelViewSet.rbac_permissions['list'], 'netops.monitoring.view',
        )
        self.assertEqual(
            NotificationChannelViewSet.rbac_permissions['create'], 'netops.monitoring.manage',
        )
        self.assertEqual(
            NotificationChannelViewSet.rbac_permissions['destroy'], 'netops.monitoring.manage',
        )



class _SettingsConn:
    def __init__(self, payload=None):
        self.payload = dict(payload or {})
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.statements.append((' '.join(sql.split()), params))
        if sql.strip().startswith('SELECT value FROM system_settings'):
            if not self.payload:
                return _ChannelCursor([])
            return _ChannelCursor([{'value': json.dumps(self.payload, ensure_ascii=False)}])
        if sql.strip().startswith('INSERT INTO system_settings'):
            self.payload = json.loads(params[1])
        return _ChannelCursor([])

    def commit(self):
        self.commits += 1


class AutomaticNotificationSwitchTests(SimpleTestCase):
    def test_default_switch_is_enabled(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(notification_settings.ENV_VARIABLE, None)
            payload = notification_settings.get_notification_settings(_SettingsConn())
        self.assertTrue(payload['automatic_enabled'])
        self.assertTrue(payload['effective_enabled'])
        self.assertFalse(payload['env_configured'])

    def test_env_false_blocks_effective_switch(self):
        conn = _SettingsConn({'automatic_notifications_enabled': True})
        with patch.dict(os.environ, {notification_settings.ENV_VARIABLE: '0'}):
            payload = notification_settings.get_notification_settings(conn)
        self.assertTrue(payload['automatic_enabled'])
        self.assertFalse(payload['env_enabled'])
        self.assertFalse(payload['effective_enabled'])

    def test_save_preserves_other_platform_settings(self):
        conn = _SettingsConn({'system_name': '示例平台'})
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop(notification_settings.ENV_VARIABLE, None)
            payload = notification_settings.save_notification_settings(
                {'automatic_enabled': False}, {'username': 'admin'}, conn,
            )
        self.assertFalse(payload['automatic_enabled'])
        self.assertFalse(payload['effective_enabled'])
        self.assertEqual(payload['updated_by'], 'admin')
        self.assertEqual(conn.payload['system_name'], '示例平台')
        self.assertFalse(conn.payload['automatic_notifications_enabled'])
        self.assertEqual(conn.commits, 1)

    def test_save_requires_boolean(self):
        with self.assertRaisesMessage(ValueError, 'automatic_enabled'):
            notification_settings.save_notification_settings({'automatic_enabled': 'yes'}, {}, _SettingsConn())

    def test_engine_honors_persisted_switch(self):
        from netops.engine.services import notification_service

        conn = _SettingsConn({'automatic_notifications_enabled': False})
        conn.close = lambda: None
        with patch.dict(os.environ, {}, clear=False), patch(
            'netops.engine.database.core.get_db_connection', return_value=conn,
        ):
            os.environ.pop(notification_settings.ENV_VARIABLE, None)
            notification_service.refresh_automatic_notifications_cache()
            self.assertFalse(notification_service.automatic_notifications_enabled())
            conn.payload['automatic_notifications_enabled'] = True
            notification_service.refresh_automatic_notifications_cache()
            self.assertTrue(notification_service.automatic_notifications_enabled())
            notification_service.refresh_automatic_notifications_cache()


class _TopologyConn:
    def __init__(self, nodes=None, edges=None):
        self.nodes = dict(nodes or {})
        self.edges = dict(edges or {})
        self.statements = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.statements.append((text, params))
        if 'FROM topology_nodes' in text:
            ids = params[1:] if 'IN (' in text else list(self.nodes)
            return _ChannelCursor([
                {'id': node_id, 'layout_override_json': self.nodes.get(node_id, '')}
                for node_id in ids if node_id in self.nodes
            ])
        if text.startswith('UPDATE topology_nodes'):
            self.nodes[params[2]] = params[0]
        elif 'FROM topology_edges' in text:
            edge = self.edges.get(params[0])
            return _ChannelCursor([dict(edge)] if edge else [])
        elif text.startswith('UPDATE topology_edges'):
            edge = self.edges.get(params[4])
            if edge:
                edge.update(relation_type=params[0], semantic_relation=params[1],
                            is_manual=1, manual_confirmed=1)
        return _ChannelCursor([])

    def commit(self):
        self.commits += 1


class TopologyOverrideTests(SimpleTestCase):
    def test_list_and_save_node_layouts(self):
        conn = _TopologyConn(nodes={
            'node-1': '{"x": 10, "y": 20, "manual": 1}',
            'node-2': '',
        })
        payload = topology_overrides.get_node_layouts(conn)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['positions']['node-1']['x'], 10)
        result = topology_overrides.save_node_layouts(
            conn, {'positions': {'node-2': {'x': 30, 'y': 40}}}, actor='admin',
        )
        self.assertEqual(result['saved'], 1)
        self.assertIn('"x": 30', conn.nodes['node-2'])
        history = [item for item in conn.statements if 'INSERT INTO topology_history' in item[0]]
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0][1][8], 'admin')

    def test_save_layout_rejects_missing_node_and_bad_coordinates(self):
        conn = _TopologyConn(nodes={'node-1': ''})
        with self.assertRaisesMessage(ValueError, '拓扑节点不存在'):
            topology_overrides.save_node_layouts(
                conn, {'positions': {'missing': {'x': 1, 'y': 2}}},
            )
        with self.assertRaisesMessage(ValueError, '坐标必须是数字'):
            topology_overrides.save_node_layouts(
                conn, {'positions': {'node-1': {'x': 'a', 'y': 2}}},
            )
        with self.assertRaisesMessage(ValueError, '非空对象'):
            topology_overrides.save_node_layouts(conn, {})

    def test_edge_relation_override_marks_manual(self):
        conn = _TopologyConn(edges={
            'edge-1': {
                'id': 'edge-1', 'source_node_id': 'a', 'target_node_id': 'b',
                'relation_type': 'LLDP', 'semantic_relation': 'L2_NEIGHBOR',
                'is_manual': 0, 'manual_confirmed': 0, 'metadata_json': '{}',
            },
        })
        payload = topology_overrides.override_edge_relation(
            conn, 'edge-1', {'relation_type': 'l3'}, actor='admin',
        )
        self.assertEqual(payload['relation_type'], 'L3_NEIGHBOR')
        self.assertTrue(payload['is_manual'])
        self.assertEqual(conn.edges['edge-1']['is_manual'], 1)
        with self.assertRaisesMessage(ValueError, '不支持'):
            topology_overrides.override_edge_relation(
                conn, 'edge-1', {'relation_type': 'MAGIC'},
            )
        with self.assertRaisesMessage(LookupError, '不存在'):
            topology_overrides.override_edge_relation(
                conn, 'missing', {'relation_type': 'L2'},
            )

    def test_topology_override_permissions(self):
        from netops.monitoring.views import TopologyViewSet

        self.assertEqual(
            TopologyViewSet.rbac_permissions['node_layouts'], 'netops.topology.view',
        )
        self.assertEqual(
            TopologyViewSet.rbac_permissions['edge_relation'], 'netops.topology.view',
        )


class _CompileCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _CompileConn:
    """覆盖采集配置编译/发布所需的 SQL 分支。"""

    def __init__(self, collector=None, devices=(), modules=(), variants=(),
                 plans=(), credentials=()):
        self.collector = collector
        self.devices = list(devices)
        self.modules = list(modules)
        self.variants = list(variants)
        self.plans = list(plans)
        self.credentials = list(credentials)
        self.versions = []
        self.snapshots = []
        self.assignments = {}
        self.statements = []
        self.commits = 0

    def _max_version(self):
        return max([item['config_version'] for item in self.versions] or [0])

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.statements.append((text, params))
        if text.startswith('SELECT * FROM monitoring_collectors WHERE id'):
            row = self.collector
            if row and str(row.get('id')) == str(params[0]):
                return _CompileCursor([dict(row)])
            return _CompileCursor([])
        if 'COALESCE(MAX(config_version)' in text:
            return _CompileCursor([{'version': self._max_version()}])
        if text.startswith('SELECT * FROM snmp_modules'):
            return _CompileCursor([dict(item) for item in self.modules])
        if text.startswith('SELECT * FROM snmp_module_variants'):
            return _CompileCursor([dict(item) for item in self.variants])
        if text.startswith('SELECT * FROM monitoring_collectors WHERE enabled'):
            items = [dict(item) for item in [self.collector] if item and int(item.get('enabled') or 0)]
            return _CompileCursor(items)
        if text.startswith('SELECT * FROM monitoring_collection_plans'):
            return _CompileCursor([dict(item) for item in self.plans])
        if 'FROM devices d' in text or text.startswith('SELECT * FROM devices'):
            return _CompileCursor([dict(item) for item in self.devices])
        if 'FROM physical_assets' in text or 'FROM interfaces' in text:
            return _CompileCursor([])
        if 'FROM credentials' in text:
            return _CompileCursor([dict(item) for item in self.credentials])
        if 'FROM monitoring_config_versions' in text:
            if 'status IN' in text:
                limit = int(text.rsplit('LIMIT ', 1)[1].split()[0])
                rows = sorted(
                    (item for item in self.versions
                     if item['status'] in ('APPLIED', 'COMPILED')),
                    key=lambda item: -item['config_version'],
                )[:limit]
                return _CompileCursor([
                    {'config_version': item['config_version'],
                     'artifact_path': item['artifact_path']}
                    for item in rows
                ])
            rows = sorted(self.versions, key=lambda item: -item['config_version'])
            if 'LIMIT 1' in text:
                return _CompileCursor([dict(rows[0])] if rows else [])
            limit = int(text.rsplit('LIMIT ', 1)[1].split()[0]) if 'LIMIT ?' not in text else int(params[-1])
            return _CompileCursor([dict(item) for item in rows[:limit]])
        if 'FROM monitoring_target_snapshots' in text:
            rows = sorted(
                self.snapshots,
                key=lambda item: (-int(item.get('is_last_known_good') or 0),
                                  -item['config_version']),
            )
            return _CompileCursor([dict(rows[0])] if rows else [])
        if text.startswith('INSERT INTO monitoring_collection_assignments'):
            self.assignments[str(params[0])] = {
                'asset_id': params[1], 'collector_id': params[2],
                'variant': params[3], 'version': params[12],
            }
        elif text.startswith('INSERT INTO monitoring_target_snapshots'):
            self.snapshots.append({
                'collector_id': params[1], 'config_version': params[2],
                'snapshot_json': params[3], 'checksum': params[4],
                'is_last_known_good': 0, 'created_at': params[5],
            })
        elif text.startswith('INSERT INTO monitoring_config_versions'):
            self.versions.append({
                'id': params[0], 'collector_id': params[1],
                'config_version': params[2], 'status': 'COMPILED',
                'artifact_path': params[3], 'manifest_json': params[4],
                'checksum': params[5], 'error_code': '', 'error_message': '',
                'created_at': params[6], 'applied_at': None,
                'rolled_back_at': None,
            })
        elif text.startswith("UPDATE monitoring_config_versions SET status = 'ROLLED_BACK'"):
            for item in self.versions:
                if item['config_version'] > int(params[2]):
                    item['status'] = 'ROLLED_BACK'
                    item['rolled_back_at'] = params[0]
        elif text.startswith("UPDATE monitoring_config_versions SET status = 'APPLIED'"):
            for item in self.versions:
                if item['collector_id'] == params[1] and item['config_version'] == int(params[2]):
                    item['status'] = 'APPLIED'
                    item['applied_at'] = params[0]
        elif text.startswith('UPDATE monitoring_target_snapshots'):
            for item in self.snapshots:
                item['is_last_known_good'] = int(item['config_version'] == int(params[0]))
        return _CompileCursor([])

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


def _compile_collector(enabled=True, **overrides):
    collector = {
        'id': 'collector-1', 'name': 'collector', 'code': 'collector',
        'collector_type': 'LOCAL', 'enabled': 1 if enabled else 0,
        'status': 'UNKNOWN',
    }
    collector.update(overrides)
    return collector


class CollectorCompileTests(SimpleTestCase):
    def test_compile_disabled_local_collector_writes_empty_artifact(self):
        conn = _CompileConn(collector=_compile_collector(enabled=False))
        with tempfile.TemporaryDirectory() as root,                 override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root):
            payload = collector_compile_service.compile_collector(conn, 'collector-1')
            self.assertEqual(payload['status'], 'COMPILED')
            self.assertEqual(payload['config_version'], 1)
            self.assertEqual(payload['assignment_count'], 0)
            self.assertEqual(conn.versions[0]['status'], 'COMPILED')
            self.assertTrue(os.path.isdir(payload['artifact_path']))
            self.assertTrue(os.path.isfile(os.path.join(payload['artifact_path'], 'manifest.json')))

    def test_compile_enabled_collector_builds_assignment(self):
        module = {
            'id': 'module-generic', 'module_key': 'generic', 'vendor': 'generic',
            'enabled': 1, 'cli_platform': 'generic',
        }
        variant = {
            'id': 'variant-generic-if-mib-std', 'module_id': 'module-generic',
            'variant_key': 'generic_ifmib_interface_std', 'status': 'PUBLISHED',
            'enabled': 1, 'supported_platforms': '[]', 'supported_models': '[]',
            'supported_version_scope': '[]', 'max_repetitions': 25, 'retries': 2,
            'request_timeout_ms': 3000, 'scrape_timeout_ms': 20000,
            'oid_config_json': '{}',
        }
        plan = {
            'id': 'plan-generic', 'name': 'generic', 'cli_platform': 'generic',
            'enabled': 1,
            'config_json': json.dumps({'modules': [{
                'module': 'generic', 'variant': 'generic_ifmib_interface_std',
                'interval': 60, 'scrape_timeout': 20,
            }]}),
        }
        device = {
            'id': 'dev-1', 'asset_id': 'asset-1', 'hostname': 'sw1',
            'ip_address': '10.0.0.1', 'platform': 'generic', 'status': 'online',
            'role': 'switch', 'snmp_credential_id': 'cred-1',
        }
        credential = {
            'id': 'cred-1', 'credential_type': 'snmpv2', 'username': '',
            'snmp_community': 'public', 'encrypted_password': '',
            'snmp_security_level': 'authPriv', 'snmp_auth_protocol': 'SHA',
            'snmp_auth_password': '', 'snmp_priv_protocol': 'AES',
            'snmp_priv_password': '', 'snmp_context_name': '',
        }
        conn = _CompileConn(
            collector=_compile_collector(), devices=[device], modules=[module],
            variants=[variant], plans=[plan], credentials=[credential],
        )
        with tempfile.TemporaryDirectory() as root,                 override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root), \
                patch(
                    'netops.engine.services.vault_service.resolve_collector_credentials',
                    return_value={'snmp': {'community': 'public'}},
                ):
            payload = collector_compile_service.compile_collector(conn, 'collector-1')
        self.assertEqual(payload['assignment_count'], 1)
        self.assertEqual(len(conn.assignments), 1)
        assignment = next(iter(conn.assignments.values()))
        self.assertEqual(assignment['asset_id'], 'asset-1')
        self.assertEqual(assignment['version'], 1)

    def test_compile_rejects_missing_and_disabled_remote_collectors(self):
        with self.assertRaisesMessage(LookupError, '采集器不存在'):
            collector_compile_service.compile_collector(_CompileConn(), 'missing')
        conn = _CompileConn(
            collector=_compile_collector(enabled=False, collector_type='REMOTE'),
        )
        with self.assertRaisesMessage(ValueError, '远程采集器不能编译'):
            collector_compile_service.compile_collector(conn, 'collector-1')

    def test_publish_and_rollback_keep_previous_artifact(self):
        conn = _CompileConn(collector=_compile_collector())
        with tempfile.TemporaryDirectory() as root,                 override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root), \
                patch.dict(os.environ, {'NETOPS_SNMP_EXPORTER_RELOAD_URL': ''}):
            first = collector_compile_service.compile_collector(conn, 'collector-1')
            published = collector_compile_service.publish_collector(conn, 'collector-1')
            self.assertEqual(published['status'], 'APPLIED')
            self.assertEqual(published['reload']['status'], 'not_configured')
            second = collector_compile_service.compile_collector(conn, 'collector-1')
            self.assertEqual(second['config_version'], first['config_version'] + 1)
            collector_compile_service.publish_collector(conn, 'collector-1')
            rolled = collector_compile_service.rollback_collector(conn, 'collector-1')
            self.assertEqual(rolled['status'], 'ROLLED_BACK')
            self.assertEqual(rolled['config_version'], first['config_version'])
            runtime_state = json.loads(
                (Path(root) / 'runtime' / 'current_version.json').read_text(encoding='utf-8')
            )
            self.assertEqual(runtime_state['config_version'], first['config_version'])

    def test_publish_requires_compiled_version(self):
        conn = _CompileConn(collector=_compile_collector())
        with self.assertRaisesMessage(ValueError, '请先编译'):
            collector_compile_service.publish_collector(conn, 'collector-1')

    def test_list_configs_and_snapshot(self):
        conn = _CompileConn(collector=_compile_collector(enabled=False))
        with tempfile.TemporaryDirectory() as root, \
                override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root):
            collector_compile_service.compile_collector(conn, 'collector-1')
        listed = collector_compile_service.list_collector_configs(conn, 'collector-1')
        self.assertEqual(listed['total'], 1)
        self.assertEqual(listed['items'][0]['manifest']['collector_id'], 'collector-1')
        snapshot = collector_compile_service.get_target_snapshot(conn, 'collector-1')
        self.assertEqual(snapshot['config_version'], 1)
        self.assertEqual(snapshot['targets'], [])


class _PublishConn:
    def __init__(self, rows):
        self.rows = list(rows)
        self.statements = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.statements.append((text, params))
        if 'FROM telemetry_config_jobs' in text:
            limit = int(params[-1])
            return _CompileCursor([dict(item) for item in self.rows][:limit])
        return _CompileCursor([])


class TelemetryPublishTests(SimpleTestCase):
    def _job(self, job_id, state='QUEUED', collector_id='collector-1'):
        return {
            'id': job_id, 'collector_id': collector_id,
            'device_config_id': 'config-1', 'subscription_id': None,
            'action': 'PUBLISH', 'desired_version': 3, 'state': state,
            'attempt': 0, 'error_code': '', 'created_at': '2026-12-01T00:00:00Z',
            'updated_at': '2026-12-01T00:00:00Z',
            'collector_name': 'collector', 'collector_code': 'c1',
        }

    def test_list_jobs_filters_and_serializes(self):
        conn = _PublishConn([self._job('job-1'), self._job('job-2', state='SUCCEEDED')])
        payload = telemetry_publish_service.list_publish_jobs(
            conn, collector_id='collector-1', state='queued', limit=10,
        )
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['items'][0]['collector_name'], 'collector')
        sql, params = conn.statements[0]
        self.assertIn('j.collector_id = ?', sql)
        self.assertIn('j.state = ?', sql)
        self.assertEqual(params, ('tenant-default', 'collector-1', 'QUEUED', 10))

    def test_list_jobs_rejects_unknown_state(self):
        with self.assertRaisesMessage(ValueError, '不支持的任务状态'):
            telemetry_publish_service.list_publish_jobs(
                _PublishConn([]), state='MAGIC',
            )

    def test_publish_pending_isolates_failures(self):
        conn = _PublishConn([
            self._job('job-ok'),
            self._job('job-bad', state='FAILED'),
            self._job('job-done', state='SUCCEEDED'),
        ])
        calls = []

        def fake_process(job_id):
            calls.append(job_id)
            if job_id == 'job-bad':
                raise RuntimeError('receiver write failed')

        with patch(
            'netops.engine.services.telemetry_config_service.process_publish_job',
            side_effect=fake_process,
        ):
            payload = telemetry_publish_service.publish_pending(conn)
        self.assertEqual(calls, ['job-ok', 'job-bad'])
        self.assertEqual(payload['processed'], 2)
        self.assertEqual(payload['succeeded'], 1)
        self.assertEqual(payload['failed'], 1)
        self.assertEqual(payload['items'][1]['error'], 'receiver write failed')

    def test_receiver_preview_omits_source_addresses(self):
        with patch(
            'netops.engine.services.telemetry_config_service._receiver_config',
            return_value={
                'collector_id': 'collector-1', 'version': 4,
                'limits': {'series': 100}, 'accept_insecure': False,
                'sources': [{
                    'source_id': 'src-1', 'source_name': 'sw1',
                    'allowed_source_ips': ['10.0.0.1'],
                    'certificate_ids': ['sha256:abc'],
                    'subscriptions': [{'id': 'sub-1'}],
                }],
            },
        ):
            payload = telemetry_publish_service.receiver_config_preview(
                _PublishConn([]), 'collector-1',
            )
        self.assertEqual(payload['source_count'], 1)
        self.assertEqual(payload['sources'][0]['subscription_count'], 1)
        self.assertNotIn('allowed_source_ips', json.dumps(payload))

    def test_published_receiver_status_reads_runtime_file(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'runtime' / 'telemetry'
            target.mkdir(parents=True)
            (target / 'receiver.json').write_text(
                json.dumps({'version': 7, 'sources': [{'id': 'a'}, {'id': 'b'}]}),
                encoding='utf-8',
            )
            with override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root):
                status = telemetry_publish_service.published_receiver_status()
        self.assertTrue(status['exists'])
        self.assertEqual(status['version'], 7)
        self.assertEqual(status['source_count'], 2)
        self.assertEqual(len(status['sha256']), 64)

    def test_published_receiver_status_missing_file(self):
        with tempfile.TemporaryDirectory() as root, \
                override_settings(NETOPS_MONITORING_ARTIFACT_ROOT=root):
            status = telemetry_publish_service.published_receiver_status()
        self.assertFalse(status['exists'])
        self.assertEqual(status['size'], 0)


class IncidentAggregationRuleTests(SimpleTestCase):
    def test_defaults_when_nothing_stored(self):
        rules = incident_aggregation.get_rules(_SettingsConn())
        self.assertTrue(rules['enabled'])
        self.assertEqual(rules['group_by'], ['alert_type'])
        self.assertTrue(rules['reachability_merge'])
        self.assertTrue(rules['notify_on_open'])
        self.assertTrue(rules['notify_on_resolve'])
        self.assertEqual(rules['notify_channels'], [])

    def test_save_normalizes_and_preserves_other_settings(self):
        conn = _SettingsConn({'system_name': '示例平台'})
        payload = incident_aggregation.save_rules(
            {
                'enabled': True,
                'group_by': ['device', 'site', 'device'],
                'notify_channels': ['feishu', 'feishu'],
            },
            {'username': 'admin'},
            conn,
        )
        self.assertEqual(payload['group_by'], ['device', 'site'])
        self.assertEqual(payload['notify_channels'], ['feishu'])
        self.assertEqual(payload['updated_by'], 'admin')
        self.assertEqual(conn.payload['system_name'], '示例平台')
        self.assertEqual(
            conn.payload['incident_aggregation']['group_by'], ['device', 'site'],
        )
        self.assertEqual(conn.commits, 1)

    def test_save_rejects_invalid_dimensions_and_channels(self):
        with self.assertRaisesMessage(ValueError, '不支持的聚合维度'):
            incident_aggregation.save_rules({'group_by': ['rack']}, {}, _SettingsConn())
        with self.assertRaisesMessage(ValueError, '至少选择一个'):
            incident_aggregation.save_rules({'group_by': []}, {}, _SettingsConn())
        with self.assertRaisesMessage(ValueError, '不支持的通知渠道'):
            incident_aggregation.save_rules(
                {'notify_channels': ['email']}, {}, _SettingsConn(),
            )
        with self.assertRaisesMessage(ValueError, 'enabled'):
            incident_aggregation.save_rules({'enabled': 'yes'}, {}, _SettingsConn())

    def test_grouping_policy_disabled_returns_none(self):
        conn = _SettingsConn({'incident_aggregation': {'enabled': False}})
        self.assertIsNone(incident_aggregation.grouping_policy(conn))

    def test_viewset_uses_incident_view_permission(self):
        from netops.monitoring.incident_views import IncidentViewSet

        self.assertEqual(
            IncidentViewSet.rbac_permissions['aggregation_rules'],
            'netops.incident.view',
        )


class IncidentGroupingPolicyTests(SimpleTestCase):
    @staticmethod
    def _alert(**overrides):
        alert = {
            'id': 'a1',
            'dedupe_key': 'if-down',
            'source': 'snmp',
            'severity': 'critical',
            'title': 'Interface down',
            'message': 'Gi0/1 down',
            'device_id': 'd1',
            'site': 'BJ',
        }
        alert.update(overrides)
        return alert

    def test_legacy_grouping_without_policy(self):
        from netops.engine.services import monitoring_incident_service as engine

        self.assertEqual(engine.incident_group_key(self._alert()), 'alert:if-down')
        reachable = self._alert(dedupe_key='snmp_unreachable', title='SNMP unreachable')
        self.assertEqual(
            engine.incident_group_key(reachable), 'device:d1:reachability',
        )

    def test_policy_groups_by_site_across_devices(self):
        from netops.engine.services import monitoring_incident_service as engine

        policy = {'enabled': True, 'group_by': ['site'], 'reachability_merge': False}
        first = self._alert()
        second = self._alert(id='a2', device_id='d2', dedupe_key='cpu-high')
        self.assertEqual(engine.incident_group_key(first, policy), 'policy:site=BJ')
        self.assertEqual(
            engine.incident_group_key(first, policy),
            engine.incident_group_key(second, policy),
        )

    def test_reachability_merge_respects_policy_switch(self):
        from netops.engine.services import monitoring_incident_service as engine

        alert = self._alert(dedupe_key='snmp_unreachable')
        merged = {'enabled': True, 'group_by': ['alert_type'], 'reachability_merge': True}
        split = {'enabled': True, 'group_by': ['alert_type'], 'reachability_merge': False}
        self.assertEqual(
            engine.incident_group_key(alert, merged), 'device:d1:reachability',
        )
        self.assertEqual(
            engine.incident_group_key(alert, split),
            'policy:alert_type=snmp_unreachable',
        )

    def test_disabled_policy_falls_back_to_legacy(self):
        from netops.engine.services import monitoring_incident_service as engine

        self.assertEqual(
            engine.incident_group_key(self._alert(), {'enabled': False}),
            'alert:if-down',
        )


class _IncidentSyncConn:
    def __init__(self, before=None, after=None, channels=None, settings=None):
        self.before = [dict(row) for row in (before or [])]
        self.after = [dict(row) for row in (after or [])]
        self.channels = [dict(row) for row in (channels or [])]
        self.settings = dict(settings or {})
        self.incident_reads = 0
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if 'SELECT value FROM system_settings' in text:
            if not self.settings:
                return _ChannelCursor([])
            return _ChannelCursor([
                {'value': json.dumps(self.settings, ensure_ascii=False)},
            ])
        if 'FROM monitoring_incidents i' in text:
            self.incident_reads += 1
            rows = self.before if self.incident_reads == 1 else self.after
            return _ChannelCursor(rows)
        if 'FROM global_notification_channels' in text:
            return _ChannelCursor(self.channels)
        return _ChannelCursor([])

    def commit(self):
        self.commits += 1


class IncidentSyncNotificationTests(SimpleTestCase):
    @staticmethod
    def _row(**overrides):
        row = {
            'id': 'incident-1',
            'incident_key': 'INC-20261201-AAAAAAAA',
            'title': '接口中断',
            'summary': 'Gi0/1 down',
            'severity': 'critical',
            'site': 'BJ',
            'primary_device_id': 'd1',
            'first_seen_at': '2026-12-01T00:00:00+00:00',
            'last_seen_at': '2026-12-01T00:01:00+00:00',
            'hostname': 'sw1',
            'ip_address': '10.0.0.1',
        }
        row.update(overrides)
        return row

    @staticmethod
    def _channels():
        return [
            {
                'platform': 'feishu',
                'webhook_url': 'https://open.feishu.cn/hook/x',
                'enabled': 1,
                'secret': '',
            },
            {
                'platform': 'wechat',
                'webhook_url': 'https://qyapi.weixin.qq.com/hook/y',
                'enabled': 1,
                'secret': '',
            },
        ]

    def _sync(self, conn, sent, send_result=None):
        result = send_result or [{'platform': 'feishu', 'success': True, 'error': ''}]

        def fake_send(channels, alert):
            sent.append((channels, alert))
            return result

        with patch('netops.engine.services.monitoring_incident_service.sync_incidents'), \
                patch(
                    'netops.engine.services.notification_service'
                    '.automatic_notifications_enabled',
                    return_value=True,
                ), \
                patch(
                    'netops.engine.services.notification_service.send_all_channels',
                    side_effect=fake_send,
                ):
            return incident_service.sync_with_policy(conn)

    def test_opened_incident_is_notified_with_incident_context(self):
        conn = _IncidentSyncConn([], [self._row()], channels=self._channels())
        sent = []
        payload = self._sync(conn, sent)
        self.assertTrue(payload['synced'])
        self.assertEqual(payload['opened'], 1)
        self.assertEqual(payload['resolved'], 0)
        self.assertEqual(payload['notified'], 1)
        self.assertEqual(payload['notification_failures'], 0)
        self.assertEqual(len(sent), 1)
        channels, alert = sent[0]
        self.assertEqual(set(channels), {'feishu', 'wechat'})
        self.assertEqual(alert['status'], 'active')
        self.assertEqual(alert['severity'], 'critical')
        self.assertEqual(alert['object_name'], 'sw1')
        self.assertEqual(alert['ip_address'], '10.0.0.1')
        self.assertEqual(alert['first_occurrence'], '2026-12-01 00:00:00')
        self.assertNotIn('https://open.feishu.cn', str(payload))

    def test_resolved_incident_sends_recovery_notification(self):
        conn = _IncidentSyncConn([self._row()], [], channels=self._channels())
        sent = []
        payload = self._sync(conn, sent)
        self.assertEqual(payload['opened'], 0)
        self.assertEqual(payload['resolved'], 1)
        self.assertEqual(len(sent), 1)
        _channels, alert = sent[0]
        self.assertEqual(alert['status'], 'resolved')
        self.assertIn('恢复', alert['message'])

    def test_channel_selection_filters_global_channels(self):
        settings = {'incident_aggregation': {'notify_channels': ['wechat']}}
        conn = _IncidentSyncConn(
            [], [self._row()], channels=self._channels(), settings=settings,
        )
        sent = []
        self._sync(conn, sent)
        self.assertEqual(set(sent[0][0]), {'wechat'})

    def test_notify_switches_can_disable_dispatch(self):
        settings = {'incident_aggregation': {'notify_on_open': False}}
        conn = _IncidentSyncConn(
            [], [self._row()], channels=self._channels(), settings=settings,
        )
        sent = []
        payload = self._sync(conn, sent)
        self.assertEqual(payload['opened'], 1)
        self.assertEqual(payload['notified'], 0)
        self.assertEqual(sent, [])

    def test_automatic_notification_switch_skips_dispatch(self):
        conn = _IncidentSyncConn([], [self._row()], channels=self._channels())
        with patch('netops.engine.services.monitoring_incident_service.sync_incidents'), \
                patch(
                    'netops.engine.services.notification_service'
                    '.automatic_notifications_enabled',
                    return_value=False,
                ), \
                patch(
                    'netops.engine.services.notification_service.send_all_channels',
                ) as send:
            payload = incident_service.sync_with_policy(conn)
        self.assertEqual(payload['notification_skipped'], 'automatic_notifications_disabled')
        self.assertEqual(payload['notified'], 0)
        send.assert_not_called()

    def test_grouping_policy_is_passed_to_engine_sync(self):
        settings = {'incident_aggregation': {'group_by': ['device', 'severity']}}
        conn = _IncidentSyncConn([], [], settings=settings)
        with patch(
            'netops.engine.services.monitoring_incident_service.sync_incidents',
        ) as sync:
            incident_service.sync_with_policy(conn)
        policy = sync.call_args.kwargs['grouping_policy']
        self.assertEqual(policy['group_by'], ['device', 'severity'])
        self.assertTrue(policy['reachability_merge'])
        self.assertFalse(sync.call_args.kwargs['return_incidents'])

    def test_notification_failure_does_not_fail_sync(self):
        conn = _IncidentSyncConn([], [self._row()], channels=self._channels())
        sent = []
        payload = self._sync(
            conn, sent, send_result=[{'platform': 'feishu', 'success': False, 'error': 'x'}],
        )
        self.assertEqual(payload['notified'], 0)
        self.assertEqual(payload['notification_failures'], 1)


class _WanTargetsConn:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.sql = ''

    def execute(self, sql, params=()):
        self.sql = ' '.join(sql.split())
        return _ChannelCursor(self.rows)


class WanOpsValidationTests(SimpleTestCase):
    def test_binding_purpose_and_route_validation(self):
        with self.assertRaisesMessage(ValueError, 'purpose'):
            wan_ops.list_probe_bindings(purpose='latency')
        with self.assertRaisesMessage(ValueError, 'route_mode'):
            wan_ops.save_probe_binding(
                {'link_id': 'l1', 'target_id': 't1', 'route_mode': 'tunnel'},
                {}, None,
            )
        with self.assertRaisesMessage(ValueError, 'source_ip'):
            wan_ops.save_probe_binding(
                {'link_id': 'l1', 'target_id': 't1', 'route_mode': 'source_ip'},
                {}, None,
            )
        with self.assertRaisesMessage(ValueError, '合法 IP'):
            wan_ops.save_probe_binding(
                {'link_id': 'l1', 'target_id': 't1', 'route_mode': 'source_ip',
                 'source_ip': 'not-an-ip'},
                {}, None,
            )

    def test_binding_requires_link_and_target(self):
        for payload in ({}, {'link_id': 'l1'}, {'target_id': 't1'}):
            with self.assertRaisesMessage(ValueError, 'link_id'):
                wan_ops.save_probe_binding(payload, {}, None)

    def test_priority_range_and_type(self):
        for value in (0, 1001, 'abc'):
            with self.assertRaisesMessage(ValueError, 'priority'):
                wan_ops.save_probe_binding(
                    {'link_id': 'l1', 'target_id': 't1', 'priority': value}, {}, None,
                )

    def test_alert_filters_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'status'):
            wan_ops.list_alert_events(status='open')
        with self.assertRaisesMessage(ValueError, 'severity'):
            wan_ops.list_alert_events(severity='high')
        with self.assertRaisesMessage(ValueError, 'keyword'):
            wan_ops.list_alert_events(keyword='x' * 101)

    def test_workflow_action_and_note_are_validated(self):
        with self.assertRaisesMessage(ValueError, 'action'):
            wan_ops.update_alert_workflow('e1', 'resolve', {}, '')
        with self.assertRaisesMessage(ValueError, '500'):
            wan_ops.update_alert_workflow('e1', 'close', {}, 'x' * 501)

    def test_probe_targets_filters_disabled_and_keyword(self):
        conn = _WanTargetsConn([
            {'id': 't1', 'target_name': 'Aliyun Ping', 'host': '223.5.5.5',
             'probe_type': 'ICMP_PING', 'group_name': 'domestic',
             'enabled': 1, 'is_active': 1},
            {'id': 't2', 'target_name': 'Disabled', 'host': '198.51.100.1',
             'probe_type': 'HTTP', 'group_name': 'lab',
             'enabled': 0, 'is_active': 0},
            {'id': 't3', 'target_name': 'Tencent Ping', 'host': '119.29.29.29',
             'probe_type': 'ICMP_PING', 'group_name': 'domestic',
             'enabled': 0, 'is_active': 1},
        ])
        payload = wan_ops.list_probe_targets(conn)
        self.assertEqual([item['id'] for item in payload['items']], ['t1', 't3'])
        self.assertTrue(all(item['enabled'] for item in payload['items']))
        filtered = wan_ops.list_probe_targets(conn, 'tencent')
        self.assertEqual([item['id'] for item in filtered['items']], ['t3'])

    def test_viewset_registers_wan_ops_permissions(self):
        from netops.monitoring.views import WanLinkViewSet

        for action in ('probe_targets', 'probe_bindings', 'probe_binding',
                       'alert_events', 'alert_workflow'):
            self.assertEqual(
                WanLinkViewSet.rbac_permissions[action], 'netops.wan.view',
            )


class WanOpsDelegationTests(SimpleTestCase):
    def test_save_binding_normalizes_payload_and_evidence(self):
        raw = {
            'id': 'b1', 'link_id': 'l1', 'target_id': 't1',
            'target_name': 'Aliyun Ping', 'host': '223.5.5.5',
            'link_name': 'ISP-A', 'purpose': 'availability',
            'route_mode': 'source_ip', 'source_ip': '192.0.2.10',
            'priority': 5, 'enabled': 1,
            'route_evidence_json': '{"mode": "source_ip", "evidence_status": "source_ip_configured_unverified"}',
        }
        with patch(
            'netops.engine.services.wan_p2_service.upsert_probe_binding',
            return_value=raw,
        ) as upsert:
            result = wan_ops.save_probe_binding(
                {
                    'link_id': 'l1', 'target_id': 't1', 'purpose': 'AVAILABILITY',
                    'route_mode': 'source_ip', 'source_ip': '192.0.2.10',
                    'priority': '5', 'enabled': 'yes',
                },
                {'username': 'ops'},
            )
        payload, actor, binding_id = upsert.call_args.args
        self.assertEqual(payload['purpose'], 'availability')
        self.assertEqual(payload['priority'], 5)
        self.assertTrue(payload['enabled'])
        self.assertEqual(actor, {'username': 'ops'})
        self.assertIsNone(binding_id)
        self.assertTrue(result['enabled'])
        self.assertEqual(result['purpose_label'], '可用性')
        self.assertEqual(result['route_evidence']['mode'], 'source_ip')
        self.assertNotIn('route_evidence_json', result)

    def test_list_bindings_delegates_scope_and_purpose(self):
        with patch(
            'netops.engine.services.wan_p2_service.list_probe_bindings',
            return_value=[{'id': 'b1', 'purpose': 'quality', 'enabled': 0}],
        ) as listing:
            payload = wan_ops.list_probe_bindings('l1', 't1', 'quality')
        listing.assert_called_once_with('l1', 't1', tenant_id='', purpose='quality')
        self.assertEqual(payload['total'], 1)
        self.assertFalse(payload['items'][0]['enabled'])
        self.assertEqual(payload['items'][0]['purpose_label'], '质量')

    def test_delete_binding_returns_engine_result(self):
        with patch(
            'netops.engine.services.wan_p2_service.delete_probe_binding',
            return_value=True,
        ) as delete:
            self.assertTrue(wan_ops.delete_probe_binding('b1', {'username': 'ops'}))
        delete.assert_called_once_with('b1', {'username': 'ops'})

    def test_alert_list_parses_details_and_passes_filters(self):
        engine_payload = {
            'items': [{'id': 'e1', 'status': 'firing', 'details': '{"threshold": 80}'},
                      {'id': 'e2', 'status': 'closed', 'details': None}],
            'total': 2, 'page': 1, 'page_size': 20, 'pages': 1,
        }
        with patch(
            'netops.engine.services.wan_link_service.list_wan_alert_events',
            return_value=engine_payload,
        ) as listing:
            payload = wan_ops.list_alert_events(
                page=1, page_size=20, status='firing', severity='major',
                link_id='l1', keyword='丢包',
            )
        kwargs = listing.call_args.kwargs
        self.assertEqual(kwargs['tenant_id'], '')
        self.assertEqual(kwargs['status'], 'firing')
        self.assertEqual(kwargs['severity'], 'major')
        self.assertEqual(kwargs['link_id'], 'l1')
        self.assertEqual(payload['items'][0]['details'], {'threshold': 80})
        self.assertEqual(payload['items'][1]['details'], {})

    def test_alert_workflow_passes_note_and_handles_missing_event(self):
        with patch(
            'netops.engine.services.wan_p1_service.update_wan_alert_workflow',
            return_value={'id': 'e1', 'status': 'acknowledged', 'details': '{}'},
        ) as update:
            result = wan_ops.update_alert_workflow(
                'e1', 'acknowledge', {'username': 'ops'}, '已通知运营商',
            )
        event_id, action, actor = update.call_args.args
        self.assertEqual((event_id, action), ('e1', 'acknowledge'))
        self.assertEqual(actor['note'], '已通知运营商')
        self.assertEqual(actor['username'], 'ops')
        self.assertEqual(result['status'], 'acknowledged')
        self.assertEqual(result['details'], {})

        with patch(
            'netops.engine.services.wan_p1_service.update_wan_alert_workflow',
            return_value=None,
        ):
            self.assertIsNone(wan_ops.update_alert_workflow('e2', 'close', {}, ''))


class _WanLineConn:
    """最小连接桩：按 SQL 关键字返回预置行。"""

    def __init__(self, *, link=True, slots=None, samples=None, slot_total=0, sample_total=0):
        self.link = link
        self.slots = slots or []
        self.samples = samples or []
        self.slot_total = slot_total
        self.sample_total = sample_total
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self

    def fetchone(self):
        sql = self.executed[-1][0] if self.executed else ''
        if 'FROM wan_links' in sql:
            return {'id': 'link-1'} if self.link else None
        if 'COUNT(*) AS count FROM wan_line_quality_slots' in sql:
            return {'count': self.slot_total}
        if 'COUNT(*) AS count FROM wan_line_probe_samples' in sql:
            return {'count': self.sample_total}
        return None

    def fetchall(self):
        sql = self.executed[-1][0] if self.executed else ''
        if 'FROM wan_line_quality_slots' in sql:
            return list(self.slots)
        if 'FROM wan_line_probe_samples' in sql:
            return list(self.samples)
        return []


def _line_sla_payload(**overrides):
    payload = {
        'link_id': 'link-1',
        'tenant_id': 'tenant-default',
        'window': '24h',
        'window_start': '2026-01-01T00:00:00+00:00',
        'window_end': '2026-01-02T00:00:00+00:00',
        'status': 'met',
        'reason_code': 'availability_lower_meets_target',
        'reason': 'Coverage and lower bound meet target',
        'observed': 99.95,
        'lower': 99.8,
        'upper': 100.0,
        'observed_availability': 99.95,
        'lower_bound': 99.8,
        'upper_bound': 100.0,
        'coverage': 99.5,
        'coverage_percent': 99.5,
        'slots': 1440,
        'policy_version': 2,
        'configuration_version': 3,
        'configuration_versions': [3],
        'policy_versions': [2],
        'version_segments': [{'configuration_version': 3, 'policy_version': 2}],
        'slot_stats': {'up': 1400, 'down': 5, 'unknown': 35, 'eligible_seconds': 86400,
                       'observed_seconds': 84300, 'observed_slots': 1405,
                       'expected_slots': 1440, 'missing_slots': 35,
                       'fully_excluded_slots': 0, 'maintenance_excluded_seconds': 0,
                       'maintenance_exclusion_count': 0, 'effective_start': '2026-01-01T00:00:00+00:00',
                       'internal_marker': 'should be dropped'},
        'evidence': {'source': 'wan_line_probe_samples', 'path_proven': True,
                     'verified_sample_count': 1400,
                     'evidence_refs': ['ref-1', 'ref-2'], 'secret': 'drop-me'},
        'policy': {'availability_target_pct': 99.9, 'minimum_coverage_pct': 99},
    }
    payload.update(overrides)
    return payload


class WanLineOpsTests(SimpleTestCase):
    def test_window_normalization_and_rejection(self):
        self.assertEqual(wan_line_ops.normalize_window(''), '24h')
        self.assertEqual(wan_line_ops.normalize_window('7D'), '7d')
        self.assertEqual(wan_line_ops.normalize_window('month'), 'month')
        for bad in ('24', '0h', 'x7d', '24hh', 'a' * 30):
            with self.assertRaises(ValueError):
                wan_line_ops.normalize_window(bad)

    def test_page_params_clamp_and_validate(self):
        self.assertEqual(wan_line_ops.page_params(), (1, wan_line_ops.DEFAULT_PAGE_SIZE))
        self.assertEqual(wan_line_ops.page_params('3', '9999'), (3, wan_line_ops.MAX_PAGE_SIZE))
        with self.assertRaises(ValueError):
            wan_line_ops.page_params('x', 10)
        with self.assertRaises(ValueError):
            wan_line_ops.page_params(1, 'x')

    def test_line_id_validation(self):
        with self.assertRaisesMessage(ValueError, '不能为空'):
            wan_line_ops._link_id('')
        with self.assertRaises(ValueError):
            wan_line_ops._link_id('x' * (wan_line_ops.MAX_ID + 1))

    def test_line_sla_whitelists_fields_and_drops_evidence_refs(self):
        with patch(
            'netops.engine.services.wan_line_probe_service.get_wan_line_sla',
            return_value=_line_sla_payload(),
        ) as engine_call:
            payload = wan_line_ops.line_sla('link-1', window='7D')
        self.assertEqual(engine_call.call_args.kwargs['window'], '7d')
        self.assertIsNone(engine_call.call_args.kwargs['tenant_id'])
        self.assertFalse(engine_call.call_args.kwargs['persist_snapshot'])
        self.assertNotIn('tenant_id', payload)
        self.assertEqual(payload['status'], 'met')
        self.assertEqual(payload['evidence']['evidence_ref_count'], 2)
        self.assertNotIn('evidence_refs', payload['evidence'])
        self.assertNotIn('secret', payload['evidence'])
        self.assertNotIn('internal_marker', payload['slot_stats'])

    def test_line_sla_returns_none_when_link_missing(self):
        with patch(
            'netops.engine.services.wan_line_probe_service.get_wan_line_sla',
            return_value=None,
        ):
            self.assertIsNone(wan_line_ops.line_sla('link-x'))

    def test_line_sla_maps_runtime_error_to_503_in_view(self):
        from netops.monitoring.views import WanLineProbeUnavailable, WanLinkViewSet

        view = WanLinkViewSet()
        view.request = SimpleNamespace(query_params={})
        with patch(
            'netops.monitoring.wan_line_ops.line_sla',
            side_effect=RuntimeError('WAN line probe/SLA service requires PostgreSQL'),
        ):
            with self.assertRaises(WanLineProbeUnavailable):
                view.line_sla(SimpleNamespace(query_params={}), pk='link-1')

    def test_quality_slots_paginate_and_whitelist(self):
        conn = _WanLineConn(
            slot_total=3,
            slots=[{
                'id': 'slot-1', 'link_id': 'link-1', 'slot_start': '2026-01-01T00:00:00+00:00',
                'slot_end': '2026-01-01T00:01:00+00:00', 'status': 'up', 'reason_code': '',
                'reason': '', 'configuration_version': 3, 'policy_version': 2,
                'sample_count': 2, 'eligible_sample_count': 2, 'sent_count': 8,
                'received_count': 8, 'coverage_percent': 100, 'algorithm_version': 'wan-sla-v1',
                'evidence_refs': ['drop-me'],
            }],
        )
        payload = wan_line_ops.quality_slots(conn, 'link-1', page=1, page_size=10)
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['items'][0]['status'], 'up')
        self.assertNotIn('evidence_refs', payload['items'][0])

    def test_quality_slots_missing_link(self):
        conn = _WanLineConn(link=False)
        self.assertIsNone(wan_line_ops.quality_slots(conn, 'link-x'))

    def test_probe_samples_whitelist(self):
        conn = _WanLineConn(
            sample_total=1,
            samples=[{
                'id': 's1', 'link_id': 'link-1', 'target_id': 't1', 'target_name': 'Probe',
                'target_host': '198.51.100.1', 'purpose': 'availability', 'protocol': 'ICMP_PING',
                'route_mode': 'default', 'source_ip': '', 'path_status': 'verified',
                'scheduled_at': '2026-01-01T00:00:00+00:00', 'started_at': None, 'finished_at': None,
                'execution_status': 'completed', 'success': True, 'sla_eligible': True,
                'latency_ms': 12.5, 'sent_count': 4, 'received_count': 4,
                'packet_loss_percent': 0, 'rtt_jitter_ms': 1.2, 'error_type': '',
                'error_message': '', 'resolved_ip': '198.51.100.1',
                'configuration_version': 3, 'policy_version': 2,
                'path_evidence': {'secret': 'drop-me'}, 'result_json': {'raw': 'drop-me'},
                'executor_id': 'exec-1',
            }],
        )
        payload = wan_line_ops.probe_samples(conn, 'link-1')
        item = payload['items'][0]
        self.assertEqual(item['target_name'], 'Probe')
        for dropped in ('path_evidence', 'result_json', 'executor_id'):
            self.assertNotIn(dropped, item)

    def test_run_probe_summarizes_execution(self):
        engine_payload = {
            'status': 'completed', 'scheduled_at': '2026-01-01T00:00:00+00:00',
            'contexts': 2, 'samples': 2, 'links': 1, 'up': 1,
            'sla': {'link-1': _line_sla_payload()},
        }
        with patch(
            'netops.engine.services.wan_line_probe_service.run_wan_line_probe_once',
            return_value=engine_payload,
        ) as engine_call:
            payload = wan_line_ops.run_probe('link-1')
        self.assertEqual(engine_call.call_args.kwargs['link_id'], 'link-1')
        self.assertEqual(engine_call.call_args.kwargs['tenant_id'], '')
        self.assertEqual(payload['samples'], 2)
        self.assertEqual(payload['sla']['link-1']['status'], 'met')
        self.assertNotIn('evidence_refs', payload['sla']['link-1']['evidence'])


class WanLineRouteTests(SimpleTestCase):
    def test_line_routes_reverse(self):
        from django.urls import reverse

        self.assertEqual(
            reverse('netops-wan-link-line-sla', args=['link-1']),
            '/api/netops/wan-links/link-1/line-sla/',
        )
        self.assertEqual(
            reverse('netops-wan-link-quality-slots', args=['link-1']),
            '/api/netops/wan-links/link-1/quality-slots/',
        )
        self.assertEqual(
            reverse('netops-wan-link-probe-samples', args=['link-1']),
            '/api/netops/wan-links/link-1/probe-samples/',
        )
        self.assertEqual(
            reverse('netops-wan-link-probe-run', args=['link-1']),
            '/api/netops/wan-links/link-1/probe-run/',
        )

    def test_permissions_are_registered(self):
        from netops.monitoring.views import WanLinkViewSet

        for action in ('line_sla', 'quality_slots', 'probe_samples', 'probe_run'):
            self.assertEqual(WanLinkViewSet.rbac_permissions[action], 'netops.wan.view')


class WriteActionPermissionTests(SimpleTestCase):
    def test_telemetry_publish_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied
        from netops.monitoring.telemetry_views import TelemetryViewSet
        view = TelemetryViewSet()
        request = SimpleNamespace(user=object(), data={})
        with patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaises(PermissionDenied):
                view.publish_template(request, template_id='t1')

    def test_wan_test_config_requires_manage(self):
        from rest_framework.exceptions import PermissionDenied
        from netops.monitoring.views import WanLinkViewSet
        view = WanLinkViewSet()
        request = SimpleNamespace(user=object(), data={})
        with patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaises(PermissionDenied):
                view.test_config(request, pk='w1')
