"""Grafana 告警 Webhook 接入的单元测试（不访问数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.urls import resolve, reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import grafana_webhook
from netops.monitoring import webhook_views
from netops.monitoring.webhook_views import GrafanaAlertWebhookView


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class FakeConn:
    def __init__(self, responses=None, fail_fragment=None):
        self.responses = responses or {}
        self.fail_fragment = fail_fragment
        self.calls = []
        self.committed = 0
        self.rolled_back = 0

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if self.fail_fragment and self.fail_fragment in sql:
            raise RuntimeError('write failed')
        for fragment, rows in self.responses.items():
            if fragment in sql:
                return FakeCursor(rows)
        return FakeCursor()

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1

    def statements(self, fragment):
        return [(sql, params) for sql, params in self.calls if fragment in sql]


def _request(data=None, token=None, method='POST'):
    headers = {}
    if token is not None:
        headers[webhook_views.TOKEN_HEADER] = token
    return SimpleNamespace(method=method, headers=headers, data=data)


def _alert(**overrides):
    item = {
        'status': 'firing',
        'fingerprint': 'fp-1',
        'startsAt': '2026-12-04T00:00:00Z',
        'labels': {'alertname': 'HighCPU', 'severity': 'critical', 'hostname': 'core-1'},
        'annotations': {'summary': 'CPU 过高', 'description': '核心设备 CPU 超过阈值'},
    }
    item.update(overrides)
    return item


class RouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-alert-grafana-webhook'),
            '/api/netops/alerts/webhook/grafana/',
        )

    def test_route_resolves_to_webhook_view(self):
        match = resolve('/api/netops/alerts/webhook/grafana/')
        self.assertIs(match.func.cls, GrafanaAlertWebhookView)

    def test_view_allows_anonymous_requests(self):
        view = GrafanaAlertWebhookView()
        view.request = _request()
        self.assertEqual(
            [type(item).__name__ for item in view.get_permissions()],
            ['AllowAny'],
        )
        self.assertEqual(GrafanaAlertWebhookView.authentication_classes, [])


class ParsePayloadTests(SimpleTestCase):
    def test_single_alert_payload_is_accepted(self):
        records = grafana_webhook.parse_payload(_alert())
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record['title'], 'CPU 过高')
        self.assertEqual(record['severity'], 'critical')
        self.assertEqual(record['message'], '核心设备 CPU 超过阈值')
        self.assertTrue(record['dedupe_key'].startswith('grafana:'))
        self.assertEqual(record['supplied_hostname'], 'core-1')

    def test_alerts_array_and_severity_mapping(self):
        payload = {
            'alerts': [
                _alert(labels={'alertname': 'A', 'severity': 'warn'}),
                _alert(labels={'alertname': 'B', 'severity': 'fatal'}),
                _alert(labels={'alertname': 'C', 'severity': 'unknown'}),
            ],
        }
        records = grafana_webhook.parse_payload(payload)
        self.assertEqual([r['severity'] for r in records], ['warning', 'critical', 'major'])

    def test_resolved_status(self):
        self.assertTrue(grafana_webhook.parse_payload(_alert(status='resolved'))[0]['is_resolved'])
        self.assertTrue(grafana_webhook.parse_payload(_alert(status='ok'))[0]['is_resolved'])
        self.assertFalse(grafana_webhook.parse_payload(_alert(status='firing'))[0]['is_resolved'])

    def test_fingerprint_makes_dedupe_key_stable(self):
        first = grafana_webhook.parse_payload(_alert())[0]['dedupe_key']
        second = grafana_webhook.parse_payload(_alert(startsAt='2026-12-04T01:00:00Z'))[0]['dedupe_key']
        self.assertEqual(first, second)

    def test_missing_fingerprint_uses_alert_identity(self):
        payload = _alert(fingerprint='')
        first = grafana_webhook.parse_payload(payload)[0]['dedupe_key']
        second = grafana_webhook.parse_payload(_alert(fingerprint=''))[0]['dedupe_key']
        self.assertEqual(first, second)

    def test_interface_and_ip_labels_are_projected(self):
        payload = _alert(labels={
            'alertname': 'PortDown', 'instance': '10.0.0.8:161', 'ifName': 'GE0/1',
        })
        record = grafana_webhook.parse_payload(payload)[0]
        self.assertEqual(record['interface_name'], 'GE0/1')
        self.assertEqual(record['ip_address'], '10.0.0.8')
        self.assertEqual(record['ip_lookup'], '10.0.0.8')

    def test_text_fields_are_truncated(self):
        payload = _alert(annotations={'summary': 'x' * 1000, 'description': 'y' * 5000})
        record = grafana_webhook.parse_payload(payload)[0]
        self.assertEqual(len(record['title']), grafana_webhook.MAX_TITLE)
        self.assertEqual(len(record['message']), grafana_webhook.MAX_MESSAGE)

    def test_too_many_alerts_are_rejected(self):
        payload = {'alerts': [_alert() for _ in range(grafana_webhook.MAX_ALERTS + 1)]}
        with self.assertRaisesMessage(ValueError, '单次最多接收'):
            grafana_webhook.parse_payload(payload)

    def test_invalid_payloads_are_rejected(self):
        with self.assertRaises(ValueError):
            grafana_webhook.parse_payload([])
        with self.assertRaises(ValueError):
            grafana_webhook.parse_payload({'alerts': 'bad'})
        with self.assertRaises(ValueError):
            grafana_webhook.parse_payload({'alerts': ['bad']})


class IngestTests(SimpleTestCase):
    def test_new_alert_is_inserted_with_activity(self):
        conn = FakeConn({
            'FROM devices': [{'id': 'dev-1', 'hostname': 'core-1', 'ip_address': '10.0.0.8'}],
        })
        result = grafana_webhook.ingest(conn, {'alerts': [_alert()]})

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['received_count'], 1)
        processed = result['processed'][0]
        self.assertEqual(processed['status'], 'active')
        self.assertTrue(processed['alert_id'])

        inserts = conn.statements('INSERT INTO alert_events')
        self.assertEqual(len(inserts), 1)
        params = inserts[0][1]
        self.assertEqual(params[0], processed['alert_id'])
        self.assertEqual(params[2], 'critical')
        self.assertEqual(params[3], 'CPU 过高')
        self.assertEqual(params[5], 'dev-1')
        self.assertIsNone(params[8])
        self.assertEqual(params[9], 'open')

        activity = conn.statements('INSERT INTO alert_activity')
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity[0][1][2], 'OPENED')
        self.assertIn('grafana_alert', activity[0][1][5])
        self.assertEqual(conn.committed, 1)

    def test_existing_active_alert_is_refreshed(self):
        payload = {'alerts': [_alert(fingerprint='fp')]}
        dedupe_key = grafana_webhook.parse_payload(payload)[0]['dedupe_key']
        conn = FakeConn({
            'FROM alert_events': [{
                'id': 'alert-1', 'dedupe_key': dedupe_key, 'created_at': '2026-12-04T00:00:00Z',
            }],
        })
        result = grafana_webhook.ingest(conn, payload)

        self.assertEqual(result['processed'][0]['alert_id'], 'alert-1')
        updates = conn.statements('UPDATE alert_events')
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0][1][4], 'alert-1')
        self.assertEqual(len(conn.statements('INSERT INTO alert_activity')), 0)

    def test_resolved_alert_closes_existing_event(self):
        payload = {'alerts': [_alert(fingerprint='fp', status='resolved')]}
        dedupe_key = grafana_webhook.parse_payload(payload)[0]['dedupe_key']
        conn = FakeConn({
            'FROM alert_events': [{
                'id': 'alert-1', 'dedupe_key': dedupe_key, 'created_at': '2026-12-04T00:00:00Z',
            }],
        })
        result = grafana_webhook.ingest(conn, payload)

        self.assertEqual(result['processed'][0]['status'], 'resolved')
        updates = conn.statements('UPDATE alert_events')
        self.assertEqual(len(updates), 1)
        self.assertIn('workflow_status', updates[0][0])
        activity = conn.statements('INSERT INTO alert_activity')
        self.assertEqual(activity[0][1][2], 'RESOLVED')
        self.assertEqual(activity[0][1][3], 'open')
        self.assertEqual(activity[0][1][4], 'resolved')

    def test_resolved_alert_without_existing_event_writes_nothing(self):
        conn = FakeConn()
        result = grafana_webhook.ingest(conn, {'alerts': [_alert(status='resolved')]})

        self.assertIsNone(result['processed'][0]['alert_id'])
        self.assertEqual(conn.statements('INSERT INTO alert_events'), [])
        self.assertEqual(conn.statements('UPDATE alert_events'), [])
        self.assertEqual(conn.statements('INSERT INTO alert_activity'), [])
        self.assertEqual(conn.committed, 1)

    def test_duplicate_alerts_in_one_payload_reuse_first_event(self):
        conn = FakeConn()
        payload = {'alerts': [
            _alert(fingerprint='dup', status='firing'),
            _alert(fingerprint='dup', status='resolved'),
        ]}
        result = grafana_webhook.ingest(conn, payload)

        first, second = result['processed']
        self.assertEqual(first['alert_id'], second['alert_id'])
        self.assertEqual(second['status'], 'resolved')
        inserts = conn.statements('INSERT INTO alert_events')
        self.assertEqual(len(inserts), 1)
        self.assertIsNotNone(inserts[0][1][8])
        activity = conn.statements('INSERT INTO alert_activity')
        self.assertEqual([row[1][2] for row in activity], ['OPENED', 'RESOLVED'])

    def test_device_resolution_by_ip_and_id(self):
        conn = FakeConn({
            'FROM devices': [
                {'id': 'dev-1', 'hostname': 'core-1', 'ip_address': '10.0.0.8'},
                {'id': 'dev-2', 'hostname': 'core-2', 'ip_address': '10.0.0.9'},
            ],
        })
        payload = {'alerts': [
            _alert(fingerprint='a', labels={'alertname': 'A', 'instance': '10.0.0.9'}),
            _alert(fingerprint='b', labels={'alertname': 'B', 'device_id': 'dev-1'}),
        ]}
        grafana_webhook.ingest(conn, payload)

        device_ids = [row[1][5] for row in conn.statements('INSERT INTO alert_events')]
        self.assertEqual(device_ids, ['dev-2', 'dev-1'])

    def test_write_failure_rolls_back(self):
        conn = FakeConn(fail_fragment='INSERT INTO alert_events')
        with self.assertRaises(RuntimeError):
            grafana_webhook.ingest(conn, {'alerts': [_alert()]})
        self.assertEqual(conn.committed, 0)
        self.assertEqual(conn.rolled_back, 1)

    def test_empty_payload_returns_ok(self):
        conn = FakeConn()
        result = grafana_webhook.ingest(conn, {})
        self.assertEqual(result['received_count'], 0)
        self.assertEqual(result['processed'], [])


class WebhookViewTests(SimpleTestCase):
    @override_settings(NETOPS_GRAFANA_WEBHOOK_TOKEN='')
    def test_unconfigured_token_returns_503(self):
        response = GrafanaAlertWebhookView().post(_request(data={'alerts': []}, token='x'))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data['code'], 'webhook_not_configured')

    @override_settings(NETOPS_GRAFANA_WEBHOOK_TOKEN='secret')
    def test_invalid_token_returns_403(self):
        response = GrafanaAlertWebhookView().post(_request(data={'alerts': []}, token='wrong'))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'webhook_token_invalid')

    @override_settings(NETOPS_GRAFANA_WEBHOOK_TOKEN='secret')
    def test_non_object_payload_returns_400(self):
        response = GrafanaAlertWebhookView().post(_request(data=[1, 2], token='secret'))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], 'invalid_payload')

    @override_settings(NETOPS_GRAFANA_WEBHOOK_TOKEN='secret')
    def test_valid_request_delegates_to_ingest(self):
        conn = FakeConn()
        payload = {'alerts': [_alert()]}
        with mock.patch.object(webhook_views, 'engine_connection', lambda: _connection(conn)), \
                mock.patch.object(
                    webhook_views.grafana_webhook, 'ingest',
                    return_value={'status': 'ok', 'received_count': 1, 'processed': []},
                ) as ingest:
            response = GrafanaAlertWebhookView().post(_request(data=payload, token='secret'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['received_count'], 1)
        ingest.assert_called_once_with(conn, payload)


class DedupeAndTokenTests(SimpleTestCase):
    def test_dedupe_key_does_not_collide_on_delimiters(self):
        first = grafana_webhook._dedupe_key({}, {'alertname': 'a|b'}, 'a|b', 'c', '-')
        second = grafana_webhook._dedupe_key({}, {'alertname': 'a'}, 'a', 'b|c', '-')
        self.assertNotEqual(first, second)

    @override_settings(NETOPS_GRAFANA_WEBHOOK_TOKEN='secret')
    def test_non_ascii_token_is_rejected_without_crashing(self):
        view = GrafanaAlertWebhookView()
        response = view.post(_request(token='\u4e2d\u6587'))
        self.assertEqual(response.status_code, 403)

    def test_ingest_serializes_dedupe_keys(self):
        conn = FakeConn()
        with mock.patch.object(grafana_webhook, '_device_maps', return_value=({}, {}, {})):
            grafana_webhook.ingest(conn, {'alerts': [_alert()]})
        self.assertTrue(conn.statements('pg_advisory_xact_lock'))
