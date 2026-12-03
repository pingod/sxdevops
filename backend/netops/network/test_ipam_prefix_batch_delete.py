"""IPAM 前缀批量删除接口的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import ipam_prefix_ops
from netops.network import views as network_views
from netops.network.views import SubnetViewSet

OPS = 'netops.network.ipam_prefix_ops'
URL = '/api/netops/ipam-subnets/batch-delete/'


@contextmanager
def _connection(conn):
    yield conn


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        data=data or {},
        query_params={},
        headers={},
        user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
    )


def _service(result=None):
    return SimpleNamespace(
        delete_subnets=mock.Mock(
            return_value=result if result is not None else {'deleted': 2, 'failed': 0},
        ),
    )


class RouteTests(SimpleTestCase):
    def test_batch_delete_route_reverses(self):
        self.assertEqual(reverse('netops-ipam-subnet-batch-delete'), URL)

    def test_batch_delete_requires_manage_permission(self):
        self.assertEqual(
            SubnetViewSet.rbac_permissions['batch_delete'], 'netops.ipam.manage',
        )


class NormalizeTests(SimpleTestCase):
    def test_ids_must_be_list(self):
        for value in (None, 'prefix-1', {'id': 'prefix-1'}, 3):
            with self.assertRaisesMessage(ValueError, 'ids 必须是非空数组。'):
                ipam_prefix_ops.normalize_batch_ids(value)

    def test_ids_must_not_be_empty(self):
        for value in ([], ['']):
            with self.assertRaisesMessage(ValueError, 'ids 不能为空。'):
                ipam_prefix_ops.normalize_batch_ids(value)

    def test_ids_must_not_exceed_batch_limit(self):
        ids = [f'prefix-{index}' for index in range(ipam_prefix_ops.MAX_BATCH_DELETE + 1)]
        with self.assertRaisesMessage(ValueError, '单次最多删除 200 个前缀。'):
            ipam_prefix_ops.normalize_batch_ids(ids)

    def test_ids_must_be_unique(self):
        with self.assertRaisesMessage(ValueError, 'ids 不能重复。'):
            ipam_prefix_ops.normalize_batch_ids(['prefix-1', 'prefix-1'])

    def test_ids_are_trimmed(self):
        self.assertEqual(
            ipam_prefix_ops.normalize_batch_ids([' prefix-1 ', 'prefix-2']),
            ['prefix-1', 'prefix-2'],
        )

    def test_revisions_must_cover_every_id(self):
        with self.assertRaisesMessage(
            ValueError, 'expected_revisions 必须覆盖全部所选前缀。',
        ):
            ipam_prefix_ops.normalize_expected_revisions({'prefix-1': 1}, ['prefix-1', 'prefix-2'])

    def test_revisions_must_be_mapping(self):
        with self.assertRaisesMessage(
            ValueError, 'expected_revisions 必须覆盖全部所选前缀。',
        ):
            ipam_prefix_ops.normalize_expected_revisions(None, ['prefix-1'])

    def test_revisions_must_be_positive_integers(self):
        with self.assertRaisesMessage(ValueError, 'expected_revision 必须是整数。'):
            ipam_prefix_ops.normalize_expected_revisions({'prefix-1': 'abc'}, ['prefix-1'])
        with self.assertRaisesMessage(ValueError, 'expected_revision 必须是正整数。'):
            ipam_prefix_ops.normalize_expected_revisions({'prefix-1': 0}, ['prefix-1'])

    def test_revisions_are_normalized(self):
        self.assertEqual(
            ipam_prefix_ops.normalize_expected_revisions(
                {'prefix-1': '2', 'prefix-2': 4}, ['prefix-1', 'prefix-2'],
            ),
            {'prefix-1': 2, 'prefix-2': 4},
        )


class DeleteBatchTests(SimpleTestCase):
    def _run(self, service=None, visible=None, ids=None, revisions=None):
        conn = object()
        service = service or _service()
        with mock.patch.object(ipam_prefix_ops, '_service', return_value=service):
            with mock.patch.object(ipam_prefix_ops, 'resource_scope', return_value=visible):
                payload = ipam_prefix_ops.delete_batch(
                    conn, SimpleNamespace(), ids or ['prefix-1', 'prefix-2'],
                    revisions or {'prefix-1': 1, 'prefix-2': 3},
                    audit_context={'actor_id': 'tester'},
                )
        return payload, service

    def test_deletes_visible_prefixes_with_revisions(self):
        payload, service = self._run()
        service.delete_subnets.assert_called_once_with(
            ['prefix-1', 'prefix-2'],
            expected_revisions={'prefix-1': 1, 'prefix-2': 3},
            audit_context={'actor_id': 'tester'},
        )
        self.assertEqual(payload, {
            'ok': True, 'deleted': 2, 'failed': 0,
            'ids': ['prefix-1', 'prefix-2'],
        })

    def test_unrestricted_scope_skips_visibility_filter(self):
        payload, service = self._run(visible=None)
        self.assertTrue(payload['ok'])
        service.delete_subnets.assert_called_once()

    def test_visible_prefixes_pass(self):
        payload, _service_obj = self._run(visible=['prefix-1', 'prefix-2', 'prefix-3'])
        self.assertEqual(payload['deleted'], 2)

    def test_out_of_scope_prefix_is_rejected(self):
        with mock.patch.object(ipam_prefix_ops, '_service') as service:
            with mock.patch.object(ipam_prefix_ops, 'resource_scope', return_value=['prefix-1']):
                with self.assertRaisesMessage(
                    PermissionError, '当前账号没有部分所选前缀的删除权限。',
                ):
                    ipam_prefix_ops.delete_batch(
                        object(), SimpleNamespace(), ['prefix-1', 'prefix-2'],
                        {'prefix-1': 1, 'prefix-2': 1},
                    )
        service.assert_not_called()

    def test_missing_prefix_maps_to_lookup_error(self):
        service = _service()
        service.delete_subnets.side_effect = LookupError('One or more Prefixes were not found')
        with self.assertRaisesMessage(LookupError, '部分前缀不存在或不可见。'):
            self._run(service=service)

    def test_stale_revision_message_is_translated(self):
        service = _service()
        service.delete_subnets.side_effect = ValueError(
            'Prefix prefix-1 revision is stale; refresh and retry',
        )
        with self.assertRaisesMessage(ValueError, '前缀版本已过期，请刷新后重试。'):
            self._run(service=service)

    def test_dependency_messages_are_translated(self):
        cases = (
            ('active formal IP addresses exist', '所选前缀下仍有在用正式地址，请先释放、迁移或删除地址。'),
            ('IP pools exist', '所选前缀下仍有地址池，请先删除地址池。'),
            ('assigned VIP records exist', '所选前缀仍关联 VIP，请先迁移或删除 VIP。'),
        )
        for engine_message, chinese in cases:
            service = _service()
            service.delete_subnets.side_effect = ValueError(engine_message)
            with self.assertRaisesMessage(ValueError, chinese):
                self._run(service=service)

    def test_unknown_engine_error_uses_chinese_fallback(self):
        service = _service()
        service.delete_subnets.side_effect = ValueError('unexpected engine failure')
        with self.assertRaisesMessage(
            ValueError, '批量删除前缀失败，请检查前缀状态与依赖后重试。',
        ):
            self._run(service=service)

    def test_null_engine_result_is_projected(self):
        payload, _service_obj = self._run(service=_service(result={}))
        self.assertEqual(payload['deleted'], 0)
        self.assertEqual(payload['failed'], 0)


class ViewTests(SimpleTestCase):
    def _call(self, data):
        view = SubnetViewSet()
        with mock.patch.object(SubnetViewSet, 'netops_user', return_value={}):
            with mock.patch.object(network_views, 'engine_connection', lambda: _connection(object())):
                with mock.patch.object(network_views, 'mirror_event') as mirror:
                    response = view.batch_delete(_request(data))
        return response, mirror

    def _patched(self, **kwargs):
        return mock.patch.object(ipam_prefix_ops, 'delete_batch', **kwargs)

    def test_view_deletes_and_writes_event(self):
        payload = {'ok': True, 'deleted': 2, 'failed': 0, 'ids': ['prefix-1', 'prefix-2']}
        with self._patched(return_value=payload) as delete:
            response, mirror = self._call({
                'ids': ['prefix-1', 'prefix-2'],
                'expected_revisions': {'prefix-1': 1, 'prefix-2': 2},
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        delete.assert_called_once()
        args = delete.call_args.args
        self.assertEqual(args[2], ['prefix-1', 'prefix-2'])
        self.assertEqual(args[3], {'prefix-1': 1, 'prefix-2': 2})
        self.assertEqual(delete.call_args.kwargs['audit_context']['actor_id'], 'tester')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.ipam.prefix.batch_delete')

    def test_view_maps_value_error_to_400(self):
        with self._patched(side_effect=ValueError('ids 不能重复。')):
            with self.assertRaisesMessage(ValidationError, 'ids 不能重复。'):
                self._call({'ids': ['prefix-1', 'prefix-1']})

    def test_view_maps_permission_error_to_403(self):
        with self._patched(side_effect=PermissionError('当前账号没有部分所选前缀的删除权限。')):
            with self.assertRaisesMessage(
                PermissionDenied, '当前账号没有部分所选前缀的删除权限。',
            ):
                self._call({'ids': ['prefix-1'], 'expected_revisions': {'prefix-1': 1}})

    def test_view_maps_lookup_error_to_404(self):
        with self._patched(side_effect=LookupError('部分前缀不存在或不可见。')):
            with self.assertRaisesMessage(NotFound, '部分前缀不存在或不可见。'):
                self._call({'ids': ['prefix-1'], 'expected_revisions': {'prefix-1': 1}})

    def test_view_accepts_empty_data(self):
        with self._patched(side_effect=ValueError('ids 必须是非空数组。')) as delete:
            with self.assertRaisesMessage(ValidationError, 'ids 必须是非空数组。'):
                self._call({})
        self.assertIsNone(delete.call_args.args[2])
