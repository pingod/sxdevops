"""终端位置漂移历史适配层与路由的单元测试。

数据库连接为桩对象，不访问真实数据库。
"""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import endpoint_history_ops, views as network_views
from netops.network.views import IpLocatorViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeConn:
    """按 SQL 特征路由的历史/设备查询桩。"""

    def __init__(self, *, history_rows=None, device_rows=None, visible_rows=None):
        self.history_rows = history_rows or []
        self.device_rows = device_rows or []
        self.visible_rows = visible_rows or []
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self

    def fetchall(self):
        sql = self.executed[-1][0] if self.executed else ''
        if 'FROM endpoint_history' in sql:
            return list(self.history_rows)
        if 'FROM devices d WHERE' in sql:
            return list(self.visible_rows)
        if 'FROM devices WHERE' in sql:
            return list(self.device_rows)
        return []


def _scope(*, tenant_id=None, site_ids=None, device_group_ids=None):
    return SimpleNamespace(
        tenant_id=tenant_id, site_ids=site_ids, device_group_ids=device_group_ids,
    )


def _patch_scope(scope):
    return mock.patch(
        'netops.engine.services.rack_scope_service.allowed_resource_scope',
        return_value=scope,
    )


def _now_iso(hours_ago=0):
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).replace(
        microsecond=0,
    ).isoformat()


def _row(**overrides):
    row = {
        'id': 'hist-1', 'ip': '192.0.2.10', 'mac': 'aa:bb:cc:00:00:01',
        'old_switch_id': 'dev-1', 'old_switch_port': 'Gi0/1', 'old_vlan': '100',
        'new_switch_id': 'dev-2', 'new_switch_port': 'Gi0/2', 'new_vlan': '200',
        'drift_type': 'drift', 'detected_at': _now_iso(1),
        'internal_marker': 'drop-me',
    }
    row.update(overrides)
    return row


DEVICES = [
    {'id': 'dev-1', 'hostname': 'sw-1'},
    {'id': 'dev-2', 'hostname': 'sw-2'},
]


class ParamTests(SimpleTestCase):
    def test_page_params_clamp(self):
        self.assertEqual(endpoint_history_ops.page_params(0, 0), (1, 50))
        self.assertEqual(endpoint_history_ops.page_params(-3, 1000), (1, 200))
        self.assertEqual(endpoint_history_ops.page_params('x', 'y'), (1, 50))

    def test_drift_type_normalization(self):
        self.assertEqual(endpoint_history_ops.normalize_drift_type(''), '')
        self.assertEqual(endpoint_history_ops.normalize_drift_type('ALL'), '')
        self.assertEqual(endpoint_history_ops.normalize_drift_type('DRIFT'), 'drift')
        with self.assertRaisesMessage(ValueError, '不支持'):
            endpoint_history_ops.normalize_drift_type('roam')

    def test_hours_window_validation(self):
        self.assertIsNone(endpoint_history_ops.normalize_hours(''))
        self.assertEqual(endpoint_history_ops.normalize_hours('24'), 24)
        with self.assertRaisesMessage(ValueError, '整数'):
            endpoint_history_ops.normalize_hours('1.5')
        with self.assertRaisesMessage(ValueError, '1-720'):
            endpoint_history_ops.normalize_hours(0)
        with self.assertRaisesMessage(ValueError, '1-720'):
            endpoint_history_ops.normalize_hours(721)


