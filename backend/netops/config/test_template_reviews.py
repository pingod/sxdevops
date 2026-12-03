"""配置模板审核记录浏览单元测试（不连接真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import template_review_ops, template_service
from netops.config.wave2_views import ConfigTemplateViewSet

TEMPLATE = {
    'id': 'template-1',
    'name': 'VLAN 模板',
    'current_version': '1.2',
}

REVIEWS = [
    {
        'id': 'review-2',
        'template_id': 'template-1',
        'template_version': '1.2',
        'action': 'approved',
        'note': '参数已确认',
        'reviewer': 'alice',
        'reviewed_at': '2026-12-03T02:00:00+00:00',
    },
    {
        'id': 'review-1',
        'template_id': 'template-1',
        'template_version': '1.1',
        'action': 'rejected',
        'note': '缺少回滚脚本',
        'reviewer': 'bob',
        'reviewed_at': '2026-12-02T09:00:00+00:00',
    },
]


class _Cursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _Conn:
    def __init__(self, rows=None, total=None):
        self.rows = list(rows if rows is not None else REVIEWS)
        self.total = len(self.rows) if total is None else total
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        norm = ' '.join(sql.split()).upper()
        if norm.startswith('SELECT COUNT(*)'):
            return _Cursor([{'count': self.total}])
        if 'FROM CONFIG_TEMPLATE_REVIEWS' in norm:
            return _Cursor(self.rows)
        return _Cursor()


class ListReviewTests(SimpleTestCase):
    def _call(self, params=None, *, conn=None, missing=False):
        conn = conn or _Conn()
        if missing:
            patcher = mock.patch.object(
                template_service, 'get_template',
                side_effect=LookupError('配置模板不存在'),
            )
        else:
            patcher = mock.patch.object(
                template_service, 'get_template', return_value=dict(TEMPLATE),
            )
        with patcher:
            result = template_review_ops.list_reviews(conn, 'template-1', params or {})
        return result, conn

    def test_returns_reviews_with_total_and_limit(self):
        result, conn = self._call()
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['limit'], 50)
        self.assertEqual([item['id'] for item in result['items']], ['review-2', 'review-1'])
        self.assertEqual(result['items'][0]['action'], 'approved')
        rows_sql, rows_params = conn.statements[-1]
        self.assertIn('ORDER BY reviewed_at DESC', rows_sql)
        self.assertEqual(rows_params, ('template-1', 50))

    def test_custom_limit_is_passed_through(self):
        result, conn = self._call({'limit': '10'})
        self.assertEqual(result['limit'], 10)
        self.assertEqual(conn.statements[-1][1], ('template-1', 10))

    def test_invalid_limit_is_rejected(self):
        for value in ('0', '201', 'abc'):
            with self.assertRaisesRegex(ValueError, '1-200'):
                self._call({'limit': value})

    def test_missing_template_maps_to_lookup_error(self):
        with self.assertRaisesRegex(LookupError, '配置模板不存在'):
            self._call(missing=True)

    def test_items_use_whitelisted_columns(self):
        result, conn = self._call()
        select_sql = conn.statements[-1][0]
        self.assertNotIn('*', select_sql)
        self.assertEqual(
            set(result['items'][0]),
            {'id', 'template_id', 'template_version', 'action', 'note', 'reviewer', 'reviewed_at'},
        )


class ReviewViewTests(SimpleTestCase):
    def _view(self):
        view = ConfigTemplateViewSet()
        view.request = SimpleNamespace(
            user=SimpleNamespace(username='sx-demo', get_username=lambda: 'sx-demo'),
            data={},
            query_params={},
        )
        return view

    def test_reviews_returns_payload(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_review_ops, 'list_reviews',
            return_value={'items': [], 'total': 0, 'limit': 50},
        ):
            response = view.reviews(view.request, pk='template-1')
        self.assertEqual(response.data['total'], 0)

    def test_reviews_maps_value_error_to_400(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_review_ops, 'list_reviews',
            side_effect=ValueError('limit 必须是 1-200 的整数。'),
        ):
            with self.assertRaises(ValidationError):
                view.reviews(view.request, pk='template-1')

    def test_reviews_maps_lookup_error_to_404(self):
        view = self._view()
        with mock.patch(
            'netops.config.wave2_views.engine_connection', _fake_connection,
        ), mock.patch.object(
            template_review_ops, 'list_reviews',
            side_effect=LookupError('配置模板不存在'),
        ):
            with self.assertRaises(NotFound):
                view.reviews(view.request, pk='missing')


def _fake_connection():
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        yield _Conn()

    return _ctx()
