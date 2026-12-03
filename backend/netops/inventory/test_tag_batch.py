"""设备标签批量绑定的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.inventory import tag_ops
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
    def __init__(self, tags=None, devices=None, conflicts=None):
        self.tags = tags if tags is not None else [
            {'id': 'tag-1', 'exclusive_group': ''},
            {'id': 'tag-2', 'exclusive_group': 'env'},
        ]
        self.devices = devices if devices is not None else [
            {'id': 'device-1'}, {'id': 'device-2'},
        ]
        self.conflicts = conflicts or []
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID, EXCLUSIVE_GROUP FROM TAG_DEFINITIONS'):
            wanted = set(params)
            return _Result([row for row in self.tags if row['id'] in wanted])
        if text.startswith('SELECT ID FROM DEVICES'):
            wanted = set(params)
            return _Result([row for row in self.devices if row['id'] in wanted])
        if text.startswith('SELECT TA.RESOURCE_ID'):
            return _Result(self.conflicts)
        return _Result()


class _Service:
    def __init__(self, assigned=3):
        self.assigned = assigned
        self.calls = []

    def batch_set_device_tags(self, conn, device_ids, tag_ids, created_by=''):
        self.calls.append((list(device_ids), list(tag_ids), created_by))
        return self.assigned


class NormalizeTests(SimpleTestCase):
    def test_requires_lists_and_non_empty(self):
        with self.assertRaisesMessage(ValueError, '设备 ID 必须是数组'):
            tag_ops.normalize_batch_devices({'tag_ids': ['tag-1']})
        with self.assertRaisesMessage(ValueError, '标签 ID 不能为空'):
            tag_ops.normalize_batch_devices(
                {'device_ids': ['device-1'], 'tag_ids': []},
            )
        with self.assertRaisesMessage(ValueError, '不能包含空值'):
            tag_ops.normalize_batch_devices(
                {'device_ids': ['device-1', ' '], 'tag_ids': ['tag-1']},
            )

    def test_limits_and_length(self):
        with self.assertRaisesMessage(
            ValueError, f'一次最多 {tag_ops.MAX_BATCH_DEVICES} 个',
        ):
            tag_ops.normalize_batch_devices({
                'device_ids': [f'device-{index}' for index in range(201)],
                'tag_ids': ['tag-1'],
            })
        with self.assertRaisesMessage(ValueError, '不能超过 128 字符'):
            tag_ops.normalize_batch_devices({
                'device_ids': ['x' * 129], 'tag_ids': ['tag-1'],
            })

    def test_deduplicates_ids(self):
        device_ids, tag_ids = tag_ops.normalize_batch_devices({
            'device_ids': ['device-1', 'device-1', 'device-2'],
            'tag_ids': ['tag-1', 'tag-1'],
        })
        self.assertEqual(device_ids, ['device-1', 'device-2'])
        self.assertEqual(tag_ids, ['tag-1'])


class BatchTagTests(SimpleTestCase):
    def test_unknown_tag_raises(self):
        service = _Service()
        conn = _Conn(tags=[{'id': 'tag-1', 'exclusive_group': ''}])
        with mock.patch.object(tag_ops, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '1 个标签不存在或已停用'):
                tag_ops.batch_tag_devices(conn, {
                    'device_ids': ['device-1'], 'tag_ids': ['tag-1', 'tag-x'],
                })
        self.assertEqual(service.calls, [])

    def test_missing_device_raises(self):
        service = _Service()
        conn = _Conn(devices=[{'id': 'device-1'}])
        with mock.patch.object(tag_ops, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '1 台设备不存在'):
                tag_ops.batch_tag_devices(conn, {
                    'device_ids': ['device-1', 'device-x'],
                    'tag_ids': ['tag-1'],
                })
        self.assertEqual(service.calls, [])

    def test_exclusive_conflict_aborts_before_write(self):
        service = _Service()
        conn = _Conn(conflicts=[{'device_id': 'device-1', 'tag_code': 'prod'}])
        with mock.patch.object(tag_ops, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '互斥标签冲突'):
                tag_ops.batch_tag_devices(conn, {
                    'device_ids': ['device-1'], 'tag_ids': ['tag-2'],
                })
        self.assertEqual(service.calls, [])

    def test_success_calls_engine_and_returns_counts(self):
        service = _Service(assigned=4)
        conn = _Conn()
        with mock.patch.object(tag_ops, '_service', return_value=service):
            result = tag_ops.batch_tag_devices(conn, {
                'device_ids': ['device-1', 'device-2', 'device-1'],
                'tag_ids': ['tag-1', 'tag-2'],
            }, actor='tester')
        self.assertEqual(result, {
            'assigned': 4, 'device_count': 2, 'tag_count': 2,
        })
        self.assertEqual(
            service.calls, [(['device-1', 'device-2'], ['tag-1', 'tag-2'], 'tester')],
        )


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-tag-batch-devices'),
            '/api/netops/tags/devices/batch/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            TagViewSet.rbac_permissions['batch_devices'],
            'netops.tag.manage',
        )


class ViewTests(SimpleTestCase):
    def test_success_mirrors_event(self):
        request = _request({
            'device_ids': ['device-1'], 'tag_ids': ['tag-1'],
        })
        view = TagViewSet()
        view.request = request
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            inventory_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            tag_ops, 'batch_tag_devices',
            return_value={'assigned': 1, 'device_count': 1, 'tag_count': 1},
        ), mock.patch.object(inventory_views, 'mirror_event') as event:
            response = view.batch_devices(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['assigned'], 1)
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.tag.batch_assign',
        )

    def test_failure_mirrors_and_translates(self):
        request = _request({'device_ids': [], 'tag_ids': []})
        view = TagViewSet()
        view.request = request
        with mock.patch(
            'netops.core.views.netops_user_dict',
            return_value={'username': 'tester'},
        ), mock.patch.object(
            inventory_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            tag_ops, 'batch_tag_devices',
            side_effect=ValueError('设备 ID 不能为空。'),
        ), mock.patch.object(inventory_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '设备 ID 不能为空'):
                view.batch_devices(request)
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.tag.batch_assign',
        )
