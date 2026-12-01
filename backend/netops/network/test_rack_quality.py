"""机架数据质量接口与问题回填的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import rack_quality_ops
from netops.network import views as network_views
from netops.network.urls import router
from netops.network.views import RackQualityViewSet, RackViewSet, _quality_page


@contextmanager
def _connection(conn):
    yield conn


class FakeRows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, rows=None):
        self.rows = list(rows or [])
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((' '.join(sql.split()), params))
        return FakeRows(self.rows)

    def close(self):
        return None


class RackQualityRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _view, _base in router.registry}
        self.assertIn('rack-data-quality', prefixes)
        self.assertEqual(
            reverse('netops-rack-data-quality-list'),
            '/api/netops/rack-data-quality/',
        )
        self.assertEqual(
            reverse('netops-rack-data-quality-audit'),
            '/api/netops/rack-data-quality/audit/',
        )
        self.assertEqual(
            reverse('netops-rack-data-quality-resolve', kwargs={'issue_id': 'q1'}),
            '/api/netops/rack-data-quality/issues/q1/resolve/',
        )
        self.assertEqual(
            reverse('netops-cmdb-rack-quality-issues', kwargs={'pk': 'r1'}),
            '/api/netops/cmdb-racks/r1/quality-issues/',
        )
        self.assertEqual(
            reverse('netops-cmdb-rack-audit-quality', kwargs={'pk': 'r1'}),
            '/api/netops/cmdb-racks/r1/quality-issues/audit/',
        )

    def test_permissions_split_read_and_manage(self):
        self.assertEqual(RackQualityViewSet.netops_module, 'cmdb')
        self.assertEqual(
            RackQualityViewSet.rbac_permissions['list'], 'netops.cmdb.view'
        )
        self.assertEqual(
            RackQualityViewSet.rbac_permissions['audit'], 'netops.cmdb.manage'
        )
        self.assertEqual(
            RackQualityViewSet.rbac_permissions['resolve'], 'netops.cmdb.manage'
        )
        self.assertEqual(
            RackViewSet.rbac_permissions['quality_issues'], 'netops.cmdb.view'
        )
        self.assertEqual(
            RackViewSet.rbac_permissions['audit_quality'], 'netops.cmdb.manage'
        )


class RackQualityFilterTests(SimpleTestCase):
    def test_defaults_to_open_and_blank_filters(self):
        filters = rack_quality_ops.normalize_filters({})
        self.assertEqual(filters, {
            'status': 'open', 'severity': None, 'entity_type': None,
            'issue_code': None, 'rack_id': None,
        })

    def test_normalises_case_and_whitespace(self):
        filters = rack_quality_ops.normalize_filters({
            'status': ' ALL ', 'severity': ' ERROR ',
            'entity_type': 'rack_device', 'issue_code': ' asset_not_found ',
            'rack_id': ' r1 ',
        })
        self.assertEqual(filters['status'], 'all')
        self.assertEqual(filters['severity'], 'error')
        self.assertEqual(filters['entity_type'], 'rack_device')
        self.assertEqual(filters['issue_code'], 'ASSET_NOT_FOUND')
        self.assertEqual(filters['rack_id'], 'r1')

    def test_rejects_unknown_values(self):
        with self.assertRaisesMessage(ValueError, '状态'):
            rack_quality_ops.normalize_filters({'status': 'closed'})
        with self.assertRaisesMessage(ValueError, '级别'):
            rack_quality_ops.normalize_filters({'severity': 'fatal'})
        with self.assertRaisesMessage(ValueError, '对象类型'):
            rack_quality_ops.normalize_filters({'entity_type': 'vlan'})

    def test_note_length_is_bounded(self):
        self.assertEqual(rack_quality_ops.normalize_note('  已修复  '), '已修复')
        with self.assertRaisesMessage(ValueError, '不能超过'):
            rack_quality_ops.normalize_note('x' * 2001)


class RackQualityDescribeTests(SimpleTestCase):
    def test_labels_are_attached_for_each_entity_type(self):
        items = [
            {'entity_type': 'rack', 'entity_id': 'r1', 'issue_code': 'POWER_FIELD_CONFLICT'},
            {'entity_type': 'rack_device', 'entity_id': 'rd1'},
            {'entity_type': 'physical_asset', 'entity_id': 'pa1'},
        ]

        class QueryConn(FakeConn):
            def execute(self, sql, params=()):
                self.calls.append((' '.join(sql.split()), params))
                if 'FROM racks' in sql:
                    return FakeRows([{'id': 'r1', 'name': 'RACK-A'}])
                if 'FROM rack_devices rd LEFT JOIN racks' in sql:
                    if 'rd.asset_id' in sql:
                        return FakeRows([{
                            'asset_id': 'pa1', 'rack_id': 'r2',
                            'rack_name': 'RACK-B',
                        }])
                    return FakeRows([{
                        'id': 'rd1', 'name': 'switch-1', 'rack_id': 'r1',
                        'rack_name': 'RACK-A',
                    }])
                if 'FROM physical_assets pa' in sql:
                    return FakeRows([{'id': 'pa1', 'hostname': 'host-1'}])
                return FakeRows([])

        rack_quality_ops.describe_issues(QueryConn(), items)
        self.assertEqual(items[0]['entity_name'], 'RACK-A')
        self.assertEqual(items[0]['rack_name'], 'RACK-A')
        self.assertEqual(items[1]['entity_name'], 'switch-1')
        self.assertEqual(items[1]['rack_id'], 'r1')
        self.assertEqual(items[2]['entity_name'], 'host-1')
        self.assertEqual(items[2]['rack_id'], 'r2')
        self.assertEqual(items[2]['rack_name'], 'RACK-B')

    def test_empty_items_skip_queries(self):
        conn = FakeConn()
        self.assertEqual(rack_quality_ops.describe_issues(conn, []), [])
        self.assertEqual(conn.calls, [])


class RackQualityViewTests(SimpleTestCase):
    class View(RackQualityViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None, params=None):
        return SimpleNamespace(
            data=data or {}, query_params=params or {},
            headers={}, user=None,
        )

    def test_quality_page_passes_filters_and_summary(self):
        view = self.View()
        conn = FakeConn()
        with mock.patch.object(
            network_views, '_load_rack', return_value={'id': 'r1', 'name': 'R1'},
        ) as load_rack, mock.patch.object(
            type(view), 'call_service',
        ) as call:
            call.side_effect = [
                {'items': [], 'total': 0, 'page': 1, 'page_size': 20},
                {'total': 0, 'open': 0, 'by_code': {}, 'by_severity': {}},
            ]
            payload = _quality_page(
                view, conn,
                self._request(params={'status': 'resolved', 'severity': 'error',
                                      'rack_id': 'r1', 'page_size': '999'}),
            )
        load_rack.assert_called_once_with(view, conn, 'r1')
        self.assertEqual(payload['summary']['total'], 0)
        call.assert_any_call(
            'rack_data_quality_service', 'list_issues', conn,
            rack_id='r1', status='resolved', issue_code='',
            entity_type='', severity='error', page=1, page_size=500,
        )

    def test_quality_page_rejects_bad_status(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '状态'):
            _quality_page(
                view, FakeConn(), self._request(params={'status': 'closed'}),
            )

    def test_resolve_requires_existing_issue(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_data_quality_service.get_issue',
            side_effect=ValueError('nope'),
        ):
            with self.assertRaisesMessage(NotFound, '不存在'):
                view.resolve(self._request(data={'resolution_note': 'x'}), 'q1')

    def test_resolve_writes_event(self):
        view = self.View()
        issue = {
            'id': 'q1', 'issue_code': 'ASSET_NOT_FOUND',
            'entity_type': 'rack_device', 'entity_id': 'rd1', 'status': 'resolved',
        }
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_data_quality_service.get_issue',
            return_value=issue,
        ), mock.patch(
            'netops.engine.services.rack_data_quality_service.resolve_issue',
            return_value=issue,
        ) as resolve, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.resolve(
                self._request(data={'resolution_note': ' 已补录设备 '}), 'q1',
            )
        self.assertEqual(response.data['status'], 'resolved')
        resolve.assert_called_once_with(
            mock.ANY, 'q1', resolved_by='tester',
            resolution_note='已补录设备', commit=True,
        )
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack_quality.resolve',
        )
        self.assertEqual(mirror.call_args.kwargs['metadata']['resolution_note'], '已补录设备')

    def test_resolve_rejects_long_note(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '不能超过'):
            view.resolve(
                self._request(data={'resolution_note': 'x' * 2001}), 'q1',
            )

    def test_audit_all_writes_event(self):
        view = self.View()
        payload = {
            'racks_checked': 3, 'rack_devices_checked': 8,
            'physical_assets_checked': 12, 'issues_detected': 2,
        }
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch(
            'netops.engine.services.rack_data_quality_service.audit_all',
            return_value=payload,
        ) as audit, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.audit(self._request(data={}))
        self.assertEqual(response.data['issues_detected'], 2)
        self.assertIsNone(audit.call_args.kwargs['rack_ids'])
        self.assertTrue(audit.call_args.kwargs['commit'])
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.rack_quality.audit',
        )

    def test_audit_scoped_to_rack_checks_scope(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(FakeConn()),
        ), mock.patch.object(
            network_views, '_load_rack', return_value={'id': 'r1', 'name': 'R1'},
        ), mock.patch(
            'netops.engine.services.rack_data_quality_service.audit_all',
            return_value={'racks_checked': 1, 'issues_detected': 0},
        ) as audit, mock.patch.object(network_views, 'mirror_event'):
            view.audit(self._request(data={'rack_id': 'r1'}))
        self.assertEqual(audit.call_args.kwargs['rack_ids'], ('r1',))

    def test_missing_rack_becomes_404(self):
        view = self.View()
        with mock.patch(
            'netops.engine.services.rack_service.get_rack',
            side_effect=ValueError('Rack not found'),
        ):
            with self.assertRaisesMessage(NotFound, '机架不存在'):
                network_views._load_rack(view, FakeConn(), 'missing')