"""站点 CSV 导入导出与预检逻辑的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import site_io
from netops.network import views as network_views
from netops.network.views import SiteViewSet

CSV_HEADER = '站点名称,城市,联系人,联系邮箱,状态\n'
CSV_ROW = '总部机房,深圳,张三,ops@example.com,active\n'


class SiteIoRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-cmdb-site-export'),
            '/api/netops/cmdb-sites/export/',
        )
        self.assertEqual(
            reverse('netops-cmdb-site-import-template'),
            '/api/netops/cmdb-sites/import-template/',
        )
        self.assertEqual(
            reverse('netops-cmdb-site-import'),
            '/api/netops/cmdb-sites/import/',
        )

    def test_permissions(self):
        permissions = SiteViewSet.rbac_permissions
        self.assertEqual(permissions['export'], 'netops.cmdb.view')
        self.assertEqual(permissions['import_template'], 'netops.cmdb.view')
        self.assertEqual(permissions['import_sites'], 'netops.cmdb.manage')


class SiteImportParseTests(SimpleTestCase):
    def test_minimal_row_is_trimmed(self):
        records, errors = site_io.parse_import(
            '﻿' + CSV_HEADER + '  总部机房  , 深圳 ,,,active\n',
        )
        self.assertEqual(errors, [])
        self.assertEqual(records[0]['row'], 2)
        self.assertEqual(records[0]['site_name'], '总部机房')
        self.assertEqual(records[0]['city'], '深圳')
        self.assertEqual(records[0]['status'], 'active')

    def test_empty_optional_cells_are_omitted(self):
        records, _errors = site_io.parse_import(CSV_HEADER + 'A,,,,,\n')
        self.assertEqual(records[0], {'row': 2, 'site_name': 'A'})

    def test_english_headers_are_accepted(self):
        records, errors = site_io.parse_import(
            'site_name,city\nShenzhen-HQ,深圳\n',
        )
        self.assertEqual(errors, [])
        self.assertEqual(records[0]['site_name'], 'Shenzhen-HQ')
        self.assertEqual(records[0]['city'], '深圳')

    def test_missing_site_name_column_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '缺少必需列'):
            site_io.parse_import('城市\n深圳\n')

    def test_empty_content_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '导入文件为空'):
            site_io.parse_import('   \n')

    def test_blank_lines_are_skipped(self):
        records, errors = site_io.parse_import(
            CSV_HEADER + 'A,,,,,\n,,,,,\nB,,,,,\n',
        )
        self.assertEqual(errors, [])
        self.assertEqual([item['site_name'] for item in records], ['A', 'B'])

    def test_required_and_length_limits(self):
        records, errors = site_io.parse_import(
            CSV_HEADER + f',深圳,,,\n{"站" * 101},,,,\n',
        )
        self.assertEqual(records, [])
        messages = [item['message'] for item in errors]
        self.assertIn('站点名称不能为空。', messages)
        self.assertTrue(any('超过 100 字符' in item for item in messages))

    def test_status_and_email_are_validated(self):
        _records, errors = site_io.parse_import(
            '站点名称,联系邮箱,状态\nA,bad-email,retired\n',
        )
        fields = {item['field'] for item in errors}
        self.assertEqual(fields, {'contact_email', 'status'})

    def test_duplicate_names_in_file_are_rejected(self):
        records, errors = site_io.parse_import(
            CSV_HEADER + '总部机房,,,,active\n总部机房,,,,active\n',
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(errors[-1]['row'], 3)
        self.assertIn('首次出现于第 2 行', errors[-1]['message'])

    def test_duplicate_names_are_case_insensitive(self):
        records, errors = site_io.parse_import(
            'site_name\nHQ\nhq\n',
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(len(errors), 1)

    def test_non_utf8_content_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '编码不是 UTF-8'):
            site_io.parse_import('站点名称\nA\n'.encode('gbk'))

    def test_file_size_is_limited(self):
        with self.assertRaisesMessage(ValueError, 'MB 限制'):
            site_io.parse_import(
                (CSV_HEADER + 'A,,,,,\n').encode('utf-8'), max_bytes=4,
            )

    def test_row_count_is_limited(self):
        content = CSV_HEADER + ''.join(f'S{index},,,,\n' for index in range(3))
        with self.assertRaisesMessage(ValueError, '最多导入 2 行'):
            site_io.parse_import(content, max_rows=2)


class SiteImportConflictTests(SimpleTestCase):
    class Cursor:
        def __init__(self, rows):
            self.rows = rows

        def fetchall(self):
            return self.rows

    class Conn:
        def __init__(self, rows):
            self.rows = rows

        def execute(self, _sql):
            return SiteImportConflictTests.Cursor(self.rows)

    def test_load_existing_names_indexes_by_tenant(self):
        existing = site_io.load_existing_names(self.Conn([
            {'tenant_id': 'tenant-default', 'site_name': '总部机房'},
            {'tenant_id': 'tenant-a', 'site_name': '分支机房'},
            {'tenant_id': 'tenant-default', 'site_name': ''},
        ]))
        self.assertEqual(existing['tenant-default'], {'总部机房'})
        self.assertEqual(existing['tenant-a'], {'分支机房'})

    def test_conflicts_are_removed_before_write(self):
        records = [
            {'row': 2, 'site_name': '总部机房'},
            {'row': 3, 'site_name': '新机房'},
        ]
        kept, errors = site_io.merge_conflicts(
            records, [], {'tenant-default': {'总部机房'}},
        )
        self.assertEqual([item['site_name'] for item in kept], ['新机房'])
        self.assertEqual(errors[0]['row'], 2)
        self.assertIn('已存在', errors[0]['message'])

    def test_same_name_in_another_tenant_is_allowed(self):
        records = [{'row': 2, 'site_name': '总部机房', 'tenant_id': 'tenant-a'}]
        kept, errors = site_io.merge_conflicts(
            records, [], {'tenant-default': {'总部机房'}},
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(errors, [])


class SiteExportContentTests(SimpleTestCase):
    def test_export_uses_template_columns(self):
        content = site_io.export_csv([
            {'site_code': 'SITE-1', 'site_name': '总部机房', 'city': '深圳',
             'status': 'active', 'created_at': '2026-01-01'},
        ])
        self.assertTrue(content.startswith('站点编码,站点名称,国家'))
        self.assertIn('SITE-1,总部机房', content)
        self.assertIn('active', content)

    def test_export_escapes_commas(self):
        content = site_io.export_csv([
            {'site_name': 'A,B', 'address': '路 1 号'},
        ])
        self.assertIn('"A,B"', content)

    def test_template_round_trips(self):
        records, errors = site_io.parse_import(site_io.template_csv())
        self.assertEqual(errors, [])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['site_name'], '示例站点')
        self.assertEqual(records[0]['status'], 'active')


class SiteImportViewTests(SimpleTestCase):
    class View(SiteViewSet):
        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Operator'}

    def _request(self, *, data=None, files=None, query=None):
        return SimpleNamespace(
            data=data or {},
            FILES=files or {},
            query_params=query or {},
        )

    def _connection(self, conn):
        from contextlib import contextmanager

        @contextmanager
        def _open():
            yield conn

        return _open

    def test_export_returns_bom_csv(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection',
            self._connection(SimpleNamespace()),
        ), mock.patch.object(
            view, 'call_service',
            return_value=[{'site_code': 'SITE-1', 'site_name': '总部机房'}],
        ):
            response = view.export(self._request(query={'q': '总部'}))
        self.assertEqual(response.status_code, 200)
        self.assertIn('attachment; filename="sites_export.csv"',
                      response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        self.assertIn('总部机房'.encode('utf-8'), response.content)

    def test_template_returns_sample_row(self):
        view = self.View()
        response = view.import_template(self._request())
        self.assertTrue(response.content.startswith(b'\xef\xbb\xbf'))
        self.assertIn('示例站点'.encode('utf-8'), response.content)

    def test_import_requires_content(self):
        view = self.View()
        with self.assertRaisesMessage(ValidationError, '请上传 CSV'):
            view.import_sites(self._request())

    def test_import_preflight_errors_do_not_write(self):
        view = self.View()
        content = CSV_HEADER + '总部机房,,,,active\n'
        with mock.patch.object(
            network_views, 'engine_connection',
            self._connection(SimpleNamespace()),
        ), mock.patch.object(
            site_io, 'load_existing_names',
            return_value={'tenant-default': {'总部机房'}},
        ), mock.patch.object(view, 'call_service') as create:
            response = view.import_sites(self._request(
                data={'content': content},
            ))
        create.assert_not_called()
        self.assertEqual(response.data['imported'], 0)
        self.assertEqual(response.data['failed'], 1)

    def test_dry_run_does_not_write(self):
        view = self.View()
        with mock.patch.object(
            network_views, 'engine_connection',
            self._connection(SimpleNamespace()),
        ), mock.patch.object(
            site_io, 'load_existing_names', return_value={},
        ), mock.patch.object(view, 'call_service') as create:
            response = view.import_sites(self._request(
                data={'content': CSV_HEADER + CSV_ROW, 'dry_run': 'true'},
            ))
        create.assert_not_called()
        self.assertTrue(response.data['dry_run'])
        self.assertEqual(response.data['total'], 1)

    def test_import_creates_sites_and_mirrors_event(self):
        view = self.View()
        upload = SimpleUploadedFile(
            'sites.csv', (CSV_HEADER + CSV_ROW).encode('utf-8'),
            content_type='text/csv',
        )
        created = {'id': 'site-1', 'site_name': '总部机房'}
        with mock.patch.object(
            network_views, 'engine_connection',
            self._connection(SimpleNamespace()),
        ), mock.patch.object(
            site_io, 'load_existing_names', return_value={},
        ), mock.patch.object(
            view, 'call_service', return_value=created,
        ) as create, mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.import_sites(self._request(
                data={}, files={'file': upload},
            ))
        self.assertEqual(response.data['imported'], 1)
        self.assertEqual(response.data['failed'], 0)
        self.assertEqual(response.data['items'][0]['id'], 'site-1')
        create.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.cmdb.site.import',
        )

    def test_row_failure_is_isolated(self):
        view = self.View()
        content = CSV_HEADER + 'A,,,,active\nB,,,,active\n'
        with mock.patch.object(
            network_views, 'engine_connection',
            self._connection(SimpleNamespace()),
        ), mock.patch.object(
            site_io, 'load_existing_names', return_value={},
        ), mock.patch.object(
            view, 'call_service',
            side_effect=[{'id': 'site-a', 'site_name': 'A'},
                         ValidationError('写入失败')],
        ), mock.patch.object(network_views, 'mirror_event') as mirror:
            response = view.import_sites(self._request(data={'content': content}))
        self.assertEqual(mirror.call_args.kwargs['metadata']['failed'], 1)
        self.assertEqual(response.data['imported'], 1)
        self.assertEqual(response.data['failed'], 1)
        self.assertEqual(response.data['errors'][0]['row'], 3)
        self.assertIn('写入失败', response.data['errors'][0]['message'])