"""配置 Diff 人工确认、来源关联与验证工作流的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import diff_workflow_ops, wave2_views
from netops.config.wave2_views import ConfigDiffViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """按 SQL 前缀应答设备、快照、工作流与写入。"""

    def __init__(self, device=True, pair=('snap-a', 'snap-b'), workflows=None):
        self.device = device
        self.pair = pair
        self.workflows = workflows or []
        self.calls = []
        self.committed = False

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID FROM DEVICES'):
            return _Result([{'id': params[0]}] if self.device else [])
        if text.startswith('SELECT ID FROM CONFIG_SNAPSHOTS'):
            return _Result([{'id': item} for item in self.pair])
        if text.startswith('SELECT * FROM CONFIG_CHANGE_VALIDATION_WORKFLOWS'):
            return _Result(self.workflows)
        return _Result()

    def commit(self):
        self.committed = True


def _request(data=None, params=None, method='POST', username='tester'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(username=username, get_username=lambda: username),
    )


def _view(request):
    view = ConfigDiffViewSet()
    view.request = request
    return view


def _workflow(**overrides):
    payload = {
        'id': 'wf-1',
        'change_order_id': 'CHG-1',
        'device_id': 'device-1',
        'before_snapshot_id': 'snap-a',
        'expected_snapshot_id': 'snap-b',
        'after_snapshot_id': '',
        'stage': 'precheck',
        'dry_run_result_json': '{"has_changes": true, "changed_objects": 2}',
        'risk_summary_json': '{"high": 1}',
        'precheck_result_json': '{"note": "预检"}',
        'postcheck_result_json': '{}',
        'rollback_plan_json': '{}',
        'requires_mfa': 1,
        'approved_by': '',
        'executed_by': 'tester',
        'status': 'precheck',
        'created_at': '2026-12-03T00:00:00+00:00',
        'updated_at': '2026-12-03T00:00:00+00:00',
    }
    payload.update(overrides)
    return payload


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-config-diff-confirm'),
            '/api/netops/config-diff/confirm/',
        )
        self.assertEqual(
            reverse('netops-config-diff-source-links'),
            '/api/netops/config-diff/source-links/',
        )
        self.assertEqual(
            reverse('netops-config-diff-workflows'),
            '/api/netops/config-diff/workflows/',
        )

    def test_permissions_split_view_and_manage(self):
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['workflows'],
            'netops.config.view',
        )
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['confirm'],
            'netops.config.manage',
        )
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['source_links'],
            'netops.config.manage',
        )


class WorkflowListTests(SimpleTestCase):
    def test_projects_workflow_json_fields(self):
        conn = _Conn(workflows=[_workflow()])
        payload = diff_workflow_ops.list_workflows(
            conn, {'device_id': 'device-1', 'limit': '10'},
        )
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertTrue(item['requires_mfa'])
        self.assertEqual(item['dry_run']['changed_objects'], 2)
        self.assertEqual(item['risk_summary'], {'high': 1})
        self.assertEqual(item['precheck_result'], {'note': '预检'})
        self.assertNotIn('dry_run_result_json', item)
        count_sql, count_args = conn.calls[0]
        self.assertIn('WHERE DEVICE_ID = ?', count_sql)
        self.assertEqual(count_args, ('device-1', 10))

    def test_limit_is_clamped(self):
        conn = _Conn()
        diff_workflow_ops.list_workflows(conn, {'limit': '999'})
        self.assertEqual(conn.calls[0][1][-1], diff_workflow_ops.MAX_LIMIT)

    def test_non_integer_limit(self):
        with self.assertRaisesMessage(ValueError, 'limit 必须是整数'):
            diff_workflow_ops.list_workflows(_Conn(), {'limit': 'x'})


class CreateWorkflowTests(SimpleTestCase):
    def test_requires_device_and_valid_stage(self):
        with self.assertRaisesMessage(ValueError, '设备 ID不能为空'):
            diff_workflow_ops.create_workflow(_Conn(), {})
        with self.assertRaisesMessage(ValueError, '阶段只接受'):
            diff_workflow_ops.create_workflow(
                _Conn(), {'device_id': 'device-1', 'stage': 'unknown'},
            )

    def test_missing_device_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '设备不存在'):
            diff_workflow_ops.create_workflow(
                _Conn(device=False), {'device_id': 'device-x'},
            )

    def test_dry_run_uses_diff_analysis(self):
        conn = _Conn()
        analysis = {
            'has_changes': True,
            'summary': {'changed_objects': 3, 'risk_counts': {'high': 2}},
            'unified_diff': ['- a', '+ b'],
            'requires_mfa': True,
        }
        with mock.patch(
            'netops.config.diff_service.analyze', return_value=analysis,
        ) as analyze:
            result = diff_workflow_ops.create_workflow(conn, {
                'device_id': 'device-1',
                'before_snapshot_id': 'snap-a',
                'expected_snapshot_id': 'snap-b',
                'change_order_id': 'CHG-1',
                'stage': 'dry_run',
            }, actor='tester')
        self.assertEqual(analyze.call_args.args[1:4], ('device-1', 'snap-a', 'snap-b'))
        self.assertEqual(result['stage'], 'dry_run')
        self.assertEqual(result['dry_run']['changed_objects'], 3)
        self.assertEqual(result['risk_summary'], {'high': 2})
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_CHANGE_VALIDATION_WORKFLOWS', insert_sql)
        self.assertIn('tester', insert_args)
        self.assertTrue(conn.committed)

    def test_dry_run_skipped_without_pair(self):
        conn = _Conn()
        with mock.patch('netops.config.diff_service.analyze') as analyze:
            result = diff_workflow_ops.create_workflow(
                conn, {'device_id': 'device-1'}, actor='tester',
            )
        analyze.assert_not_called()
        self.assertEqual(result['dry_run'], {})


class ConfirmTests(SimpleTestCase):
    def test_validates_required_fields_and_status(self):
        with self.assertRaisesMessage(ValueError, 'A 快照 ID不能为空'):
            diff_workflow_ops.confirm(_Conn(), {'device_id': 'device-1'})
        with self.assertRaisesMessage(ValueError, '确认状态只接受'):
            diff_workflow_ops.confirm(_Conn(), {
                'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
                'snapshot_b_id': 'snap-b', 'status': 'ignored',
            })

    def test_rejects_same_snapshot(self):
        with self.assertRaisesMessage(ValueError, '同一份快照'):
            diff_workflow_ops.confirm(_Conn(), {
                'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
                'snapshot_b_id': 'snap-a',
            })

    def test_rejects_foreign_snapshot(self):
        with self.assertRaisesMessage(LookupError, 'A/B 快照不存在'):
            diff_workflow_ops.confirm(_Conn(pair=('snap-a',)), {
                'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
                'snapshot_b_id': 'snap-z',
            })

    def test_inserts_confirmation(self):
        conn = _Conn()
        result = diff_workflow_ops.confirm(conn, {
            'device_id': 'device-1',
            'snapshot_a_id': 'snap-a',
            'snapshot_b_id': 'snap-b',
            'status': 'expected',
            'note': '变更窗口内',
        }, actor='tester')
        self.assertTrue(result['success'])
        self.assertEqual(result['status'], 'expected')
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_DIFF_CONFIRMATIONS', insert_sql)
        self.assertEqual(insert_args[4], 'expected')
        self.assertTrue(conn.committed)


class SourceLinkTests(SimpleTestCase):
    def test_validates_source_type_and_id(self):
        with self.assertRaisesMessage(ValueError, '来源类型只接受'):
            diff_workflow_ops.link_source(_Conn(), {
                'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
                'snapshot_b_id': 'snap-b', 'source_type': 'manual',
                'source_id': 'x',
            })
        with self.assertRaisesMessage(ValueError, '来源 ID不能为空'):
            diff_workflow_ops.link_source(_Conn(), {
                'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
                'snapshot_b_id': 'snap-b', 'source_type': 'change_order',
            })

    def test_inserts_link_and_clears_cache(self):
        conn = _Conn()
        result = diff_workflow_ops.link_source(conn, {
            'device_id': 'device-1',
            'snapshot_a_id': 'snap-a',
            'snapshot_b_id': 'snap-b',
            'source_type': 'change_order',
            'source_id': 'CHG-1',
            'source_label': '接口调整',
        }, actor='tester')
        self.assertEqual(result['source_type'], 'change_order')
        sqls = [call[0] for call in conn.calls]
        self.assertTrue(any('INSERT INTO CONFIG_DIFF_SOURCE_LINKS' in s for s in sqls))
        self.assertTrue(any('DELETE FROM CONFIG_DIFF_CACHE' in s for s in sqls))
        self.assertTrue(conn.committed)


class ViewTests(SimpleTestCase):
    def test_confirm_mirrors_event(self):
        request = _request({
            'device_id': 'device-1', 'snapshot_a_id': 'snap-a',
            'snapshot_b_id': 'snap-b',
        })
        with mock.patch.object(
            wave2_views, 'engine_connection',
            return_value=_context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).confirm(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(event.call_args.kwargs['action'], 'netops.diff.confirm')

    def test_confirm_failure_mirrors_and_translates(self):
        request = _request({'device_id': 'device-1'})
        with mock.patch.object(
            wave2_views, 'engine_connection',
            return_value=_context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaises(ValidationError):
                _view(request).confirm(request)
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.diff.confirm',
        )

    def test_workflow_create_mirrors_event(self):
        request = _request({'device_id': 'device-1', 'stage': 'approval'})
        with mock.patch.object(
            wave2_views, 'engine_connection',
            return_value=_context(_Conn()),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).workflows(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'], 'netops.diff.workflow.create',
        )

    def test_workflow_list_returns_items(self):
        conn = _Conn(workflows=[_workflow()])
        request = _request(method='GET', params={})
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_context(conn),
        ):
            response = _view(request).workflows(request)
        self.assertEqual(response.data['total'], 1)


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _context(conn):
    return _Context(conn)
