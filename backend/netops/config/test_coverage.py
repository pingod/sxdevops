"""配置备份设备覆盖的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import coverage
from netops.config.views import ConfigBackupCoverageView


@contextmanager
def _connection(conn):
    yield conn


class FakeCursor:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class CoverageConn:
    """记录语句并返回预设行。"""

    def __init__(self, rows):
        self.rows = list(rows)
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, tuple(params)))
        return FakeCursor(self.rows)


def _device(**overrides):
    row = {
        'id': 'device-1',
        'hostname': 'sw-core-1',
        'ip_address': '192.0.2.10',
        'platform': 'cisco_ios',
        'vendor': 'VendorA',
        'platform_profile_id': None,
        'status': 'online',
        'backup_profile_vendor': None,
        'backup_profile_platform_code': None,
        'backup_profile_parser_platform': None,
        'has_published_backup_action': 0,
        'site_id': 'site-1',
        'site_name': 'Site A',
        'site_code': 'SITE-A',
        'asset_type': 'switch',
        'device_category': 'switch',
        'device_role': 'core',
        'backup_count': 2,
        'latest_backup': '2026-12-02T02:00:00+00:00',
    }
    row.update(overrides)
    return row


def _candidate(*_args, **kwargs):
    return True


def _patch_identity(vendor=('cisco',), platform=('ios',), checker=_candidate):
    return mock.patch.object(
        coverage, 'backup_identity',
        return_value=(tuple(vendor), tuple(platform), checker),
    )


class CoverageFilterTests(SimpleTestCase):
    def test_normalize_filters_trims_and_defaults(self):
        filters = coverage.normalize_filters({'search': '  sw-1  ', 'site_id': None})
        self.assertEqual(filters['search'], 'sw-1')
        self.assertEqual(filters['site_id'], '')
        self.assertEqual(filters['asset_type'], '')
        self.assertEqual(
            set(filters), set(coverage.TEXT_FILTERS),
        )

    def test_normalize_filters_rejects_overlong_text(self):
        with self.assertRaises(ValueError):
            coverage.normalize_filters({'search': 'x' * (coverage.MAX_TEXT_LENGTH + 1)})

    def test_identity_sql_builds_like_params(self):
        with _patch_identity(vendor=('cisco', 'huawei'), platform=('ios',)):
            sql, params = coverage.identity_sql()
        self.assertIn('d.vendor', sql)
        self.assertIn('d.platform', sql)
        self.assertEqual(params, ['cisco%', 'huawei%', 'ios%'])
        self.assertEqual(sql.count('?'), 3)

    def test_where_clause_covers_all_filters(self):
        with _patch_identity(vendor=('cisco',), platform=('ios',)):
            identity, identity_params = coverage.identity_sql()
        filters = coverage.normalize_filters({
            'search': 'SW', 'site_id': 'site-1', 'asset_type': 'switch',
            'device_category': 'switch', 'device_role': 'core',
        })
        sql, values = coverage._where_clause(filters, identity, identity_params)
        self.assertTrue(sql.startswith(' WHERE '))
        self.assertIn(coverage.NON_SERVER_ASSET_SQL, sql)
        self.assertIn('EXISTS (', sql)
        self.assertIn(f'{coverage.SITE_EXPR} = ?', sql)
        self.assertIn('%sw%', values)
        self.assertEqual(values.count('site-1'), 1)
        self.assertEqual(values.count('switch'), 2)
        self.assertIn('core', values)
        self.assertEqual(values[-3:], ['%sw%', '%sw%', '%sw%'])

    def test_where_clause_handles_unassigned_site_without_param(self):
        with _patch_identity():
            identity, identity_params = coverage.identity_sql()
        filters = coverage.normalize_filters({'site_id': 'unassigned'})
        sql, values = coverage._where_clause(filters, identity, identity_params)
        self.assertIn(f"{coverage.SITE_EXPR} = ''", sql)
        self.assertEqual(values, identity_params)


class CoverageBuildTests(SimpleTestCase):
    def _build(self, rows, params=None, page=1, page_size=20, checker=_candidate):
        conn = CoverageConn(rows)
        with _patch_identity(checker=checker):
            payload = coverage.build_coverage(
                conn, params or {}, page=page, page_size=page_size,
            )
        return payload, conn

    def test_payload_projects_public_fields_and_summary(self):
        rows = [
            _device(id='device-1', backup_count=2),
            _device(id='device-2', hostname='sw-2', backup_count=0, latest_backup=None),
        ]
        payload, _conn = self._build(rows)

        self.assertEqual(payload['total'], 2)
        self.assertEqual(payload['summary'], {'total': 2, 'backed': 1, 'unbacked': 1})
        self.assertEqual(set(payload['items'][0]), set(coverage.PUBLIC_FIELDS))
        self.assertNotIn('vendor', payload['items'][0])
        self.assertNotIn('has_published_backup_action', payload['items'][0])

    def test_non_candidate_rows_are_filtered_out(self):
        rows = [
            _device(id='device-1', vendor='VendorA'),
            _device(id='device-2', hostname='srv-1', vendor='Other'),
        ]

        def checker(vendor, *_args, **_kwargs):
            return vendor == 'VendorA'

        payload, _conn = self._build(rows, checker=checker)
        self.assertEqual(payload['total'], 1)
        self.assertEqual([item['id'] for item in payload['items']], ['device-1'])

    def test_candidate_checker_receives_profile_flags(self):
        rows = [_device(has_published_backup_action=1, backup_profile_vendor='VendorB')]
        seen = {}

        def checker(vendor, platform, asset_type, **kwargs):
            seen.update(kwargs)
            seen['vendor'] = vendor
            return True

        self._build(rows, checker=checker)
        self.assertTrue(seen['has_published_profile_action'])
        self.assertEqual(seen['profile_vendor'], 'VendorB')
        self.assertEqual(seen['vendor'], 'VendorA')

    def test_candidate_checker_failure_excludes_row(self):
        def checker(*_args, **_kwargs):
            raise RuntimeError('boom')

        payload, _conn = self._build([_device()], checker=checker)
        self.assertEqual(payload['total'], 0)

    def test_pagination_slices_eligible_rows(self):
        rows = [_device(id=f'device-{i}', hostname=f'sw-{i}') for i in range(5)]
        payload, _conn = self._build(rows, page=2, page_size=2)
        self.assertEqual(payload['total'], 5)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 2)
        self.assertEqual([item['id'] for item in payload['items']], ['device-2', 'device-3'])

    def test_page_size_is_clamped(self):
        payload, _conn = self._build([_device()], page=0, page_size=5000)
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], coverage.MAX_PAGE_SIZE)

    def test_options_group_values_with_counts(self):
        rows = [
            _device(id='device-1', site_id='site-1'),
            _device(id='device-2', site_id='site-1'),
            _device(id='device-3', site_id='site-2', site_name='Site B'),
        ]
        payload, _conn = self._build(rows)
        sites = payload['options']['sites']['items']
        self.assertEqual(sites[0], {'value': 'site-1', 'label': 'Site A', 'count': 2})
        self.assertEqual(payload['options']['sites']['kind'], 'site')
        self.assertEqual(payload['options']['device_roles']['items'][0]['value'], 'core')

    def test_tree_nests_site_type_category_role(self):
        rows = [
            _device(id='device-1'),
            _device(id='device-2', site_id='site-1', device_role='access'),
            _device(id='device-3', site_id='', site_name='未分配站点'),
        ]
        payload, _conn = self._build(rows)
        root = payload['tree'][0]
        self.assertEqual(root['kind'], 'root')
        self.assertEqual(root['count'], 3)
        site_a = next(node for node in root['children'] if node['id'] == 'site:site-1')
        self.assertEqual(site_a['count'], 2)
        asset = site_a['children'][0]
        self.assertEqual(asset['kind'], 'type')
        category = asset['children'][0]
        self.assertEqual(category['kind'], 'category')
        roles = {node['label']: node['count'] for node in category['children']}
        self.assertEqual(roles, {'core': 1, 'access': 1})
        unassigned = next(node for node in root['children'] if node['id'] == 'site:unassigned')
        self.assertEqual(unassigned['branch'], {'site_id': 'unassigned'})

    def test_query_uses_identity_and_group_by(self):
        _payload, conn = self._build([_device()])
        sql, params = conn.statements[0]
        self.assertIn('FROM devices d', sql)
        self.assertIn('GROUP BY', sql)
        self.assertIn('COUNT(cs.id)', sql)
        self.assertEqual(params[:2], ('cisco%', 'ios%'))


class CoverageViewTests(SimpleTestCase):
    def _view(self, params):
        view = ConfigBackupCoverageView()
        view.request = SimpleNamespace(query_params=params)
        return view

    def test_view_requires_config_view_permission(self):
        self.assertEqual(
            ConfigBackupCoverageView.required_permissions, ('netops.config.view',),
        )
        self.assertEqual(ConfigBackupCoverageView.netops_module, 'config')

    def test_view_passes_bounded_params_and_returns_payload(self):
        payload = {'items': [], 'total': 0}
        view = self._view({'page': '3', 'page_size': '50', 'site_id': 'site-1'})
        with mock.patch.object(coverage, 'build_coverage', return_value=payload) as call, \
                mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
            response = view.get(view.request)

        self.assertEqual(response.data, payload)
        kwargs = call.call_args.kwargs
        self.assertEqual(kwargs['page'], 3)
        self.assertEqual(kwargs['page_size'], 50)
        self.assertEqual(call.call_args.args[1].get('site_id'), 'site-1')

    def test_view_rejects_out_of_range_params_before_querying(self):
        for params in ({'page_size': '101'}, {'page': '0'}, {'page': 'abc'}):
            view = self._view(params)
            with mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
                with self.assertRaises(ValidationError):
                    view.get(view.request)

    def test_view_translates_engine_exception(self):
        view = self._view({})
        with mock.patch.object(
            coverage, 'build_coverage', side_effect=ValueError('bad coverage'),
        ), mock.patch('netops.config.views.engine_connection', lambda: _connection(None)):
            with self.assertRaises(ValidationError) as ctx:
                view.get(view.request)
        self.assertIn('bad coverage', str(ctx.exception.detail))

    def test_route_reverses(self):
        self.assertEqual(
            reverse('netops-config-backup-coverage'), '/api/netops/backup-coverage/',
        )
