"""前缀网络类型批量分类与分类统计适配层、路由与视图的单元测试。

所有引擎函数与数据库连接均为 mock，不访问真实引擎或数据库。
"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import prefix_classification_ops, views as network_views
from netops.network.views import SubnetViewSet

USER = {
    'id': 'sx-tester',
    'username': 'tester',
    'role': 'Operator',
    'role_profile': '',
    'tenant_id': '',
    'scope_type': 'global',
}


class FakeConn:
    """最小连接桩：``FROM prefixes`` 返回预置可见前缀。"""

    def __init__(self, prefix_rows=None):
        self.prefix_rows = prefix_rows if prefix_rows is not None else []
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, tuple(params)))
        return self

    def fetchall(self):
        sql = self.executed[-1][0] if self.executed else ''
        if 'FROM prefixes' in sql:
            return list(self.prefix_rows)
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


class NetworkTypeValidationTests(SimpleTestCase):
    def test_normalize_network_type_accepts_engine_values(self):
        self.assertEqual(prefix_classification_ops.normalize_network_type('WAN'), 'wan')
        for value in prefix_classification_ops.NETWORK_TYPES:
            self.assertEqual(
                prefix_classification_ops.normalize_network_type(value), value,
            )

    def test_normalize_network_type_rejects_unknown(self):
        with self.assertRaisesMessage(ValueError, '不能为空'):
            prefix_classification_ops.normalize_network_type('')
        with self.assertRaisesMessage(ValueError, '不支持'):
            prefix_classification_ops.normalize_network_type('business')

    def test_normalize_ids_dedupes_and_limits(self):
        self.assertEqual(
            prefix_classification_ops.normalize_ids(['p1', 'p2', 'p1']), ['p1', 'p2'],
        )
        with self.assertRaisesMessage(ValueError, '数组'):
            prefix_classification_ops.normalize_ids('p1')
        with self.assertRaisesMessage(ValueError, '不能为空'):
            prefix_classification_ops.normalize_ids([])
        with self.assertRaisesMessage(ValueError, '空值'):
            prefix_classification_ops.normalize_ids(['p1', ' '])
        with self.assertRaisesMessage(ValueError, '最多'):
            prefix_classification_ops.normalize_ids(
                [f'p{i}' for i in range(prefix_classification_ops.MAX_ITEMS + 1)],
            )

    def test_normalize_revisions_requires_exact_match(self):
        self.assertIsNone(prefix_classification_ops.normalize_revisions(None, ['p1']))
        self.assertEqual(
            prefix_classification_ops.normalize_revisions({'p1': '3'}, ['p1']), {'p1': 3},
        )
        with self.assertRaisesMessage(ValueError, '一一对应'):
            prefix_classification_ops.normalize_revisions({'p1': 1}, ['p1', 'p2'])
        with self.assertRaisesMessage(ValueError, '整数'):
            prefix_classification_ops.normalize_revisions({'p1': 'x'}, ['p1'])
        with self.assertRaisesMessage(ValueError, '大于等于 1'):
            prefix_classification_ops.normalize_revisions({'p1': 0}, ['p1'])
        with self.assertRaisesMessage(ValueError, '对象'):
            prefix_classification_ops.normalize_revisions(['p1'], ['p1'])


class VisibilityTests(SimpleTestCase):
    def test_unrestricted_scope_returns_none(self):
        conn = FakeConn()
        with _patch_scope(_scope()):
            self.assertIsNone(
                prefix_classification_ops.resolve_visible_prefix_ids(conn, USER),
            )

    def test_site_scope_returns_visible_ids(self):
        conn = FakeConn(prefix_rows=[{'id': 'p1'}, {'id': 'p2'}, {'id': ''}])
        with _patch_scope(_scope(site_ids=('site-1',))):
            self.assertEqual(
                prefix_classification_ops.resolve_visible_prefix_ids(conn, USER),
                ['p1', 'p2'],
            )
        sql = conn.executed[-1][0]
        self.assertIn("p.site_id", sql)

    def test_device_group_only_scope_fails_closed(self):
        conn = FakeConn()
        with _patch_scope(_scope(device_group_ids=('g1',))):
            self.assertEqual(
                prefix_classification_ops.resolve_visible_prefix_ids(conn, USER), [],
            )
        self.assertEqual(conn.executed, [])


class SummaryTests(SimpleTestCase):
    def test_summary_whitelists_and_marks_scope(self):
        engine_payload = {
            'total': 10, 'auto_count': 4, 'manual_count': 3, 'unclassified_count': 2,
            'mixed_count': 1, 'conflict_count': 0, 'reuse_count': 1,
            'address_space_pending_count': 2, 'pending_duplicate_group_count': 1,
            'pending_duplicate_record_count': 3, 'stale_count': 1,
            'tenant_id': 'tenant-default', 'internal_marker': 'drop-me',
        }
        conn = FakeConn(prefix_rows=[{'id': 'p1'}])
        with _patch_scope(_scope(site_ids=('site-1',))), mock.patch(
            'netops.engine.services.prefix_discovery_service.get_prefix_classification_summary',
            return_value=engine_payload,
        ) as engine_call:
            payload = prefix_classification_ops.classification_summary(conn, USER)
        self.assertEqual(engine_call.call_args.kwargs['allowed_prefix_ids'], ['p1'])
        self.assertTrue(payload['scope_limited'])
        self.assertNotIn('tenant_id', payload)
        self.assertNotIn('internal_marker', payload)
        self.assertEqual(payload['auto_count'], 4)

    def test_summary_unrestricted_passes_none(self):
        conn = FakeConn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.prefix_discovery_service.get_prefix_classification_summary',
            return_value={},
        ) as engine_call:
            payload = prefix_classification_ops.classification_summary(conn, USER)
        self.assertIsNone(engine_call.call_args.kwargs['allowed_prefix_ids'])
        self.assertFalse(payload['scope_limited'])
        self.assertEqual(payload['total'], 0)


class BatchUpdateTests(SimpleTestCase):
    def test_batch_update_normalizes_and_forwards(self):
        conn = FakeConn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.ipam_service.batch_update_subnet_network_type',
            return_value={'ok': True, 'updated': 2, 'ids': ['p1', 'p2'], 'network_type': 'wan'},
        ) as engine_call:
            payload = prefix_classification_ops.batch_set_network_type(
                conn, USER, 'tester', ['p1', 'p2', 'p1'], 'WAN',
                {'p1': 2, 'p2': '3'},
            )
        args, kwargs = engine_call.call_args
        self.assertEqual(args[0], ['p1', 'p2'])
        self.assertEqual(args[1], 'wan')
        self.assertEqual(kwargs['expected_revisions'], {'p1': 2, 'p2': 3})
        self.assertEqual(kwargs['audit_context']['actor_username'], 'tester')
        self.assertEqual(payload['updated'], 2)
        self.assertEqual(payload['network_type'], 'wan')

    def test_batch_update_rejects_unauthorized_prefix(self):
        conn = FakeConn(prefix_rows=[{'id': 'p1'}])
        with _patch_scope(_scope(site_ids=('site-1',))), mock.patch(
            'netops.engine.services.ipam_service.batch_update_subnet_network_type',
        ) as engine_call:
            with self.assertRaises(PermissionError):
                prefix_classification_ops.batch_set_network_type(
                    conn, USER, 'tester', ['p1', 'p2'], 'wan',
                )
        engine_call.assert_not_called()

    def test_batch_update_translates_stale_revision(self):
        conn = FakeConn()
        with _patch_scope(_scope()), mock.patch(
            'netops.engine.services.ipam_service.batch_update_subnet_network_type',
            side_effect=ValueError('Prefix p1 revision is stale; refresh and retry'),
        ):
            with self.assertRaises(ValueError):
                prefix_classification_ops.batch_set_network_type(
                    conn, USER, 'tester', ['p1'], 'wan', {'p1': 1},
                )


class RouteTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(
            reverse('netops-ipam-subnet-classification-summary'),
            '/api/netops/ipam-subnets/classification-summary/',
        )
        self.assertEqual(
            reverse('netops-ipam-subnet-batch-network-type'),
            '/api/netops/ipam-subnets/batch-network-type/',
        )

    def test_permissions_registered(self):
        self.assertEqual(
            SubnetViewSet.rbac_permissions['classification_summary'], 'netops.ipam.view',
        )
        self.assertEqual(
            SubnetViewSet.rbac_permissions['batch_network_type'], 'netops.ipam.manage',
        )


class ViewTests(SimpleTestCase):
    def _request(self, data=None, params=None):
        request = SimpleNamespace(
            data=data or {},
            query_params=params or {},
            user=SimpleNamespace(get_username=lambda: 'tester'),
        )
        return request

    def test_summary_view_forwards_filters(self):
        conn = FakeConn()
        view = SubnetViewSet()
        view.request = self._request(params={'q': 'core', 'site': 'site-1'})
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            prefix_classification_ops, 'classification_summary',
            return_value={'total': 1},
        ) as summary:
            response = view.classification_summary(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(summary.call_args.kwargs['q'], 'core')
        self.assertEqual(summary.call_args.kwargs['site'], 'site-1')

    def test_batch_view_forwards_payload_and_mirrors(self):
        conn = FakeConn()
        view = SubnetViewSet()
        view.request = self._request(
            data={'ids': ['p1'], 'network_type': 'wan', 'expected_revisions': {'p1': 2}},
        )
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            network_views, 'mirror_event',
        ) as mirror, mock.patch.object(
            prefix_classification_ops, 'batch_set_network_type',
            return_value={'updated': 1, 'network_type': 'wan', 'ids': ['p1']},
        ) as batch:
            response = view.batch_network_type(view.request)
        self.assertEqual(response.status_code, 200)
        args = batch.call_args.args
        self.assertEqual(args[3], ['p1'])
        self.assertEqual(args[4], 'wan')
        self.assertEqual(args[5], {'p1': 2})
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.prefix.batch_network_type')

    def test_batch_view_translates_permission_error(self):
        conn = FakeConn()
        view = SubnetViewSet()
        view.request = self._request(data={'ids': ['p1'], 'network_type': 'wan'})
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ), mock.patch.object(
            prefix_classification_ops, 'batch_set_network_type',
            side_effect=PermissionError('当前账号没有部分所选前缀的分类权限。'),
        ):
            with self.assertRaises(Exception) as ctx:
                view.batch_network_type(view.request)
        self.assertEqual(getattr(ctx.exception, 'status_code', None), 403)

    def test_batch_view_translates_validation_error(self):
        conn = FakeConn()
        view = SubnetViewSet()
        view.request = self._request(data={'ids': ['p1'], 'network_type': 'business'})
        with mock.patch.object(
            network_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=lambda s: conn, __exit__=lambda *a: False),
        ), mock.patch(
            'netops.core.views.netops_user_dict', return_value=USER,
        ):
            with self.assertRaises(ValidationError):
                view.batch_network_type(view.request)