class ListingTests(SimpleTestCase):
    def test_lists_whitelisted_fields_with_device_names(self):
        conn = FakeConn(history_rows=[_row()], device_rows=DEVICES)
        with _patch_scope(_scope()):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER)
        self.assertEqual(payload['total'], 1)
        self.assertFalse(payload['scope_limited'])
        item = payload['items'][0]
        self.assertEqual(
            set(item), set(endpoint_history_ops._ENTRY_FIELDS),
        )
        self.assertEqual(item['old_device_name'], 'sw-1')
        self.assertEqual(item['new_device_name'], 'sw-2')
        self.assertNotIn('internal_marker', item)

    def test_restricted_scope_filters_and_hides_old_device(self):
        rows = [
            _row(id='h1', old_switch_id='dev-9', new_switch_id='dev-1'),
            _row(id='h2', old_switch_id='dev-1', new_switch_id='dev-9'),
        ]
        conn = FakeConn(
            history_rows=rows, device_rows=DEVICES, visible_rows=[{'id': 'dev-1'}],
        )
        with _patch_scope(_scope(site_ids=('site-1',))):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER)
        self.assertTrue(payload['scope_limited'])
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(item['id'], 'h1')
        self.assertEqual(item['new_device_id'], 'dev-1')
        # 旧设备在授权范围外，旧位置字段清空。
        self.assertEqual(item['old_device_id'], '')
        self.assertEqual(item['old_device_name'], '')
        self.assertEqual(item['old_port'], '')
        self.assertEqual(item['old_vlan'], '')

    def test_keyword_and_drift_type_filters_reach_sql(self):
        conn = FakeConn(history_rows=[], device_rows=[])
        with _patch_scope(_scope()):
            endpoint_history_ops.list_endpoint_history(
                conn, USER, keyword='192.0.2.10', drift_type='drift',
            )
        sql, params = conn.executed[0]
        self.assertIn('lower(COALESCE(eh.ip', sql)
        self.assertIn('eh.drift_type = ?', sql)
        self.assertIn('%192.0.2.10%', params)
        self.assertIn('drift', params)

    def test_hours_window_filters_old_rows(self):
        rows = [_row(id='recent', detected_at=_now_iso(1)),
                _row(id='old', detected_at=_now_iso(48))]
        conn = FakeConn(history_rows=rows, device_rows=DEVICES)
        with _patch_scope(_scope()):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER, hours=24)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'recent')
        self.assertEqual(payload['hours'], 24)

    def test_legacy_timestamp_format_is_parsed(self):
        legacy = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime(
            '%Y-%m-%d %H:%M:%S',
        )
        conn = FakeConn(
            history_rows=[_row(detected_at=legacy)], device_rows=DEVICES,
        )
        with _patch_scope(_scope()):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER, hours=24)
        self.assertEqual(payload['total'], 1)

    def test_unparsable_timestamp_dropped_when_window_set(self):
        conn = FakeConn(history_rows=[_row(detected_at='not-a-time')], device_rows=DEVICES)
        with _patch_scope(_scope()):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER, hours=24)
        self.assertEqual(payload['total'], 0)

    def test_pagination_and_counts(self):
        rows = [_row(id=f'h{i}', new_switch_id='dev-1') for i in range(5)]
        conn = FakeConn(history_rows=rows, device_rows=DEVICES)
        with _patch_scope(_scope()):
            payload = endpoint_history_ops.list_endpoint_history(
                conn, USER, page=2, page_size=2,
            )
        self.assertEqual(payload['total'], 5)
        self.assertEqual(len(payload['items']), 2)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['device_count'], 1)

    def test_scan_cap_marks_truncated(self):
        rows = [_row(id=f'h{i}') for i in range(3)]
        conn = FakeConn(history_rows=rows, device_rows=DEVICES)
        with _patch_scope(_scope()), mock.patch.object(
            endpoint_history_ops, 'MAX_SCAN', 3,
        ):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER)
        self.assertTrue(payload['truncated'])

    def test_empty_scope_fails_closed(self):
        conn = FakeConn(history_rows=[_row()], device_rows=DEVICES, visible_rows=[])
        with _patch_scope(_scope(device_group_ids=('g1',))):
            payload = endpoint_history_ops.list_endpoint_history(conn, USER)
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['items'], [])


class RouteTests(SimpleTestCase):
    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-ip-locator-endpoint-history'),
            '/api/netops/ip-locator/endpoint-history/',
        )

    def test_permission_registered(self):
        self.assertEqual(
            IpLocatorViewSet.rbac_permissions['endpoint_history'], 'netops.locate.view',
        )


class ViewTests(SimpleTestCase):
    def _request(self, params=None):
        return SimpleNamespace(
            data={},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )

    def test_view_forwards_filters_and_pagination(self):
        conn = FakeConn()
        view = IpLocatorViewSet()
        view.request = self._request(params={
            'page': '2', 'page_size': '100', 'q': 'core', 'hours': '24',
        })
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            endpoint_history_ops, 'list_endpoint_history',
            return_value={'total': 0, 'items': []},
        ) as listing:
            response = view.endpoint_history(view.request)
        self.assertEqual(response.status_code, 200)
        kwargs = listing.call_args.kwargs
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 100)
        self.assertEqual(kwargs['keyword'], 'core')
        self.assertEqual(kwargs['hours'], '24')
        self.assertEqual(kwargs['drift_type'], 'all')

    def test_view_translates_invalid_hours(self):
        conn = FakeConn()
        view = IpLocatorViewSet()
        view.request = self._request(params={'hours': '0'})
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            with self.assertRaises(ValidationError):
                view.endpoint_history(view.request)
