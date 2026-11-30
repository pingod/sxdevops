"""Wave 3 监控、告警、拓扑、WAN 与容量的单元测试（不访问 nexora 数据库）。"""
import os

from django.test import SimpleTestCase

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_service, capacity_service, services, topology_service
from netops.monitoring.urls import router


class MonitoringRouteTests(SimpleTestCase):
    def test_monitoring_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {
            'monitoring', 'alerts', 'topology', 'wan-links', 'capacity',
            'telemetry',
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