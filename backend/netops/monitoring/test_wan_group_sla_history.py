"""WAN 链路分组删除与 SLA 策略历史的引擎与接口测试（不访问真实数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsConflict
from netops.engine.services import wan_circuit_service, wan_p1_service
from netops.monitoring import views


class _Cursor:
    def __init__(self, row=None, rows=None):
        self.row = row
        self.rows = rows or []

    def fetchone(self):
        return self.row

    def fetchall(self):
        return list(self.rows)


class _DeleteConn:
    def __init__(self, group, member):
        self.group = group
        self.member = member
        self.calls = []
        self.committed = False
        self.rolled_back = False

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'FROM wan_link_groups' in sql:
            return _Cursor(self.group)
        if 'JOIN wan_links' in sql:
            return _Cursor(self.member)
        return _Cursor()

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        pass


def _actor():
    return {'tenant_id': ''}


class DeleteGroupEngineTests(SimpleTestCase):
    def test_missing_group_raises_lookup(self):
        conn = _DeleteConn(None, None)
        with mock.patch.object(wan_p1_service, 'get_db_connection', return_value=conn):
            with self.assertRaises(LookupError):
                wan_p1_service.delete_wan_link_group('missing', _actor())
        self.assertTrue(conn.rolled_back)

    def test_group_with_members_is_rejected(self):
        conn = _DeleteConn({'id': 'g1', 'group_name': 'G', 'site_id': ''},
                           {'tenant_id': 'tenant-default', 'site_id': 's1'})
        with mock.patch.object(wan_p1_service, 'get_db_connection', return_value=conn):
            with self.assertRaises(wan_p1_service.WanLinkGroupInUseError):
                wan_p1_service.delete_wan_link_group('g1', _actor())
        self.assertFalse(conn.committed)
        self.assertFalse(any('DELETE FROM wan_link_groups' in sql for sql, _ in conn.calls))

    def test_empty_group_is_deleted_and_committed(self):
        conn = _DeleteConn({'id': 'g1', 'group_name': 'G', 'site_id': ''}, None)
        with mock.patch.object(wan_p1_service, 'get_db_connection', return_value=conn):
            result = wan_p1_service.delete_wan_link_group('g1', _actor())
        self.assertEqual(result, {'id': 'g1', 'group_name': 'G', 'deleted': True})
        self.assertTrue(conn.committed)
        self.assertTrue(any('DELETE FROM wan_link_groups' in sql for sql, _ in conn.calls))


class _HistoryConn:
    def __init__(self, link, total, rows):
        self.link = link
        self.total = total
        self.rows = rows
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'FROM wan_links' in sql:
            return _Cursor(self.link)
        if 'COUNT(*)' in sql:
            return _Cursor({'total': self.total})
        return _Cursor(rows=self.rows)

    def close(self):
        pass


class SlaHistoryEngineTests(SimpleTestCase):
    def test_returns_newest_first_with_pagination(self):
        conn = _HistoryConn(
            {'id': 'l1', 'tenant_id': 't1'}, 3,
            [
                {'id': 'h2', 'policy_version': 2, 'policy_json': {'availability_target_pct': 99.9},
                 'changed_by': 'alice', 'created_at': '2026-12-06T01:00:00+00:00'},
                {'id': 'h1', 'policy_version': 1, 'policy_json': {'availability_target_pct': 99.5},
                 'changed_by': 'bob', 'created_at': '2026-12-05T01:00:00+00:00'},
            ],
        )
        with mock.patch.object(wan_circuit_service, 'get_db_connection', return_value=conn):
            payload = wan_circuit_service.list_wan_circuit_sla_history(
                'l1', tenant_id='t1', page=2, page_size=2,
            )
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['items'][0]['policy_version'], 2)
        history_sql, history_params = conn.calls[-1]
        self.assertIn('ORDER BY created_at DESC', history_sql)
        self.assertEqual(history_params, ('l1', 2, 2))

    def test_missing_or_foreign_link_returns_none(self):
        for link, tenant in ((None, 't1'), ({'id': 'l1', 'tenant_id': 't2'}, 't1')):
            conn = _HistoryConn(link, 0, [])
            with mock.patch.object(wan_circuit_service, 'get_db_connection', return_value=conn):
                self.assertIsNone(wan_circuit_service.list_wan_circuit_sla_history(
                    'l1', tenant_id=tenant,
                ))


def _request():
    return SimpleNamespace(
        method='GET', data={}, query_params={},
        user=SimpleNamespace(username='alice', get_username=lambda: 'alice'),
    )


class ViewTests(SimpleTestCase):
    def test_sla_history_route(self):
        self.assertEqual(
            reverse('netops-wan-link-sla-history', kwargs={'pk': 'l1'}),
            '/api/netops/wan-links/l1/sla-history/',
        )

    def test_group_destroy_requires_manage_and_maps_conflict(self):
        request = _request()
        request.method = 'DELETE'
        error = wan_p1_service.WanLinkGroupInUseError('still has members')
        with mock.patch.object(views, '_require_permission') as permission, \
                mock.patch.object(views, '_wan_actor', return_value={}), \
                mock.patch.object(
                    wan_p1_service, 'delete_wan_link_group', side_effect=error,
                ):
            with self.assertRaises(NetopsConflict) as ctx:
                views.WanLinkGroupViewSet().destroy(request, 'g1')
        permission.assert_called_once_with(request, 'netops.wan.manage', mock.ANY)
        self.assertEqual(ctx.exception.status_code, 409)

    def test_group_destroy_returns_204(self):
        request = _request()
        request.method = 'DELETE'
        with mock.patch.object(views, '_require_permission'), \
                mock.patch.object(views, '_wan_actor', return_value={}), \
                mock.patch.object(views, 'mirror_event'), \
                mock.patch.object(
                    wan_p1_service, 'delete_wan_link_group',
                    return_value={'id': 'g1', 'group_name': 'G', 'deleted': True},
                ):
            response = views.WanLinkGroupViewSet().destroy(request, 'g1')
        self.assertEqual(response.status_code, 204)

    def test_sla_history_missing_link_is_404(self):
        request = _request()
        request.query_params = {}
        with mock.patch.object(
            wan_circuit_service, 'list_wan_circuit_sla_history', return_value=None,
        ):
            with self.assertRaises(NotFound):
                views.WanLinkViewSet().sla_history(request, 'missing')

    def test_sla_history_passes_pagination(self):
        request = _request()
        request.query_params = {'page': '2', 'page_size': '5'}
        with mock.patch.object(
            wan_circuit_service, 'list_wan_circuit_sla_history',
            return_value={'items': [], 'total': 0},
        ) as service:
            response = views.WanLinkViewSet().sla_history(request, 'l1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(service.call_args.kwargs['page'], 2)
        self.assertEqual(service.call_args.kwargs['page_size'], 5)
