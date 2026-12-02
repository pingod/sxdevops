"""采集分配浏览与设备分配预览单元测试（不连接真实数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import assignment_ops
from netops.monitoring.collection_plan_views import CollectionPlanViewSet

ASSIGNMENT_ROW = {
    'id': 'assignment-1',
    'asset_id': 'device-1',
    'collector_id': 'collector-1',
    'module_variant_id': 'variant-1',
    'interval_seconds': 300,
    'scrape_timeout_seconds': 20,
    'enabled': 1,
    'source_type': 'PLAN',
    'source_plan_id': 'plan-1',
    'last_compiled_at': '2026-12-02T00:00:00+00:00',
    'last_config_version': 7,
    'updated_at': '2026-12-02T00:00:00+00:00',
    'hostname': 'edge-1',
    'ip_address': '192.0.2.10',
    'collector_name': '本地采集器',
    'variant_key': 'if_mib',
    'module_key': 'interfaces',
    'credential_id': 'cred-should-not-leak',
    'auth_alias': 'auth_shouldnotleak',
    'assignment_hash': 'hash-should-not-leak',
    'tenant_id': 'tenant-secret',
}

DEVICE_ROW = {
    'id': 'device-1',
    'hostname': 'edge-1',
    'ip_address': '192.0.2.10',
    'platform': 'ios',
    'role': 'switch',
    'site': 'site-1',
    'site_id': 'site-1',
}

COLLECTOR_ROW = {'id': 'collector-1'}


class _FakeConn:
    def __init__(self, rows=None, fetched=None):
        self.calls = []
        self.rows = list(rows or [])
        self.fetched = list(fetched or [])
        self.rolled_back = 0

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.fetched.pop(0) if self.fetched else None

    def commit(self):
        pass

    def rollback(self):
        self.rolled_back += 1


@contextmanager
def _fake_connection(conn):
    yield conn


def _scope(site_ids=None, device_group_ids=None, tenant_id=None):
    return SimpleNamespace(
        tenant_id=tenant_id,
        site_ids=site_ids,
        device_group_ids=device_group_ids,
    )


class AssignmentRouteTests(SimpleTestCase):
    base = '/api/netops/collection-plans/'

    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-collection-plan-assignments'),
            self.base + 'assignments/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-device-assignments',
                kwargs={'device_id': 'device-1'},
            ),
            self.base + 'device-plans/device-1/assignments/',
        )
        self.assertEqual(
            reverse(
                'netops-collection-plan-preview-assignments',
                kwargs={'device_id': 'device-1'},
            ),
            self.base + 'device-plans/device-1/preview-assignments/',
        )

    def test_new_actions_are_read_only_and_require_view_permission(self):
        for name in (
            'assignments', 'device_assignments', 'preview_assignments',
        ):
            method = getattr(CollectionPlanViewSet, name)
            self.assertIn(
                CollectionPlanViewSet.rbac_permissions[name],
                ('netops.monitoring.view',),
            )
            detail = method.kwargs.get('detail')
            self.assertFalse(detail)
        self.assertEqual(
            CollectionPlanViewSet.rbac_permissions['preview_assignments'],
            'netops.monitoring.view',
        )


class RecordProjectionTests(SimpleTestCase):
    def test_record_whitelists_fields(self):
        record = assignment_ops._record(ASSIGNMENT_ROW)
        self.assertEqual(record['asset_id'], 'device-1')
        self.assertEqual(record['module_key'], 'interfaces')
        self.assertEqual(record['variant_key'], 'if_mib')
        self.assertTrue(record['enabled'])
        for leaked in ('credential_id', 'auth_alias', 'assignment_hash', 'tenant_id'):
            self.assertNotIn(leaked, record)

    def test_summary_groups_by_collector(self):
        first = assignment_ops._record(ASSIGNMENT_ROW)
        second = dict(first, id='assignment-2', enabled=False)
        summary = assignment_ops.summarize([first, second])
        self.assertEqual(summary['total'], 2)
        self.assertEqual(summary['enabled'], 1)
        self.assertEqual(summary['disabled'], 1)
        self.assertEqual(summary['device_count'], 1)
        self.assertEqual(summary['collector_count'], 1)
        self.assertEqual(summary['by_collector'][0]['collector_id'], 'collector-1')
        self.assertEqual(summary['by_collector'][0]['total'], 2)


class EnabledParamTests(SimpleTestCase):
    def test_blank_means_no_filter(self):
        self.assertIsNone(assignment_ops._enabled_param({}))
        self.assertIsNone(assignment_ops._enabled_param({'enabled': ''}))

    def test_accepts_boolean_words(self):
        self.assertTrue(assignment_ops._enabled_param({'enabled': 'true'}))
        self.assertFalse(assignment_ops._enabled_param({'enabled': '0'}))

    def test_rejects_other_values(self):
        with self.assertRaisesMessage(ValueError, 'enabled 仅支持'):
            assignment_ops._enabled_param({'enabled': 'maybe'})


class ListAssignmentsTests(SimpleTestCase):
    def _run(self, params=None, rows=None, scope=None):
        conn = _FakeConn(rows=rows if rows is not None else [ASSIGNMENT_ROW])
        with mock.patch.object(
            assignment_ops, '_scope', return_value=scope or _scope(),
        ):
            return assignment_ops.list_assignments(
                conn, {'user_id': 'u-1'}, params or {},
            )

    def test_payload_shape_and_scope_limited(self):
        payload = self._run(scope=_scope(site_ids=('site-1',)))
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page'], 1)
        self.assertTrue(payload['scope_limited'])
        self.assertEqual(payload['items'][0]['asset_id'], 'device-1')
        self.assertEqual(payload['collectors'][0]['id'], 'collector-1')
        self.assertIn('generated_at', payload)

    def test_unrestricted_scope_is_not_limited(self):
        payload = self._run()
        self.assertFalse(payload['scope_limited'])

    def test_collector_and_variant_filters_reach_sql(self):
        conn = _FakeConn(rows=[ASSIGNMENT_ROW])
        with mock.patch.object(assignment_ops, '_scope', return_value=_scope()):
            assignment_ops.list_assignments(
                conn, {},
                {
                    'collector_id': 'collector-1',
                    'module_variant_id': 'variant-1',
                },
            )
        sql, params = conn.calls[0]
        self.assertIn('a.collector_id = ?', sql)
        self.assertIn('a.module_variant_id = ?', sql)
        self.assertEqual(params, ('collector-1', 'variant-1'))

    def test_enabled_filter_applies_after_projection(self):
        disabled = dict(ASSIGNMENT_ROW, id='assignment-2', enabled=0)
        payload = self._run(
            params={'enabled': 'false'},
            rows=[ASSIGNMENT_ROW, disabled],
        )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['id'], 'assignment-2')

    def test_keyword_matches_hostname_and_variant(self):
        payload = self._run(params={'q': 'if_mib'})
        self.assertEqual(payload['total'], 1)
        payload = self._run(params={'q': 'nomatch'})
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['items'], [])

    def test_pagination(self):
        rows = [
            dict(ASSIGNMENT_ROW, id=f'assignment-{index}')
            for index in range(3)
        ]
        payload = self._run(params={'page': 2, 'page_size': 2}, rows=rows)
        self.assertEqual(payload['total'], 3)
        self.assertEqual(len(payload['items']), 1)

    def test_invalid_page_size_rejected(self):
        with self.assertRaisesMessage(ValueError, 'page_size 必须在'):
            self._run(params={'page_size': 500})


class DeviceAssignmentTests(SimpleTestCase):
    def test_missing_device_raises_lookup_error(self):
        conn = _FakeConn(fetched=[None])
        with mock.patch.object(assignment_ops, '_scope', return_value=_scope()):
            with self.assertRaises(LookupError):
                assignment_ops.list_device_assignments(conn, {}, 'device-404')

    def test_returns_device_assignments(self):
        conn = _FakeConn(rows=[ASSIGNMENT_ROW], fetched=[DEVICE_ROW])
        with mock.patch.object(assignment_ops, '_scope', return_value=_scope()):
            payload = assignment_ops.list_device_assignments(
                conn, {}, 'device-1',
            )
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['items'][0]['asset_id'], 'device-1')

    def test_blank_device_id_rejected(self):
        with self.assertRaisesMessage(ValueError, 'device_id 不能为空'):
            assignment_ops.list_device_assignments(_FakeConn(), {}, '')


class PreviewAssignmentsTests(SimpleTestCase):
    def _call(self, *, device=DEVICE_ROW, assignments=None, issues=None,
              compile_error=None):
        conn = _FakeConn(fetched=[device, COLLECTOR_ROW])
        engine = mock.Mock()
        if compile_error is not None:
            engine.build_assignments.side_effect = compile_error
        else:
            engine.build_assignments.return_value = assignments if assignments is not None else [{
                'asset_id': 'device-1',
                'hostname': 'edge-1',
                'collector_id': 'collector-1',
                'module_key': 'interfaces',
                'variant_key': 'if_mib',
                'module_variant_id': 'variant-1',
                'interval_seconds': 300,
                'scrape_timeout_seconds': 20,
                'enabled': True,
                'source_type': 'PLAN',
                'source_plan_id': 'plan-1',
                'credential_id': 'cred-should-not-leak',
                'auth_alias': 'auth_shouldnotleak',
                'assignment_hash': 'hash-should-not-leak',
            }]
        engine.validate_assignments.return_value = issues or []
        with mock.patch.object(
            assignment_ops, '_scope', return_value=_scope(),
        ), mock.patch.object(
            assignment_ops, '_load_inputs',
            return_value=(
                [DEVICE_ROW], [], [], [], [], [], {}, [], [],
            ),
        ), mock.patch(
            'netops.engine.services.monitoring_compiler.build_assignments',
            engine.build_assignments,
        ), mock.patch(
            'netops.engine.services.monitoring_compiler.validate_assignments',
            engine.validate_assignments,
        ):
            return assignment_ops.preview_device_assignments(
                conn, {}, 'device-1',
            )

    def test_preview_payload_whitelists_fields(self):
        payload = self._call()
        self.assertEqual(payload['collector_id'], 'collector-1')
        self.assertEqual(payload['device']['id'], 'device-1')
        self.assertEqual(len(payload['items']), 1)
        item = payload['items'][0]
        for leaked in ('credential_id', 'auth_alias', 'assignment_hash'):
            self.assertNotIn(leaked, item)
        self.assertEqual(payload['issues'], [])
        self.assertTrue(payload['can_apply'])
        self.assertIn('generated_at', payload)

    def test_preview_reports_chinese_issues_and_blocks_apply(self):
        payload = self._call(
            issues=['AUTH_NOT_CONFIGURED:device-1', 'TIMEOUT_INVALID:device-1:variant-1'],
        )
        self.assertEqual(
            payload['issues'],
            ['设备尚未绑定可用的 SNMP 凭据。', '采集超时时间必须小于采集周期。'],
        )
        self.assertFalse(payload['can_apply'])

    def test_preview_translates_compile_errors(self):
        from netops.engine.services.monitoring_compiler import CompileError

        with self.assertRaisesMessage(ValueError, 'SNMP 凭据'):
            self._call(
                compile_error=CompileError('AUTH_NOT_CONFIGURED:device-1'),
            )

    def test_preview_missing_device(self):
        with self.assertRaises(LookupError):
            self._call(device=None)

    def test_preview_empty_assignments_cannot_apply(self):
        payload = self._call(assignments=[])
        self.assertEqual(payload['items'], [])
        self.assertFalse(payload['can_apply'])


class AssignmentViewTests(SimpleTestCase):
    def _view(self):
        view = CollectionPlanViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(get_username=lambda: 'sx-demo'),
            data={},
        )
        return view

    def test_list_action_returns_payload(self):
        view = self._view()
        view.request.query_params = {}
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            assignment_ops, 'list_assignments',
            return_value={'items': [], 'total': 0},
        ):
            response = view.assignments(view.request)
        self.assertEqual(response.data, {'items': [], 'total': 0})

    def test_device_assignments_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            assignment_ops, 'list_device_assignments',
            side_effect=LookupError('设备不存在或不在授权范围内。'),
        ):
            with self.assertRaises(NotFound):
                view.device_assignments(view.request, device_id='device-404')

    def test_preview_maps_permission_error_to_403(self):
        view = self._view()
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            assignment_ops, 'preview_device_assignments',
            side_effect=PermissionError('没有权限。'),
        ):
            with self.assertRaises(PermissionDenied):
                view.preview_assignments(view.request, device_id='device-1')

    def test_preview_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch(
            'netops.monitoring.collection_plan_views.engine_connection',
            lambda: _fake_connection(_FakeConn()),
        ), mock.patch.object(
            CollectionPlanViewSet, 'netops_user', return_value={},
        ), mock.patch.object(
            assignment_ops, 'preview_device_assignments',
            side_effect=ValueError('设备尚未绑定可用的 SNMP 凭据。'),
        ):
            with self.assertRaises(ValidationError):
                view.preview_assignments(view.request, device_id='device-1')
