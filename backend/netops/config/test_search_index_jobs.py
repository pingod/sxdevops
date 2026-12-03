"""配置搜索索引任务浏览的单元测试（不访问数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import search_service, wave2_views
from netops.config.wave2_views import ConfigSearchViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.calls = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID, SCOPE_TYPE'):
            return _Result(self.rows)
        return _Result()


def _job(**overrides):
    payload = {
        'id': 'job-1',
        'scope_type': 'device',
        'scope_value': 'device-1',
        'parser_version': 'ncm-search-v1',
        'status': 'COMPLETED',
        'total_items': 12,
        'completed_items': 11,
        'failed_items': 1,
        'error_text': 'snapshot unreadable',
        'requested_by': 'tester',
        'created_at': '2026-12-03T00:00:00+00:00',
        'started_at': '2026-12-03T00:00:01+00:00',
        'completed_at': '2026-12-03T00:00:09+00:00',
        'tenant_id': 'tenant-x',
        'internal_trace_id': 'trace-1',
    }
    payload.update(overrides)
    return payload


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _request(params=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data={},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = ConfigSearchViewSet()
    view.request = request
    return view


class RouteAndPermissionTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-search-index-jobs'),
            '/api/netops/config-search/index/jobs/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            ConfigSearchViewSet.rbac_permissions['index_jobs'],
            'netops.config.manage',
        )


class ListIndexJobsTests(SimpleTestCase):
    def test_projects_whitelisted_fields(self):
        conn = _Conn(rows=[_job()])
        result = search_service.list_index_jobs(conn)
        self.assertEqual(result['total'], 1)
        item = result['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'scope_type', 'scope_value', 'parser_version', 'status',
                'total_items', 'completed_items', 'failed_items', 'error_text',
                'requested_by', 'created_at', 'started_at', 'completed_at',
            },
        )
        self.assertEqual(item['id'], 'job-1')
        self.assertEqual(item['status'], 'completed')
        self.assertEqual(item['total_items'], 12)
        self.assertEqual(item['failed_items'], 1)

    def test_empty_table_returns_empty_envelope(self):
        result = search_service.list_index_jobs(_Conn())
        self.assertEqual(result, {'items': [], 'total': 0})

    def test_default_limit_and_ordering(self):
        conn = _Conn()
        search_service.list_index_jobs(conn)
        sql, params = conn.calls[0]
        self.assertIn('ORDER BY CREATED_AT DESC', sql)
        self.assertEqual(params, (20,))

    def test_limit_is_clamped(self):
        conn = _Conn()
        search_service.list_index_jobs(conn, limit=999)
        self.assertEqual(conn.calls[0][1], (search_service.INDEX_JOB_LIMIT,))
        conn = _Conn()
        search_service.list_index_jobs(conn, limit=0)
        self.assertEqual(conn.calls[0][1], (1,))

    def test_non_integer_limit_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'limit 必须是'):
            search_service.list_index_jobs(_Conn(), limit='abc')

    def test_error_summary_is_truncated(self):
        conn = _Conn(rows=[_job(error_text='x' * 800)])
        item = search_service.list_index_jobs(conn)['items'][0]
        self.assertEqual(len(item['error_text']), 500)

    def test_numbers_are_normalized(self):
        conn = _Conn(rows=[_job(total_items=None, completed_items='7', failed_items=0)])
        item = search_service.list_index_jobs(conn)['items'][0]
        self.assertEqual(item['total_items'], 0)
        self.assertEqual(item['completed_items'], 7)
        self.assertEqual(item['failed_items'], 0)


class IndexJobsViewTests(SimpleTestCase):
    def test_returns_items_and_forwards_limit(self):
        request = _request({'limit': '5'})
        conn = _Conn(rows=[_job()])
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ):
            response = _view(request).index_jobs(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(conn.calls[0][1], (5,))

    def test_invalid_limit_maps_to_400(self):
        request = _request({'limit': 'x'})
        with mock.patch.object(
            wave2_views, 'engine_connection',
            return_value=_Context(_Conn()),
        ):
            with self.assertRaisesMessage(ValidationError, 'limit 必须是'):
                _view(request).index_jobs(request)
