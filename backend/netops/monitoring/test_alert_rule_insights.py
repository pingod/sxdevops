"""告警规则洞察接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import alert_rule_insights
from netops.monitoring import alert_config_views
from netops.monitoring.alert_config_views import AlertConfigViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeRow(dict):
    pass


class FakeConn:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


@contextmanager
def _connection(conn):
    yield conn


def _request(params=None):
    return SimpleNamespace(
        method='GET',
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _scope(site_ids=None, device_group_ids=None, tenant_id=None):
    return SimpleNamespace(
        site_ids=site_ids, device_group_ids=device_group_ids, tenant_id=tenant_id,
    )


class AlertInsightRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-alert-config-notification-groups'),
            '/api/netops/alert-config/notification-groups/',
        )
        self.assertEqual(
            reverse('netops-alert-config-scope-catalog'),
            '/api/netops/alert-config/scope-catalog/',
        )
        self.assertEqual(
            reverse('netops-alert-config-rule-preview'),
            '/api/netops/alert-config/rule-preview/',
        )
        self.assertEqual(
            reverse('netops-alert-config-rule-history'),
            '/api/netops/alert-config/rule-history/',
        )

    def test_actions_are_read_only(self):
        for action in ('notification_groups', 'scope_catalog', 'rule_preview', 'rule_history'):
            self.assertEqual(set(getattr(AlertConfigViewSet, action).mapping), {'get'})

    def test_insights_require_view_permission(self):
        self.assertEqual(
            AlertConfigViewSet.required_permissions, ('netops.alert.view',),
        )


class NormalizeTests(SimpleTestCase):
    def test_search_accepts_and_trims(self):
        self.assertEqual(alert_rule_insights.normalize_search('  sw-1 '), 'sw-1')

    def test_search_rejects_too_long(self):
        with self.assertRaisesMessage(ValueError, '搜索关键词不能超过'):
            alert_rule_insights.normalize_search('x' * 129)

    def test_rule_id_rejects_too_long(self):
        with self.assertRaisesMessage(ValueError, '规则 ID 不能超过'):
            alert_rule_insights.normalize_rule_id('r' * 129)

    def test_device_ids_are_deduplicated(self):
        self.assertEqual(
            alert_rule_insights.parse_device_ids(' device-1, device-2 ,device-1 '),
            ['device-1', 'device-2'],
        )

    def test_device_ids_reject_too_many(self):
        with self.assertRaisesMessage(ValueError, '一次最多解析 200 个设备'):
            alert_rule_insights.parse_device_ids(
                ','.join(f'device-{index}' for index in range(201)),
            )

    def test_limit_defaults_and_bounds(self):
        self.assertEqual(alert_rule_insights.parse_limit(None), 20)
        self.assertEqual(alert_rule_insights.parse_limit('50'), 50)
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1 到 100 之间'):
            alert_rule_insights.parse_limit('0')
        with self.assertRaisesMessage(ValueError, 'limit 必须在 1 到 100 之间'):
            alert_rule_insights.parse_limit('101')
        with self.assertRaisesMessage(ValueError, 'limit 必须是整数'):
            alert_rule_insights.parse_limit('abc')


class NotificationGroupTests(SimpleTestCase):
    def _call(self, rows=None):
        engine = mock.Mock(return_value=rows if rows is not None else [
            {'name': 'net-ops', 'member_count': 3},
        ])
        with mock.patch.object(
            alert_rule_insights, '_service',
            return_value=SimpleNamespace(list_notification_groups=engine),
        ):
            payload = alert_rule_insights.load_notification_groups(None)
        return payload, engine

    def test_returns_name_and_member_count_only(self):
        payload, engine = self._call()
        engine.assert_called_once_with(None)
        self.assertEqual(payload['items'], [{'name': 'net-ops', 'member_count': 3}])
        self.assertTrue(payload['generated_at'])

    def test_ignores_non_dict_rows(self):
        payload, _engine = self._call([{'name': 'a', 'member_count': '2'}, 'bad'])
        self.assertEqual(payload['items'], [{'name': 'a', 'member_count': 2}])


class ScopeCatalogTests(SimpleTestCase):
    def _engine_payload(self):
        return {
            'sites': [{'value': 'site-1', 'count': 4}],
            'roles': [{'value': 'core', 'count': 2}],
            'categories': [{'value': 'Network', 'count': 4}],
            'platforms': [{'value': 'nxos', 'count': 3}],
            'devices': [{
                'id': 'device-1',
                'hostname': 'sw-1',
                'ip_address': '192.0.2.10',
                'platform': 'nxos',
                'role': 'core',
                'site': 'site-1',
                'category': 'Network',
                'status': 'online',
                'serial_number': 'must-not-leak',
                'asset_tag': 'tag-1',
                'management_ip': '192.0.2.11',
            }],
            'device_total': 1,
            'missing_device_ids': ['device-9'],
        }

    def _call(self, scope=None, search='', device_ids=None):
        conn = FakeConn()
        engine = mock.Mock(return_value=self._engine_payload())
        with mock.patch.object(
            alert_rule_insights, 'resource_scope', return_value=scope or _scope(),
        ), mock.patch.object(
            alert_rule_insights, '_service',
            return_value=SimpleNamespace(get_scope_catalog=engine),
        ):
            payload = alert_rule_insights.load_scope_catalog(
                conn, USER, search=search, device_ids=device_ids,
            )
        return payload, engine

    def test_passes_scope_and_filters_to_engine(self):
        _payload, engine = self._call(
            scope=_scope(site_ids=('site-1',), device_group_ids=('group-1',), tenant_id=None),
            search='sw', device_ids=['device-1'],
        )
        self.assertEqual(
            engine.call_args.args, (None,),
        )
        self.assertEqual(engine.call_args.kwargs, {
            'search': 'sw',
            'device_ids': ['device-1'],
            'site_ids': ('site-1',),
            'device_group_ids': ('group-1',),
        })

    def test_devices_are_whitelisted(self):
        payload, _engine = self._call()
        device = payload['devices'][0]
        self.assertEqual(set(device), set(alert_rule_insights._DEVICE_FIELDS))
        self.assertNotIn('serial_number', device)
        self.assertNotIn('asset_tag', device)
        self.assertNotIn('management_ip', device)

    def test_options_and_counts_are_projected(self):
        payload, _engine = self._call()
        self.assertEqual(payload['sites'], [{'value': 'site-1', 'count': 4}])
        self.assertEqual(payload['device_total'], 1)
        self.assertEqual(payload['missing_device_ids'], ['device-9'])
        self.assertTrue(payload['generated_at'])

    def test_empty_payload_returns_empty_collections(self):
        conn = FakeConn()
        with mock.patch.object(
            alert_rule_insights, 'resource_scope', return_value=_scope(),
        ), mock.patch.object(
            alert_rule_insights, '_service',
            return_value=SimpleNamespace(get_scope_catalog=mock.Mock(return_value=None)),
        ):
            payload = alert_rule_insights.load_scope_catalog(conn, USER)
        self.assertEqual(payload['devices'], [])
        self.assertEqual(payload['sites'], [])
        self.assertEqual(payload['device_total'], 0)


class RulePreviewTests(SimpleTestCase):
    def _call(self, payload='default'):
        engine = mock.Mock(return_value={
            'alerts_24h': 12,
            'resolved_24h': 5,
            'repeated_key_count': 2,
            'top_repeated_alerts': [{
                'dedupe_key': 'if-down-device-1',
                'title': '接口中断',
                'severity': 'major',
                'event_count': 4,
                'last_seen': '2026-12-02T08:00:00+00:00',
            }],
            'open_alert_groups': [{'title': 'CPU 高', 'severity': 'warning', 'open_count': 3}],
        } if payload == 'default' else payload)
        with mock.patch.object(
            alert_rule_insights, '_service',
            return_value=SimpleNamespace(get_rules_preview=engine),
        ):
            return alert_rule_insights.load_rule_preview()

    def test_projects_preview_counts(self):
        payload = self._call()
        self.assertEqual(payload['alerts_24h'], 12)
        self.assertEqual(payload['resolved_24h'], 5)
        self.assertEqual(payload['repeated_key_count'], 2)
        self.assertEqual(payload['top_repeated_alerts'][0]['event_count'], 4)
        self.assertEqual(payload['open_alert_groups'][0]['open_count'], 3)

    def test_empty_payload_returns_zeros(self):
        payload = self._call(None)
        self.assertEqual(payload['alerts_24h'], 0)
        self.assertEqual(payload['top_repeated_alerts'], [])
        self.assertEqual(payload['open_alert_groups'], [])


class RuleHistoryTests(SimpleTestCase):
    def _call(self, rows=None, **kwargs):
        engine = mock.Mock(return_value=rows if rows is not None else [{
            'id': 'history-1',
            'rule_id': 'rule-1',
            'changed_by': 'tester',
            'created_at': '2026-12-02T07:00:00+00:00',
            'snapshot': {
                'name': 'CPU 高',
                'metric_type': 'cpu_util',
                'severity': 'warning',
                'threshold': 85.04,
                'enabled': 1,
                'notification_channels': ['feishu', 'email'],
                'tenant_id': 'tenant-default',
                'secret_token': 'must-not-leak',
            },
        }])
        with mock.patch.object(
            alert_rule_insights, '_service',
            return_value=SimpleNamespace(list_rule_history=engine),
        ):
            payload = alert_rule_insights.load_rule_history(**kwargs)
        return payload, engine

    def test_passes_limit_rule_and_tenant(self):
        _payload, engine = self._call(limit=5, rule_id='rule-1', tenant_id=None)
        self.assertEqual(engine.call_args.kwargs, {
            'limit': 5, 'rule_id': 'rule-1', 'tenant_id': None,
        })

    def test_blank_rule_id_becomes_none(self):
        _payload, engine = self._call(limit=20, rule_id='', tenant_id=None)
        self.assertIsNone(engine.call_args.kwargs['rule_id'])

    def test_snapshot_is_whitelisted_and_normalized(self):
        payload, _engine = self._call()
        snapshot = payload['items'][0]['snapshot']
        self.assertEqual(set(snapshot), set(alert_rule_insights._SNAPSHOT_FIELDS))
        self.assertNotIn('tenant_id', snapshot)
        self.assertNotIn('secret_token', snapshot)
        self.assertEqual(snapshot['threshold'], 85.0)
        self.assertTrue(snapshot['enabled'])
        self.assertEqual(snapshot['notification_channels'], ['feishu', 'email'])

    def test_empty_history_returns_empty_items(self):
        payload, _engine = self._call(rows=[])
        self.assertEqual(payload['items'], [])


class AlertInsightViewTests(SimpleTestCase):
    def _call(self, action_name, params=None, *, target=None, scope=None):
        conn = FakeConn()
        method = getattr(AlertConfigViewSet, action_name)
        with mock.patch.object(
            alert_config_views, 'engine_connection', lambda: _connection(conn),
        ), mock.patch.object(
            AlertConfigViewSet, 'netops_user', lambda self: USER,
        ), mock.patch.object(
            alert_rule_insights, 'resource_scope', return_value=scope or _scope(),
        ), mock.patch.object(
            alert_rule_insights, '_service',
            return_value=target or SimpleNamespace(
                list_notification_groups=mock.Mock(return_value=[]),
                get_scope_catalog=mock.Mock(return_value={}),
                get_rules_preview=mock.Mock(return_value={}),
                list_rule_history=mock.Mock(return_value=[]),
            ),
        ), mock.patch.object(
            alert_config_views, 'mirror_event',
        ) as mirror:
            response = method(AlertConfigViewSet(), _request(params))
        return response, mirror

    def test_notification_groups_returns_items(self):
        response, mirror = self._call('notification_groups')
        self.assertEqual(response.data['items'], [])
        self.assertFalse(mirror.called)

    def test_scope_catalog_returns_whitelisted_payload(self):
        response, _mirror = self._call(
            'scope_catalog', {'search': ' sw ', 'device_ids': 'device-1,device-2'},
        )
        self.assertEqual(response.data['devices'], [])
        self.assertEqual(response.data['device_total'], 0)

    def test_scope_catalog_rejects_long_search(self):
        with self.assertRaises(ValidationError):
            self._call('scope_catalog', {'search': 'x' * 129})

    def test_rule_preview_returns_counts(self):
        response, _mirror = self._call('rule_preview')
        self.assertEqual(response.data['alerts_24h'], 0)

    def test_rule_history_rejects_bad_limit(self):
        with self.assertRaises(ValidationError):
            self._call('rule_history', {'limit': '0'})

    def test_rule_history_passes_filters(self):
        response, mirror = self._call('rule_history', {'limit': '10', 'rule_id': 'rule-1'})
        self.assertEqual(response.data['items'], [])
        self.assertFalse(mirror.called)
