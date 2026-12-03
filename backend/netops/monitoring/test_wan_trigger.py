"""WAN 链路手动触发全局采集接口的单元测试（不访问 nexora 数据库）。"""
import os
import time
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import views as monitoring_views
from netops.monitoring import wan_collection_ops
from netops.monitoring.views import WanCollectionThrottled, WanLinkViewSet
from netops.core.views import NetopsConflict

OPS = 'netops.monitoring.wan_collection_ops'
SERVICE = 'netops.engine.services.wan_link_service.run_wan_collection_once'
URL = '/api/netops/wan-links/trigger/'


@contextmanager
def _connection(conn):
    yield conn


def _request():
    return SimpleNamespace(
        method='POST',
        data={},
        query_params={},
        headers={},
        user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
    )


def _user(username='tester'):
    return {'username': username, 'id': username, 'role': 'Administrator'}


def _scope(site_ids=None, device_group_ids=None):
    return SimpleNamespace(site_ids=site_ids, device_group_ids=device_group_ids)


def _result():
    return {
        'success': True,
        'total': 2,
        'results': [
            {'link_id': 'link-1', 'collection_status': 'success', 'health_status': 'healthy'},
            {
                'link_id': 'link-2', 'collection_status': 'failed',
                'error_code': 'collection_failed',
                'error_message': 'WAN collection failed',
            },
        ],
    }


class RouteTests(SimpleTestCase):
    def test_trigger_route_reverses(self):
        self.assertEqual(reverse('netops-wan-link-trigger'), URL)

    def test_trigger_requires_wan_manage(self):
        self.assertEqual(
            WanLinkViewSet.rbac_permissions['trigger'], 'netops.wan.view',
        )


class TriggerOpsTests(SimpleTestCase):
    def setUp(self):
        wan_collection_ops.reset_for_tests()
        self.addCleanup(wan_collection_ops.reset_for_tests)

    def _trigger(self, scope=None, service=None):
        service = service or mock.Mock(return_value=_result())
        with mock.patch.object(
            wan_collection_ops, 'allowed_resource_scope',
            return_value=scope if scope is not None else _scope(),
        ):
            with mock.patch(SERVICE, service):
                payload = wan_collection_ops.trigger(object(), _user())
        return payload, service

    def test_projects_collection_results(self):
        payload, service = self._trigger()
        service.assert_called_once_with()
        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['counts'], {'success': 1, 'failed': 1})
        self.assertEqual(payload['results'][0], {
            'link_id': 'link-1',
            'collection_status': 'success',
            'health_status': 'healthy',
        })
        self.assertEqual(payload['results'][1]['error_code'], 'collection_failed')
        self.assertEqual(payload['results'][1]['error_message'], 'WAN collection failed')

    def test_missing_actor_is_rejected(self):
        with self.assertRaisesMessage(PermissionError, '无法识别当前操作人'):
            wan_collection_ops.trigger(object(), {})

    def test_site_restricted_scope_is_rejected(self):
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope(site_ids=('site-1',))):
            with self.assertRaisesMessage(PermissionError, '无法触发全局 WAN 采集'):
                wan_collection_ops.trigger(object(), _user())

    def test_device_group_restricted_scope_is_rejected(self):
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope(device_group_ids=('group-1',))):
            with self.assertRaisesMessage(PermissionError, '无法触发全局 WAN 采集'):
                wan_collection_ops.trigger(object(), _user())

    def test_second_trigger_within_cooldown_is_throttled(self):
        service = mock.Mock(return_value=_result())
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope()):
            with mock.patch(SERVICE, service):
                wan_collection_ops.trigger(object(), _user())
                with self.assertRaises(wan_collection_ops.WanCollectionThrottled) as ctx:
                    wan_collection_ops.trigger(object(), _user())
        self.assertGreaterEqual(ctx.exception.retry_after, 1)
        self.assertEqual(service.call_count, 1)

    def test_trigger_after_cooldown_is_allowed(self):
        service = mock.Mock(return_value=_result())
        wan_collection_ops._GATE._last_trigger['tester'] = time.monotonic() - 31
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope()):
            with mock.patch(SERVICE, service):
                wan_collection_ops.trigger(object(), _user())
        service.assert_called_once()

    def test_concurrent_run_is_busy(self):
        wan_collection_ops._GATE._active = 1
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope()):
            with self.assertRaisesMessage(
                wan_collection_ops.WanCollectionBusy, '已有 WAN 采集正在运行',
            ):
                wan_collection_ops.trigger(object(), _user())

    def test_gate_is_released_after_engine_failure(self):
        service = mock.Mock(side_effect=RuntimeError('boom'))
        with mock.patch.object(wan_collection_ops, 'allowed_resource_scope', return_value=_scope()):
            with mock.patch(SERVICE, service):
                with self.assertRaises(RuntimeError):
                    wan_collection_ops.trigger(object(), _user())
        self.assertEqual(wan_collection_ops._GATE._active, 0)

    def test_empty_result_is_projected(self):
        payload, _service = self._trigger(service=mock.Mock(return_value={'success': True, 'total': 0, 'results': []}))
        self.assertEqual(payload, {'ok': True, 'total': 0, 'counts': {}, 'results': []})


class ViewTests(SimpleTestCase):
    def setUp(self):
        wan_collection_ops.reset_for_tests()
        self.addCleanup(wan_collection_ops.reset_for_tests)

    def _call(self):
        view = WanLinkViewSet()
        with mock.patch.object(WanLinkViewSet, 'netops_user', return_value=_user()):
            with mock.patch.object(monitoring_views, '_require_permission'):
                with mock.patch.object(monitoring_views, 'engine_connection', lambda: _connection(object())):
                    with mock.patch.object(monitoring_views, 'mirror_event') as mirror:
                        response = view.trigger(_request())
        return response, mirror

    def test_view_triggers_and_writes_event(self):
        payload = {'ok': True, 'total': 1, 'counts': {'success': 1}, 'results': []}
        with mock.patch.object(wan_collection_ops, 'trigger', return_value=payload):
            response, mirror = self._call()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.wan.collection.trigger',
        )

    def test_view_maps_throttle_to_429(self):
        error = wan_collection_ops.WanCollectionThrottled('WAN 采集触发过于频繁，请 20 秒后再试。', 20)
        with mock.patch.object(wan_collection_ops, 'trigger', side_effect=error):
            with self.assertRaises(WanCollectionThrottled) as ctx:
                self._call()
        self.assertEqual(ctx.exception.status_code, 429)

    def test_view_maps_busy_to_409(self):
        with mock.patch.object(
            wan_collection_ops, 'trigger',
            side_effect=wan_collection_ops.WanCollectionBusy('已有 WAN 采集正在运行，请稍后重试。'),
        ):
            with self.assertRaisesMessage(NetopsConflict, '已有 WAN 采集正在运行'):
                self._call()

    def test_view_maps_scope_denial_to_403(self):
        with mock.patch.object(
            wan_collection_ops, 'trigger',
            side_effect=PermissionError('当前账号只被授予部分站点或设备组的 WAN 范围，无法触发全局 WAN 采集。'),
        ):
            with self.assertRaisesMessage(PermissionDenied, '无法触发全局 WAN 采集'):
                self._call()

    def test_view_maps_lookup_error_to_404(self):
        with mock.patch.object(
            wan_collection_ops, 'trigger', side_effect=LookupError('目标不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '目标不存在。'):
                self._call()
