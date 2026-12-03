"""配置模板任务草稿浏览与删除的单元测试（不访问数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_draft_ops, wave2_views
from netops.config.wave2_views import ConfigTemplateViewSet

DRAFT_ROW = {
    'id': 'draft-1',
    'template_id': 'tpl-1',
    'template_name': 'VLAN 下发',
    'vendor': 'vendor-a',
    'template_version': '2.1',
    'parameter_profile_id': 'profile-1',
    'parameters_json': json.dumps({'vlan_id': 100, 'password': '***'}),
    'rendered_output': 'vlan 100\n description user',
    'render_summary_json': json.dumps({
        'line_count': 2,
        'command_count': 2,
        'used_variables': ['vlan_id'],
        'defaulted_variables': [],
    }),
    'risk_level': 'low',
    'validation_result_json': json.dumps({
        'warnings': [{'code': 'w1', 'message': '注意'}],
        'errors': [],
        'risk_items': [{'code': 'r1'}],
    }),
    'status': 'draft',
    'created_by': 'tester',
    'created_at': '2026-12-03T10:00:00+00:00',
    'updated_at': '2026-12-03T10:00:00+00:00',
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, count=0, rows=None, status='draft'):
        self.count = count
        self.rows = rows if rows is not None else []
        self.status = status
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT COUNT(*) AS CNT FROM CONFIG_TEMPLATE_TASK_DRAFTS'):
            return _Result([{'cnt': self.count}])
        if text.startswith('SELECT D.ID, D.TEMPLATE_ID'):
            return _Result(self.rows)
        if text.startswith('SELECT STATUS FROM CONFIG_TEMPLATE_TASK_DRAFTS'):
            return _Result([{'status': self.status}] if self.status else [])
        if text.startswith('DELETE FROM CONFIG_TEMPLATE_TASK_DRAFTS'):
            return _Result()
        raise AssertionError(f'未预期的 SQL: {text}')

    def commit(self):
        self.commits += 1


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _user(username='tester'):
    return SimpleNamespace(username=username, get_username=lambda: username)


def _request(method='GET', params=None, data=None):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=_user(),
    )


class ListDraftsTests(SimpleTestCase):
    def test_lists_with_filters_and_pagination(self):
        conn = _Conn(count=3, rows=[DRAFT_ROW])
        result = template_draft_ops.list_drafts(
            conn, status='draft', template_id='tpl-1', created_by='tester',
            page=2, page_size=10,
        )
        self.assertEqual(result['total'], 3)
        self.assertEqual(result['page'], 2)
        self.assertEqual(result['page_size'], 10)
        self.assertEqual(len(result['items']), 1)
        count_sql, count_args = conn.calls[0]
        self.assertIn('D.STATUS = ?', count_sql)
        self.assertEqual(count_args, ('draft', 'tpl-1', 'tester'))
        list_sql, list_args = conn.calls[1]
        self.assertIn('ORDER BY D.CREATED_AT DESC', list_sql)
        self.assertEqual(list_args, ('draft', 'tpl-1', 'tester', 10, 10))

    def test_item_projection_omits_parameters_and_output(self):
        conn = _Conn(count=1, rows=[DRAFT_ROW])
        item = template_draft_ops.list_drafts(conn)['items'][0]
        self.assertEqual(item['template_name'], 'VLAN 下发')
        self.assertEqual(item['summary']['line_count'], 2)
        self.assertEqual(item['summary']['command_count'], 2)
        self.assertEqual(item['summary']['warning_count'], 1)
        self.assertEqual(item['redirect_path'], '/automation/tasks?template_draft=draft-1')
        self.assertNotIn('parameters', item)
        self.assertNotIn('rendered_output', item)

    def test_page_size_is_capped(self):
        conn = _Conn(count=0)
        result = template_draft_ops.list_drafts(conn, page=0, page_size=10_000)
        self.assertEqual(result['page'], 1)
        self.assertEqual(result['page_size'], 100)


class GetDraftTests(SimpleTestCase):
    def test_returns_redacted_detail(self):
        conn = _Conn(rows=[DRAFT_ROW])
        item = template_draft_ops.get_draft(conn, 'draft-1')
        self.assertEqual(item['parameters'], {'vlan_id': 100, 'password': '***'})
        self.assertEqual(item['rendered_output'], 'vlan 100\n description user')
        self.assertEqual(item['validation']['warnings'][0]['code'], 'w1')
        self.assertEqual(conn.calls[0][1], ('draft-1',))

    def test_missing_draft_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '任务草稿不存在'):
            template_draft_ops.get_draft(_Conn(rows=[]), 'draft-x')
        with self.assertRaisesMessage(LookupError, '任务草稿不存在'):
            template_draft_ops.get_draft(_Conn(), '')


class DeleteDraftTests(SimpleTestCase):
    def test_deletes_draft_and_commits(self):
        conn = _Conn(status='draft')
        result = template_draft_ops.delete_draft(conn, 'draft-1')
        self.assertTrue(result['deleted'])
        self.assertEqual(conn.commits, 1)
        self.assertTrue(conn.calls[-1][0].startswith('DELETE FROM CONFIG_TEMPLATE_TASK_DRAFTS'))

    def test_non_draft_status_is_rejected(self):
        conn = _Conn(status='consumed')
        with self.assertRaisesMessage(ValueError, '只有草稿状态的任务草稿可以删除'):
            template_draft_ops.delete_draft(conn, 'draft-1')
        self.assertFalse(any(call[0].startswith('DELETE') for call in conn.calls))
        self.assertEqual(conn.commits, 0)

    def test_missing_draft_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '任务草稿不存在'):
            template_draft_ops.delete_draft(_Conn(status=''), 'draft-x')


class DraftRouteTests(SimpleTestCase):
    def test_list_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-template-task-draft'),
            '/api/netops/config-templates/task-drafts/',
        )

    def test_detail_route_is_reversible(self):
        self.assertEqual(
            reverse(
                'netops-config-template-task-draft-detail',
                kwargs={'draft_id': 'draft-1'},
            ),
            '/api/netops/config-templates/task-drafts/draft-1/',
        )

    def test_permissions_are_split_by_action(self):
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['task_draft'],
            'netops.job.view',
        )
        self.assertEqual(
            ConfigTemplateViewSet.rbac_permissions['task_draft_detail'],
            'netops.job.view',
        )


class DraftViewTests(SimpleTestCase):
    def test_list_returns_service_payload(self):
        view = ConfigTemplateViewSet()
        request = _request('GET', {'status': 'draft', 'page': '2'})
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'list_drafts',
            return_value={'items': [], 'total': 0, 'page': 2, 'page_size': 20},
        ) as listed:
            response = view.task_draft(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['page'], 2)
        self.assertEqual(listed.call_args.kwargs['status'], 'draft')
        self.assertEqual(listed.call_args.kwargs['page'], '2')

    def test_create_requires_job_manage(self):
        view = ConfigTemplateViewSet()
        request = _request('POST', data={'template_id': 'tpl-1'})
        view.request = request
        with mock.patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaises(PermissionDenied):
                view.task_draft(request)

    def test_detail_returns_service_payload(self):
        view = ConfigTemplateViewSet()
        request = _request('GET')
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'get_draft', return_value={'id': 'draft-1'},
        ):
            response = view.task_draft_detail(request, draft_id='draft-1')
        self.assertEqual(response.data['id'], 'draft-1')

    def test_delete_requires_job_manage(self):
        view = ConfigTemplateViewSet()
        request = _request('DELETE')
        view.request = request
        with mock.patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaises(PermissionDenied):
                view.task_draft_detail(request, draft_id='draft-1')

    def test_delete_mirrors_event(self):
        view = ConfigTemplateViewSet()
        request = _request('DELETE')
        view.request = request
        with mock.patch('rbac.services.user_has_permissions', return_value=True), \
                mock.patch.object(
                    wave2_views, 'engine_connection', return_value=_Context(_Conn()),
                ), mock.patch.object(
                    template_draft_ops, 'delete_draft',
                    return_value={'id': 'draft-1', 'deleted': True, 'status': 'draft'},
                ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = view.task_draft_detail(request, draft_id='draft-1')
        self.assertEqual(response.data['deleted'], True)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.template.task_draft.delete',
        )

    def test_delete_maps_conflict_and_records_failure(self):
        view = ConfigTemplateViewSet()
        request = _request('DELETE')
        view.request = request
        with mock.patch('rbac.services.user_has_permissions', return_value=True), \
                mock.patch.object(
                    wave2_views, 'engine_connection', return_value=_Context(_Conn()),
                ), mock.patch.object(
                    template_draft_ops, 'delete_draft',
                    side_effect=ValueError('只有草稿状态的任务草稿可以删除。'),
                ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '只有草稿状态的任务草稿可以删除'):
                view.task_draft_detail(request, draft_id='draft-1')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.template.task_draft.delete',
        )

    def test_detail_maps_missing_to_not_found(self):
        view = ConfigTemplateViewSet()
        request = _request('GET')
        view.request = request
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(
            template_draft_ops, 'get_draft',
            side_effect=LookupError('任务草稿不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '任务草稿不存在'):
                view.task_draft_detail(request, draft_id='draft-x')
