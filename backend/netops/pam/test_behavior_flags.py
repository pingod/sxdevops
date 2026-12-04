"""PAM 行为风险台账与复核的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.pam import behavior_risk_ops, behavior_risk_views
from netops.pam.behavior_risk_views import (
    PamBehaviorFlagListView,
    PamBehaviorFlagReviewView,
)

LIST_URL = '/api/netops/pam/behavior-flags/'
REVIEW_URL = '/api/netops/pam/behavior-flags/beh_1/review/'


class _Cursor:
    def __init__(self, one=None, many=None):
        self.one = one
        self.many = many

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.many or []


class _Conn:
    def __init__(self, results):
        self.results = list(results)
        self.queries = []
        self.committed = False

    def execute(self, sql, args=()):
        self.queries.append((' '.join(sql.split()), tuple(args)))
        return self.results.pop(0)

    def commit(self):
        self.committed = True


def _row(state='open', reviewed_by=None, reviewed_at=None):
    return (
        'beh_1', 'alice', 's1', 'L3', 45,
        '{"many_sessions": true, "off_hours": false}', state,
        '2026-12-03T10:00:00+00:00', reviewed_by, reviewed_at,
    )


def _request(method='GET', query=None):
    return SimpleNamespace(
        method=method,
        data={},
        query_params=query or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_reverse(self):
        self.assertEqual(reverse('netops-pam-behavior-flag-list'), LIST_URL)
        self.assertEqual(
            reverse('netops-pam-behavior-flag-review', args=['beh_1']), REVIEW_URL,
        )

    def test_permissions(self):
        self.assertEqual(
            PamBehaviorFlagListView.required_permissions, ('netops.pam.view',),
        )
        self.assertEqual(
            PamBehaviorFlagReviewView.required_permissions, ('netops.pam.operate',),
        )


class FlagFilterTests(SimpleTestCase):
    def test_filters_normalize(self):
        filters = behavior_risk_ops.normalize_flag_filters({
            'state': 'Open', 'risk_level': 'l3', 'search': ' ali ', 'page': '2',
            'page_size': '50',
        })
        self.assertEqual(filters['state'], 'open')
        self.assertEqual(filters['risk_level'], 'L3')
        self.assertEqual(filters['search'], 'ali')
        self.assertEqual(filters['page'], 2)
        self.assertEqual(filters['page_size'], 50)

    def test_invalid_enum_and_paging_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'state 仅支持'):
            behavior_risk_ops.normalize_flag_filters({'state': 'done'})
        with self.assertRaisesMessage(ValueError, 'risk_level 仅支持'):
            behavior_risk_ops.normalize_flag_filters({'risk_level': 'L9'})
        with self.assertRaisesMessage(ValueError, 'page_size 必须在 1–100'):
            behavior_risk_ops.normalize_flag_filters({'page_size': '101'})
        with self.assertRaisesMessage(ValueError, 'page 必须是整数'):
            behavior_risk_ops.normalize_flag_filters({'page': 'x'})


class ListFlagsTests(SimpleTestCase):
    def test_lists_tenant_scoped_page_with_filters(self):
        conn = _Conn([_Cursor(one=(3,)), _Cursor(many=[_row()])])
        payload = behavior_risk_ops.list_flags(
            conn,
            {'username': 'tester', 'tenant_id': 'tenant-a'},
            {'state': 'open', 'risk_level': 'L3', 'search': ' Ali ', 'page_size': '20'},
        )
        self.assertEqual(
            conn.queries[0][1],
            ('tenant-a', 'open', 'L3', '%ali%', '%ali%', '%ali%'),
        )
        self.assertEqual(conn.queries[1][1][-2:], (20, 0))
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], 20)
        item = payload['items'][0]
        self.assertEqual(item['id'], 'beh_1')
        self.assertEqual(item['signals'], {'many_sessions': True})
        self.assertEqual(item['risk_score'], 45)
        self.assertNotIn('tenant_id', item)

    def test_empty_page_and_default_tenant(self):
        conn = _Conn([_Cursor(one=None), _Cursor(many=[])])
        payload = behavior_risk_ops.list_flags(conn, {}, {})
        self.assertEqual(payload['items'], [])
        self.assertEqual(payload['total'], 0)
        self.assertEqual(conn.queries[0][1], ('tenant-default',))

    def test_invalid_filters_do_not_query(self):
        conn = _Conn([])
        with self.assertRaisesMessage(ValueError, 'risk_level 仅支持'):
            behavior_risk_ops.list_flags(conn, {}, {'risk_level': 'L9'})
        self.assertEqual(conn.queries, [])


class ReviewFlagTests(SimpleTestCase):
    def test_review_updates_open_flag(self):
        conn = _Conn([_Cursor(one=_row()), _Cursor()])
        payload = behavior_risk_ops.review_flag(
            conn, {'username': 'reviewer', 'tenant_id': 'tenant-a'}, ' beh_1 ',
        )
        self.assertEqual(payload['state'], 'reviewed')
        self.assertEqual(payload['reviewed_by'], 'reviewer')
        self.assertTrue(payload['reviewed_at'])
        update = conn.queries[1]
        self.assertIn('UPDATE pam_behavior_flags', update[0])
        self.assertEqual(update[1][0], 'reviewer')
        self.assertEqual(update[1][2:], ('beh_1', 'tenant-a'))

    def test_already_reviewed_flag_is_returned_unchanged(self):
        conn = _Conn([_Cursor(one=_row('reviewed', 'auditor', '2026-12-03T11:00:00+00:00'))])
        payload = behavior_risk_ops.review_flag(conn, {}, 'beh_1')
        self.assertEqual(payload['state'], 'reviewed')
        self.assertEqual(payload['reviewed_by'], 'auditor')
        self.assertEqual(len(conn.queries), 1)

    def test_missing_flag_returns_none(self):
        conn = _Conn([_Cursor(one=None)])
        self.assertIsNone(behavior_risk_ops.review_flag(conn, {}, 'beh_1'))

    def test_empty_flag_id_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'flag_id 不能为空'):
            behavior_risk_ops.review_flag(_Conn([]), {}, '   ')


class ViewTests(SimpleTestCase):
    def _connection(self, conn):
        manager = mock.MagicMock()
        manager.__enter__.return_value = conn
        manager.__exit__.return_value = False
        return manager

    def test_list_view_returns_payload(self):
        request = _request(query={'state': 'open'})
        conn = _Conn([])
        payload = {'items': [], 'total': 0, 'page': 1, 'page_size': 20}
        with mock.patch.object(
            PamBehaviorFlagListView, 'netops_user', return_value={'username': 'tester'},
        ):
            with mock.patch.object(
                behavior_risk_views, 'engine_connection',
                return_value=self._connection(conn),
            ):
                with mock.patch.object(
                    behavior_risk_ops, 'list_flags', return_value=payload,
                ) as list_flags:
                    response = PamBehaviorFlagListView().get(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(list_flags.call_args.args[1], {'username': 'tester'})
        self.assertEqual(list_flags.call_args.args[2], {'state': 'open'})

    def test_review_view_commits_and_writes_event_wall(self):
        request = _request(method='POST')
        conn = _Conn([])
        payload = {'id': 'beh_1', 'state': 'reviewed', 'risk_level': 'L3', 'risk_score': 45}
        with mock.patch.object(
            PamBehaviorFlagReviewView, 'netops_user', return_value={'username': 'tester'},
        ):
            with mock.patch.object(
                behavior_risk_views, 'engine_connection',
                return_value=self._connection(conn),
            ):
                with mock.patch.object(
                    behavior_risk_ops, 'review_flag', return_value=payload,
                ) as review:
                    with mock.patch.object(behavior_risk_views, 'mirror_event') as mirror:
                        response = PamBehaviorFlagReviewView().post(request, 'beh_1')
        self.assertTrue(conn.committed)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(review.call_args.args[2], 'beh_1')
        self.assertEqual(mirror.call_args.kwargs['action'], 'pam.behavior_flag.review')

    def test_review_view_maps_missing_flag_to_404(self):
        request = _request(method='POST')
        with mock.patch.object(
            PamBehaviorFlagReviewView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                behavior_risk_views, 'engine_connection',
                return_value=self._connection(_Conn([])),
            ):
                with mock.patch.object(
                    behavior_risk_ops, 'review_flag', return_value=None,
                ):
                    with self.assertRaisesMessage(NotFound, '行为风险标记不存在'):
                        PamBehaviorFlagReviewView().post(request, 'beh_1')

    def test_review_view_maps_validation_error(self):
        request = _request(method='POST')
        with mock.patch.object(
            PamBehaviorFlagReviewView, 'netops_user', return_value={},
        ):
            with mock.patch.object(
                behavior_risk_views, 'engine_connection',
                return_value=self._connection(_Conn([])),
            ):
                with mock.patch.object(
                    behavior_risk_ops, 'review_flag',
                    side_effect=ValueError('flag_id 不能为空。'),
                ):
                    with self.assertRaisesMessage(ValidationError, 'flag_id 不能为空'):
                        PamBehaviorFlagReviewView().post(request, '')
