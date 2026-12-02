"""告警关联分析、风暴、投递追踪与生命周期试算的单元测试（不访问数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_analysis
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import AlertViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows=None, one=None):
        self._rows = rows or []
        self._one = one

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._one


class FakeConn:
    """按 SQL 片段返回预置结果的假连接。"""

    def __init__(self, responses=None):
        self.responses = responses or {}
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        for fragment, result in self.responses.items():
            if fragment in sql:
                if isinstance(result, dict):
                    return FakeCursor(one=result)
                return FakeCursor(result)
        return FakeCursor()

    def commit(self):
        return None


def _request(params=None, data=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _alert(**overrides):
    item = {
        'id': 'alert-1',
        'device_id': 'device-1',
        'site_id': 'site-1',
        'type': 'link_down',
        'title': '核心链路中断',
        'severity': 'critical',
        'source': 'device_health',
        'created_at': '2026-12-02T00:00:00Z',
        'correlation_key': 'site-1',
    }
    item.update(overrides)
    return item


class AlertAnalysisRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-alert-correlations', args=['alert-1']),
            '/api/netops/alerts/alert-1/correlations/',
        )
        self.assertEqual(
            reverse('netops-alert-deliveries', args=['alert-1']),
            '/api/netops/alerts/alert-1/deliveries/',
        )
        self.assertEqual(
            reverse('netops-alert-storms'), '/api/netops/alerts/storms/',
        )
        self.assertEqual(
            reverse('netops-alert-analyze-batch'),
            '/api/netops/alerts/analyze-batch/',
        )
        self.assertEqual(
            reverse('netops-alert-health-evaluate'),
            '/api/netops/alerts/health-evaluate/',
        )
        self.assertEqual(
            reverse('netops-alert-dry-run'), '/api/netops/alerts/dry-run/',
        )

    def test_route_resolves_to_alert_viewset(self):
        match = resolve('/api/netops/alerts/analyze-batch/')
        self.assertIs(match.func.cls, AlertViewSet)

    def test_all_analysis_actions_require_view_permission(self):
        for action in (
            'correlations', 'deliveries', 'storms',
            'analyze_batch', 'health_evaluate', 'dry_run',
        ):
            self.assertEqual(
                AlertViewSet.rbac_permissions[action], 'netops.alert.view',
            )


class NormalizeAlertsTests(SimpleTestCase):
    def test_projects_whitelist_fields_only(self):
        items = alert_analysis.normalize_alerts([
            _alert(snmp_community='secret', password='secret'),
        ])
        self.assertEqual(set(items[0]), set(alert_analysis.ALERT_FIELDS))
        self.assertNotIn('snmp_community', items[0])
        self.assertNotIn('password', items[0])

    def test_requires_id_and_rejects_bad_shapes(self):
        with self.assertRaisesMessage(ValueError, 'id'):
            alert_analysis.normalize_alerts([{'title': 'x'}])
        with self.assertRaisesMessage(ValueError, '数组'):
            alert_analysis.normalize_alerts({'alerts': []})
        with self.assertRaisesMessage(ValueError, '对象'):
            alert_analysis.normalize_alerts(['alert-1'])

    def test_limits_alert_count(self):
        with self.assertRaisesMessage(ValueError, '500'):
            alert_analysis.normalize_alerts(
                [_alert(id=f'a-{index}') for index in range(501)],
            )

    def test_long_text_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'title'):
            alert_analysis.normalize_alerts([_alert(title='x' * 300)])


class NormalizeEdgesTests(SimpleTestCase):
    def test_skips_incomplete_edges(self):
        edges = alert_analysis.normalize_edges([
            {'source_node_id': 'node-1'},
            {'source_node_id': 'node-1', 'target_node_id': 'node-2'},
            'not-an-object',
        ])
        self.assertEqual(len(edges), 1)
        self.assertEqual(edges[0]['relation_type'], 'LOGICAL')
        self.assertEqual(edges[0]['status'], 'active')

    def test_rejects_oversized_edge_list(self):
        with self.assertRaisesMessage(ValueError, '2000'):
            alert_analysis.normalize_edges(
                [{'source_node_id': 'a', 'target_node_id': 'b'}] * 2001,
            )


class AnalyzeBatchTests(SimpleTestCase):
    def test_groups_same_scope_alerts_and_detects_storm(self):
        alerts = [
            _alert(id='alert-1'),
            _alert(id='alert-2', title='汇聚链路中断'),
            _alert(id='alert-3', site_id='site-2', correlation_key='site-2'),
        ]
        result = alert_analysis.analyze_batch({
            'alerts': alerts,
            'storm_threshold': 2,
        })
        self.assertEqual(len(result['correlations']), 1)
        link = result['correlations'][0]
        self.assertEqual(link['alert_id'], 'alert-2')
        self.assertEqual(link['root_alert_id'], 'alert-1')
        self.assertEqual(link['correlation_type'], 'same_scope')
        self.assertEqual(link['correlation_label'], '同范围关联')
        self.assertEqual(link['confidence'], 0.9)
        self.assertTrue(result['storm']['is_storm'])
        self.assertEqual(result['storm']['alert_count'], 3)
        self.assertEqual(result['storm']['site_count'], 2)
        self.assertEqual(result['external_calls'], 0)
        self.assertEqual(len(result['rca_candidates']), 3)

    def test_dependency_suppression_marks_downstream_alert(self):
        result = alert_analysis.analyze_batch({
            'alerts': [
                _alert(id='alert-core', device_id='device-core'),
                _alert(id='alert-access', device_id='device-access'),
            ],
            'edges': [{
                'source_node_id': 'device-core',
                'target_node_id': 'device-access',
                'relation_type': 'PHYSICAL',
            }],
        })
        by_id = {item['id']: item for item in result['alerts']}
        self.assertFalse(by_id['alert-core']['is_suppressed'])
        self.assertTrue(by_id['alert-access']['is_suppressed'])
        self.assertEqual(by_id['alert-access']['suppression_type'], 'dependency')
        self.assertEqual(by_id['alert-access']['root_alert_id'], 'alert-core')
        self.assertEqual(
            by_id['alert-access']['suppression_type_label'], '依赖抑制',
        )

    def test_rejects_unknown_window(self):
        with self.assertRaisesMessage(ValueError, '关联时间窗'):
            alert_analysis.analyze_batch({'correlation_window_seconds': 0})
        with self.assertRaisesMessage(ValueError, '风暴告警阈值'):
            alert_analysis.analyze_batch({'storm_threshold': 'many'})

    def test_ignores_non_dict_payload(self):
        result = alert_analysis.analyze_batch(None)
        self.assertEqual(result['alerts'], [])
        self.assertFalse(result['storm']['is_storm'])


class EvaluateHealthTests(SimpleTestCase):
    def test_partial_evidence_is_degraded(self):
        result = alert_analysis.evaluate_health({'icmp': True, 'snmp': False})
        self.assertEqual(result['health']['state'], 'DEGRADED')
        self.assertEqual(result['health']['state_label'], '部分可达')
        self.assertEqual(result['health']['evidence'], ['icmp', 'snmp'])
        self.assertTrue(result['no_data'])
        self.assertEqual(result['external_calls'], 0)

    def test_all_reachable_is_up_without_no_data(self):
        result = alert_analysis.evaluate_health({
            'icmp': 'true', 'snmp': 'yes', 'ssh': 1,
            'last_sample_at': '2099-01-01T00:00:00Z',
        })
        self.assertEqual(result['health']['state'], 'UP')
        self.assertFalse(result['no_data'])

    def test_rejects_bad_boolean_and_timestamp(self):
        with self.assertRaisesMessage(ValueError, '布尔参数'):
            alert_analysis.evaluate_health({'icmp': 'maybe'})
        with self.assertRaisesMessage(ValueError, 'last_sample_at'):
            alert_analysis.evaluate_health({'last_sample_at': 'yesterday'})


class DryRunTests(SimpleTestCase):
    def test_breach_opens_alert_without_for_duration(self):
        first = alert_analysis.dry_run({'state': 'OK', 'breached': True})
        self.assertEqual(first['state'], 'ACTIVE')
        self.assertTrue(first['emit'])
        self.assertEqual(first['event'], 'alert_opened')
        self.assertEqual(first['state_label'], '触发中')
        self.assertEqual(first['counters']['breach_count'], 1)
        self.assertEqual(first['side_effects'], [])

    def test_for_seconds_keeps_pending(self):
        result = alert_analysis.dry_run({
            'state': 'OK', 'breached': True, 'for_seconds': 60,
        })
        self.assertEqual(result['state'], 'PENDING')
        self.assertFalse(result['emit'])
        self.assertEqual(result['reason'], 'for_duration_not_met')

    def test_rejects_unknown_state(self):
        with self.assertRaisesMessage(ValueError, 'state'):
            alert_analysis.dry_run({'state': 'EXPLODED'})


class CorrelationsViewTests(SimpleTestCase):
    def test_correlations_project_evidence_and_labels(self):
        conn = FakeConn({
            'FROM alert_events': {
                'id': 'alert-1', 'title': '核心链路中断', 'resolved_at': None,
            },
            'FROM alert_correlations': [{
                'id': 'corr-1', 'alert_id': 'alert-2', 'root_alert_id': 'alert-1',
                'correlation_type': 'shared_scope', 'confidence': 0.7,
                'evidence_json': '["same_correlation_key", "site-1"]',
                'created_at': '2026-12-02T00:00:00Z',
            }],
        })
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            response = AlertViewSet().correlations(
                _request({'limit': '50'}), pk='alert-1',
            )
        self.assertEqual(response.data['alert_id'], 'alert-1')
        self.assertEqual(response.data['total'], 1)
        item = response.data['items'][0]
        self.assertEqual(item['correlation_label'], '共享范围关联')
        self.assertEqual(item['evidence'], ['same_correlation_key', 'site-1'])
        self.assertNotIn('evidence_json', item)

    def test_missing_alert_raises_404(self):
        conn = FakeConn({'FROM alert_events': None})
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            with self.assertRaisesMessage(Exception, '告警不存在'):
                AlertViewSet().correlations(_request(), pk='alert-x')

    def test_invalid_limit_is_rejected(self):
        conn = FakeConn({
            'FROM alert_events': {'id': 'alert-1', 'title': 'x'},
        })
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            with self.assertRaises(ValidationError):
                AlertViewSet().correlations(_request({'limit': '0'}), pk='alert-1')


class DeliveriesViewTests(SimpleTestCase):
    def test_deliveries_summarize_latest_per_channel(self):
        conn = FakeConn({
            'FROM alert_events': {'id': 'alert-1', 'title': 'x'},
            'FROM alert_delivery_attempts': [
                {
                    'id': 'd-2', 'delivery_id': 'dlv-1', 'alert_id': 'alert-1',
                    'channel': 'email', 'event_kind': 'active', 'attempt_no': 2,
                    'status': 'succeeded', 'error_code': '', 'error_summary': '',
                    'provider_class': 'smtp', 'recipient_count': 2,
                    'started_at': '2026-12-02T00:00:01Z',
                    'finished_at': '2026-12-02T00:00:02Z',
                    'created_at': '2026-12-02T00:00:01Z',
                },
                {
                    'id': 'd-1', 'delivery_id': 'dlv-1', 'alert_id': 'alert-1',
                    'channel': 'email', 'event_kind': 'active', 'attempt_no': 1,
                    'status': 'failed', 'error_code': 'smtp_timeout',
                    'error_summary': '连接超时', 'provider_class': 'smtp',
                    'recipient_count': 2, 'started_at': '2026-12-02T00:00:00Z',
                    'finished_at': '2026-12-02T00:00:01Z',
                    'created_at': '2026-12-02T00:00:00Z',
                },
            ],
        })
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            response = AlertViewSet().deliveries(_request(), pk='alert-1')
        self.assertEqual(response.data['total'], 2)
        self.assertEqual(response.data['items'][0]['status_label'], '已送达')
        summary = response.data['summary']['email']
        self.assertEqual(summary['status'], 'succeeded')
        self.assertEqual(summary['attempt_no'], 2)
        self.assertEqual(summary['recipient_count'], 2)


class StormsViewTests(SimpleTestCase):
    def test_storms_filter_by_status(self):
        conn = FakeConn({
            'FROM alert_storms': [{
                'id': 'storm-1', 'fingerprint': 'site-1|link_down',
                'window_start': '2026-12-02T00:00:00Z', 'window_end': None,
                'alert_count': 40, 'site_count': 1, 'type_count': 2,
                'status': 'open', 'metadata_json': '{"rule": "v1"}',
            }],
        })
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            response = AlertViewSet().storms(_request({'status': 'open'}))
        self.assertEqual(response.data['total'], 1)
        item = response.data['items'][0]
        self.assertEqual(item['status_label'], '进行中')
        self.assertEqual(item['metadata'], {'rule': 'v1'})
        self.assertNotIn('metadata_json', item)
        sql, params = conn.calls[0]
        self.assertIn('WHERE status = ?', sql)
        self.assertEqual(params[0], 'open')

    def test_storm_status_all_skips_filter(self):
        conn = FakeConn({'FROM alert_storms': []})
        with mock.patch.object(
            monitoring_views, 'engine_connection', lambda: _connection(conn),
        ):
            AlertViewSet().storms(_request({'status': 'all'}))
        sql, params = conn.calls[0]
        self.assertNotIn('WHERE status', sql)
        self.assertEqual(params, (50,))

    def test_invalid_status_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'status'):
            alert_analysis.list_storms(FakeConn(), 'ancient')


class AnalyzeBatchViewTests(SimpleTestCase):
    def test_analyze_batch_does_not_touch_database(self):
        with mock.patch.object(
            monitoring_views, 'engine_connection',
        ) as connection:
            response = AlertViewSet().analyze_batch(
                _request(data={'alerts': [_alert()]}, method='POST'),
            )
        self.assertFalse(connection.called)
        self.assertEqual(response.data['external_calls'], 0)
        self.assertEqual(response.data['alerts'][0]['id'], 'alert-1')

    def test_health_evaluate_and_dry_run(self):
        health = AlertViewSet().health_evaluate(
            _request(data={'icmp': True, 'snmp': False}, method='POST'),
        )
        self.assertEqual(health.data['health']['state'], 'DEGRADED')
        dry = AlertViewSet().dry_run(
            _request(data={'state': 'ACTIVE', 'breached': False}, method='POST'),
        )
        self.assertEqual(dry.data['state'], 'RESOLVED')
        self.assertEqual(dry.data['event'], 'alert_resolved')
