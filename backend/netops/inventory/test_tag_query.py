"""按标签查找设备的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import tag_query_ops
from netops.inventory import views as inventory_views
from netops.inventory.views import TagViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, devices=None):
        self.devices = list(devices or [])
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, tuple(params)))
        text = ' '.join(sql.split()).upper()
        if text.startswith('SELECT ID, HOSTNAME, IP_ADDRESS, PLATFORM, STATUS FROM DEVICES'):
            wanted = set(params)
            return _Result([
                item for item in self.devices if item['id'] in wanted
            ])
        raise AssertionError(f'unexpected SQL: {text}')


def _service():
    service = SimpleNamespace(
        resolve_device_ids_by_filter=mock.Mock(return_value=['device-1', 'device-2']),
        resolve_device_ids_by_expression=mock.Mock(return_value=['device-2']),
    )
    return service


def _devices():
    return [
        {'id': 'device-1', 'hostname': 'demo-switch', 'ip_address': '192.0.2.10',
         'platform': 'ios', 'status': 'online'},
        {'id': 'device-2', 'hostname': 'demo-router', 'ip_address': '192.0.2.11',
         'platform': 'ios-xe', 'status': 'offline'},
    ]


@contextmanager
def _connection(conn):
    yield conn


def _request(data=None, params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=params or {},
        user=SimpleNamespace(username='tester'),
    )


class TagQueryRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(reverse('netops-tag-query'), '/api/netops/tags/query/')
        self.assertEqual(
            reverse('netops-tag-resolve-devices'),
            '/api/netops/tags/resolve-devices/',
        )

    def test_permissions_are_read_only(self):
        self.assertEqual(TagViewSet.rbac_permissions['query'], 'netops.tag.view')
        self.assertEqual(
            TagViewSet.rbac_permissions['resolve_devices'], 'netops.tag.view',
        )


class TagQueryValidationTests(SimpleTestCase):
    def test_tag_ids_require_values(self):
        with self.assertRaisesMessage(ValueError, 'tag_ids 不能为空'):
            tag_query_ops.query_devices(_Conn(), {})

    def test_tag_ids_limit(self):
        with self.assertRaisesMessage(ValueError, '最多 100 个标签'):
            tag_query_ops.query_devices(
                _Conn(), {'tag_ids': ','.join(f't{index}' for index in range(101))},
            )

    def test_tag_id_length(self):
        with self.assertRaisesMessage(ValueError, '标签 ID 过长'):
            tag_query_ops.query_devices(_Conn(), {'tag_ids': 'x' * 129})

    def test_resolve_requires_expression_or_groups(self):
        with self.assertRaisesMessage(ValueError, 'expression 或 include_groups'):
            tag_query_ops.resolve_devices(_Conn(), {})

    def test_resolve_rejects_bad_expression(self):
        with self.assertRaisesMessage(ValueError, 'expression 必须是对象或数组'):
            tag_query_ops.resolve_devices(_Conn(), {'expression': 'tag-1'})


class TagQueryTests(SimpleTestCase):
    def test_match_all_builds_single_tag_groups(self):
        service = _service()
        conn = _Conn(_devices())
        with mock.patch.object(tag_query_ops, '_service', return_value=service):
            payload = tag_query_ops.query_devices(
                conn, {'tag_ids': 't1,t2', 'exclude_tag_ids': 't9'},
            )
        service.resolve_device_ids_by_filter.assert_called_once_with(
            conn, [['t1'], ['t2']], ['t9'],
        )
        self.assertEqual(payload['device_ids'], ['device-1', 'device-2'])
        self.assertEqual(payload['total'], 2)
        self.assertEqual(
            [item['hostname'] for item in payload['devices']],
            ['demo-switch', 'demo-router'],
        )

    def test_match_any_uses_single_group(self):
        service = _service()
        conn = _Conn(_devices())
        with mock.patch.object(tag_query_ops, '_service', return_value=service):
            tag_query_ops.query_devices(
                conn, {'tag_ids': ['t1', 't2'], 'match_all': 'false'},
            )
        service.resolve_device_ids_by_filter.assert_called_once_with(
            conn, [['t1', 't2']], [],
        )

    def test_devices_keep_resolution_order(self):
        service = _service()
        conn = _Conn(list(reversed(_devices())))
        with mock.patch.object(tag_query_ops, '_service', return_value=service):
            payload = tag_query_ops.query_devices(conn, {'tag_ids': 't1'})
        self.assertEqual(
            [item['id'] for item in payload['devices']],
            ['device-1', 'device-2'],
        )

    def test_expression_path(self):
        service = _service()
        expression = {'op': 'or', 'groups': [['t1'], ['t2']]}
        with mock.patch.object(tag_query_ops, '_service', return_value=service):
            payload = tag_query_ops.resolve_devices(
                _Conn(_devices()), {'expression': expression},
            )
        service.resolve_device_ids_by_expression.assert_called_once_with(
            mock.ANY, expression,
        )
        self.assertEqual(payload['device_ids'], ['device-2'])
        self.assertEqual(payload['total'], 1)

    def test_include_groups_path(self):
        service = _service()
        with mock.patch.object(tag_query_ops, '_service', return_value=service):
            tag_query_ops.resolve_devices(
                _Conn(_devices()),
                {
                    'include_groups': [['t1'], ['t2', 't3']],
                    'exclude_tag_ids': ['t9'],
                },
            )
        service.resolve_device_ids_by_filter.assert_called_once_with(
            mock.ANY, [['t1'], ['t2', 't3']], ['t9'],
        )


class TagQueryViewTests(SimpleTestCase):
    def test_query_returns_payload(self):
        payload = {'device_ids': ['device-1'], 'devices': _devices()[:1], 'total': 1}
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            tag_query_ops, 'query_devices', return_value=payload,
        ) as query:
            response = TagViewSet().query(_request(params={'tag_ids': 't1'}))
        self.assertEqual(response.data, payload)
        query.assert_called_once()

    def test_query_translates_errors(self):
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            tag_query_ops, 'query_devices', side_effect=ValueError('tag_ids 不能为空'),
        ):
            with self.assertRaises(ValidationError):
                TagViewSet().query(_request())

    def test_resolve_returns_payload(self):
        payload = {'device_ids': [], 'devices': [], 'total': 0}
        with mock.patch.object(
            inventory_views, 'engine_connection',
            return_value=_connection(_Conn()),
        ), mock.patch.object(
            tag_query_ops, 'resolve_devices', return_value=payload,
        ) as resolve:
            response = TagViewSet().resolve_devices(
                _request(data={'include_groups': [['t1']]}, method='POST'),
            )
        self.assertEqual(response.data, payload)
        resolve.assert_called_once()
