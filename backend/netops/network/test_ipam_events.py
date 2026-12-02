"""IPAM 事件触发增量刷新的适配层、视图与路由测试。

引擎函数、数据库连接与范围校验全部 mock，不访问真实数据库。
"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_event_ops, ipam_event_views
from netops.network.ipam_event_views import IpamEventIngestView, IpamEventListView

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}

SERVICE = 'netops.engine.services.ipam_event_refresh_service'
ENFORCE = 'netops.engine.services.rack_scope_service.enforce_loaded_resource'
AUDIT = 'netops.engine.services.audit_service.log_audit_event'


class _Result:
    def __init__(self, *, row=None, rows=None):
        self._row = row
        self._rows = list(rows or [])

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self, handler=None):
        self.handler = handler or (lambda sql, params: _Result())
        self.executed = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self.handler(sql, params)

    def commit(self):
        self.commits += 1

    def close(self):
        pass


def _device_row(**overrides):
    row = {
        'id': 'device-1',
        'hostname': 'sw-demo-1',
        'ip_address': '192.0.2.10',
        'site_id': 'site-1',
        'device_group_id': '',
        'site_tenant_id': '',
    }
    row.update(overrides)
    return row


def _event_row(**overrides):
    row = {
        'id': 'evt-1',
        'device_id': 'device-1',
        'target_name': 'sw-demo-1',
        'actor_username': 'tester',
        'summary': '配置变更：sw-demo-1',
        'details_json': '{"event_type": "config_change", "actions": ["invalidated_radix_index"], "hostname": "sw-demo-1"}',
        'created_at': '2026-12-02 09:00:00',
    }
    row.update(overrides)
    return row


def _request(data=None, params=None, method='POST'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-ipam-event-ingest'), '/api/netops/ipam/events/ingest/',
        )
        self.assertEqual(
            reverse('netops-ipam-event-list'), '/api/netops/ipam/events/',
        )

    def test_routes_resolve_to_views(self):
        self.assertIs(
            resolve('/api/netops/ipam/events/ingest/').func.cls,
            IpamEventIngestView,
        )
        self.assertIs(
            resolve('/api/netops/ipam/events/').func.cls,
            IpamEventListView,
        )

    def test_permissions(self):
        self.assertEqual(IpamEventIngestView.required_permissions, ('netops.ipam.manage',))
        self.assertEqual(IpamEventListView.required_permissions, ('netops.ipam.manage',))


class NormalizePayloadTests(SimpleTestCase):
    def test_rejects_unknown_event_type(self):
        with self.assertRaisesMessage(ValueError, '事件类型只接受'):
            ipam_event_ops.normalize_payload({'event_type': 'spanning_tree'})

    def test_requires_device_identity(self):
        with self.assertRaisesMessage(ValueError, '至少填写一项'):
            ipam_event_ops.normalize_payload({'event_type': 'config_change'})

    def test_requires_message_without_event_type(self):
        with self.assertRaisesMessage(ValueError, '必须提供原始消息'):
            ipam_event_ops.normalize_payload({'device_id': 'device-1'})

    def test_rejects_invalid_ip(self):
        with self.assertRaisesMessage(ValueError, '不是合法地址'):
            ipam_event_ops.normalize_payload({
                'event_type': 'link_state_change', 'device_ip': '192.0.2.999',
            })

    def test_rejects_long_message(self):
        with self.assertRaisesMessage(ValueError, '不能超过'):
            ipam_event_ops.normalize_payload({
                'event_type': 'config_change', 'device_id': 'device-1',
                'raw_message': 'x' * 2001,
            })

    def test_debounce_bounds(self):
        with self.assertRaisesMessage(ValueError, '去抖时间'):
            ipam_event_ops.normalize_payload({
                'event_type': 'config_change', 'device_id': 'device-1',
                'debounce_seconds': 9999,
            })
        payload = ipam_event_ops.normalize_payload({
            'event_type': 'config_change', 'device_id': 'device-1',
        })
        self.assertEqual(payload['debounce_seconds'], 30)

    def test_auto_event_type_kept_empty(self):
        payload = ipam_event_ops.normalize_payload({
            'event_type': 'auto', 'device_id': 'device-1',
            'raw_message': '%SYS-5-CONFIG_I: configured from console',
        })
        self.assertEqual(payload['event_type'], '')


class IngestTests(SimpleTestCase):
    def _conn(self, row=_device_row()):
        return _FakeConn(lambda sql, params: _Result(row=row))

    def test_ignored_event_returns_reason(self):
        conn = self._conn()
        with mock.patch(f'{SERVICE}.classify_network_event', return_value='ignored'):
            result = ipam_event_ops.ingest(
                conn, USER, {'event_id': 'x', 'device_id': 'device-1',
                             'event_type': 'auto', 'raw_message': 'nothing here'},
            )
        self.assertFalse(result['accepted'])
        self.assertEqual(result['event_type'], 'ignored')
        self.assertIn('无法识别', result['reason'])

    def test_device_not_found(self):
        conn = _FakeConn(lambda sql, params: _Result(row=None))
        with mock.patch(f'{SERVICE}.classify_network_event', return_value='config_change'):
            result = ipam_event_ops.ingest(
                conn, USER, {'event_type': 'config_change', 'device_id': 'missing'},
            )
        self.assertFalse(result['accepted'])
        self.assertIn('未找到匹配的设备', result['reason'])
        self.assertEqual(result['device'], {})

    def test_accepted_event_writes_audit_and_commits(self):
        conn = self._conn()
        engine_result = {
            'accepted': True, 'debounced': False, 'event_type': 'config_change',
            'device_id': 'device-1',
            'actions': ['invalidated_radix_index', 'queued_single_device_interface_refresh'],
        }
        with mock.patch(f'{SERVICE}.classify_network_event', return_value='config_change'), \
                mock.patch(f'{SERVICE}.ingest_network_change_event', return_value=engine_result), \
                mock.patch(ENFORCE), \
                mock.patch(AUDIT) as audit:
            result = ipam_event_ops.ingest(
                conn, USER, {'event_type': 'config_change', 'device_id': 'device-1'},
                actor='tester',
            )
        self.assertTrue(result['accepted'])
        self.assertFalse(result['debounced'])
        self.assertEqual(result['device']['hostname'], 'sw-demo-1')
        self.assertEqual(result['event_type_label'], '配置变更')
        self.assertEqual(
            result['action_labels'],
            ['已失效 IPAM 前缀索引', '已排队接口增量刷新'],
        )
        audit.assert_called_once()
        self.assertEqual(conn.commits, 1)

    def test_debounced_event_skips_audit(self):
        conn = self._conn()
        engine_result = {
            'accepted': True, 'debounced': True, 'event_type': 'lldp_change',
            'device_id': 'device-1', 'actions': [],
        }
        with mock.patch(f'{SERVICE}.classify_network_event', return_value='lldp_change'), \
                mock.patch(f'{SERVICE}.ingest_network_change_event', return_value=engine_result), \
                mock.patch(ENFORCE), \
                mock.patch(AUDIT) as audit:
            result = ipam_event_ops.ingest(
                conn, USER, {'event_type': 'lldp_change', 'device_id': 'device-1'},
            )
        self.assertTrue(result['accepted'])
        self.assertTrue(result['debounced'])
        audit.assert_not_called()
        self.assertEqual(conn.commits, 0)

    def test_scope_denied_propagates(self):
        conn = self._conn()
        with mock.patch(f'{SERVICE}.classify_network_event', return_value='config_change'), \
                mock.patch(ENFORCE, side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):
                ipam_event_ops.ingest(
                    conn, USER, {'event_type': 'config_change', 'device_id': 'device-1'},
                )

    def test_resolve_by_hostname_and_ip(self):
        seen = {}

        def handler(sql, params):
            seen['sql'] = sql
            seen['params'] = params
            return _Result(row=_device_row())

        conn = _FakeConn(handler)
        with mock.patch(ENFORCE):
            device = ipam_event_ops.resolve_device(conn, USER, hostname='sw-demo-1')
        self.assertEqual(device['id'], 'device-1')
        self.assertIn('LOWER(TRIM(d.hostname))', seen['sql'])

        with mock.patch(ENFORCE):
            ipam_event_ops.resolve_device(conn, USER, device_ip='192.0.2.10')
        self.assertIn('TRIM(d.ip_address)', seen['sql'])


class ListEventsTests(SimpleTestCase):
    def test_scope_filters_rows(self):
        def handler(sql, params):
            if 'FROM devices d WHERE' in sql:
                return _Result(rows=[{'id': 'device-1'}])
            return _Result(rows=[
                _event_row(id='evt-1', device_id='device-1'),
                _event_row(id='evt-2', device_id='device-2', target_name='sw-edge-2'),
            ])

        conn = _FakeConn(handler)
        with mock.patch.object(ipam_event_ops, '_visible_device_ids', return_value={'device-1'}):
            payload = ipam_event_ops.list_events(conn, USER)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['device_id'], 'device-1')
        self.assertEqual(payload['items'][0]['event_type_label'], '配置变更')

    def test_unrestricted_scope_returns_all(self):
        conn = _FakeConn(lambda sql, params: _Result(rows=[_event_row()]))
        with mock.patch.object(ipam_event_ops, '_visible_device_ids', return_value=None):
            payload = ipam_event_ops.list_events(conn, USER)
        self.assertEqual(payload['total'], 1)
        self.assertFalse(payload['truncated'])

    def test_pagination_and_device_filter(self):
        rows = [_event_row(id=f'evt-{index}') for index in range(5)]
        conn = _FakeConn(lambda sql, params: _Result(rows=rows))
        with mock.patch.object(ipam_event_ops, '_visible_device_ids', return_value=None):
            payload = ipam_event_ops.list_events(conn, USER, page=2, page_size=2)
        self.assertEqual(payload['total'], 5)
        self.assertEqual([item['id'] for item in payload['items']], ['evt-2', 'evt-3'])

        with mock.patch.object(ipam_event_ops, '_visible_device_ids', return_value=None):
            ipam_event_ops.list_events(conn, USER, device_id='device-1')
        sql, params = conn.executed[-1]
        self.assertIn('device_id = ?', sql)
        self.assertIn('device-1', params)

    def test_page_params_clamp(self):
        self.assertEqual(ipam_event_ops.page_params(0, 0), (1, 20))
        self.assertEqual(ipam_event_ops.page_params(-2, 999), (1, 100))


class ViewTests(SimpleTestCase):
    def _connection(self, conn):
        return mock.patch.object(
            ipam_event_views, 'engine_connection',
            return_value=mock.MagicMock(
                __enter__=lambda self: conn, __exit__=lambda *args: False,
            ),
        )

    def test_ingest_view_returns_payload(self):
        conn = _FakeConn(lambda sql, params: _Result(row=_device_row()))
        view = IpamEventIngestView()
        result = {
            'accepted': True, 'debounced': False, 'event_type': 'config_change',
            'event_type_label': '配置变更', 'actions': [],
            'device': {'id': 'device-1', 'hostname': 'sw-demo-1'},
            'reason': '',
        }
        with self._connection(conn), \
                mock.patch.object(IpamEventIngestView, 'netops_user', return_value=USER), \
                mock.patch.object(ipam_event_views, 'mirror_event') as mirror, \
                mock.patch.object(ipam_event_ops, 'ingest', return_value=result):
            response = view.post(_request({'event_type': 'config_change', 'device_id': 'device-1'}))
        self.assertTrue(response.data['accepted'])
        mirror.assert_called_once()

    def test_ingest_view_rejects_invalid_payload(self):
        conn = _FakeConn()
        view = IpamEventIngestView()
        with self._connection(conn), \
                mock.patch.object(IpamEventIngestView, 'netops_user', return_value=USER), \
                mock.patch.object(ipam_event_views, 'mirror_failure'):
            with self.assertRaises(ValidationError):
                view.post(_request({'event_type': 'bad', 'device_id': 'device-1'}))

    def test_list_view_parses_query(self):
        conn = _FakeConn()
        view = IpamEventListView()
        payload = {'items': [], 'total': 0, 'page': 2, 'page_size': 50}
        with self._connection(conn), \
                mock.patch.object(IpamEventListView, 'netops_user', return_value=USER), \
                mock.patch.object(ipam_event_ops, 'list_events', return_value=payload) as loader:
            response = view.get(_request(
                params={'page': '2', 'page_size': '50', 'device_id': 'device-1'},
                method='GET',
            ))
        self.assertEqual(response.data['page'], 2)
        kwargs = loader.call_args.kwargs
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 50)
        self.assertEqual(kwargs['device_id'], 'device-1')

    def test_list_view_tolerates_bad_paging(self):
        conn = _FakeConn()
        view = IpamEventListView()
        with self._connection(conn), \
                mock.patch.object(IpamEventListView, 'netops_user', return_value=USER), \
                mock.patch.object(ipam_event_ops, 'list_events', return_value={}) as loader:
            view.get(_request(params={'page': 'x', 'page_size': 'y'}, method='GET'))
        self.assertEqual(loader.call_args.kwargs['page'], 1)
        self.assertEqual(loader.call_args.kwargs['page_size'], 20)
