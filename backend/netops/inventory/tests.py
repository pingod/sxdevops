"""Wave 1 凭据/设备接口的单元测试（不访问 nexora 数据库）。"""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from netops.inventory.urls import router
from netops.inventory.views import (
    CREDENTIAL_FIELDS,
    DEVICE_ORDERING,
    DEVICE_WRITE_FIELDS,
    _device_payload,
    _payload_fields,
)


class InventoryRouterTests(SimpleTestCase):
    def test_wave1_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes, {'credentials', 'devices', 'stack-members', 'tags'},
        )


class PayloadWhitelistTests(SimpleTestCase):
    def test_credential_payload_drops_unknown_fields(self):
        fields = _payload_fields(
            {'credential_name': 'core', 'password': 'x', 'is_admin': True},
            CREDENTIAL_FIELDS,
        )
        self.assertEqual(fields, {'credential_name': 'core', 'password': 'x'})

    def test_device_payload_drops_unknown_fields(self):
        fields = _payload_fields(
            {'hostname': 'sw1', 'ip_address': '10.0.0.1', 'current_config': 'secret'},
            DEVICE_WRITE_FIELDS,
        )
        self.assertEqual(fields, {'hostname': 'sw1', 'ip_address': '10.0.0.1'})

    def test_device_ordering_is_whitelisted(self):
        self.assertIn('hostname', DEVICE_ORDERING)
        self.assertNotIn('current_config', DEVICE_ORDERING)


class DevicePayloadTests(SimpleTestCase):
    def _device(self, **overrides):
        values = {
            'id': 'dev-1', 'hostname': 'sw1', 'ip_address': '10.0.0.1',
            'platform': 'cisco_ios', 'platform_profile_id': '', 'vendor': 'cisco', 'model': 'C9300',
            'sn': 'SN1', 'serial_number': '', 'status': 'online', 'role': 'core',
            'site': 'A', 'site_id': '', 'rack_id': '', 'device_type_id': '',
            'device_category': 'network', 'function': '', 'zone': 'Unknown',
            'lifecycle_status': 'production', 'criticality': 'P1',
            'management_port': 22, 'snmp_port': 161,
            'credential_id': 'cred-1', 'admin_credential_id': '',
            'snmp_credential_id': '', 'monitoring_enabled': 1,
            'config_backup_enabled': 1, 'last_discovered': '',
            'source_type': 'manual', 'onboarding_status': 'active',
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def test_device_payload_exposes_credential_reference_not_secret(self):
        payload = _device_payload(self._device())
        self.assertEqual(payload['credential_id'], 'cred-1')
        self.assertNotIn('password', payload)
        self.assertNotIn('current_config', payload)
        self.assertTrue(payload['monitoring_enabled'])
        self.assertEqual(payload['platform_profile_id'], '')

    def test_device_payload_normalizes_flags_to_boolean(self):
        payload = _device_payload(self._device(monitoring_enabled=0))
        self.assertFalse(payload['monitoring_enabled'])
        self.assertTrue(payload['config_backup_enabled'])

class DeviceImportTemplateTests(SimpleTestCase):
    def test_template_has_machine_headers_and_example_row(self):
        from netops.inventory.device_tools import CSV_COLUMNS, template_csv

        lines = template_csv().strip().splitlines()
        self.assertEqual(lines[0].split(','), list(CSV_COLUMNS))
        self.assertIn('hostname', lines[0])
        self.assertEqual(len(lines), 2)


class DeviceImportParseTests(SimpleTestCase):
    def _csv(self, rows, header='hostname,ip_address,platform,management_port'):
        return '\n'.join([header, *rows])

    def test_parses_valid_rows_and_defaults_ports(self):
        from netops.inventory.device_tools import parse_device_import

        records, errors = parse_device_import(self._csv([
            'sw1,192.0.2.10,cisco_ios,',
            'sw2,192.0.2.11,huawei_vrp,2222',
        ]))
        self.assertEqual(errors, [])
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]['management_port'], 22)
        self.assertEqual(records[0]['snmp_port'], 161)
        self.assertEqual(records[1]['management_port'], 2222)
        self.assertEqual(records[1]['status'], 'pending')

    def test_accepts_utf8_bom(self):
        from netops.inventory.device_tools import parse_device_import

        records, errors = parse_device_import(
            ('\ufeff' + self._csv(['sw1,192.0.2.10,cisco_ios,'])).encode('utf-8')
        )
        self.assertEqual(errors, [])
        self.assertEqual(records[0]['hostname'], 'sw1')

    def test_missing_required_column_is_rejected(self):
        from netops.inventory.device_tools import parse_device_import

        with self.assertRaisesMessage(ValueError, '缺少必需列'):
            parse_device_import('hostname,platform\nsw1,cisco_ios')

    def test_reports_invalid_row_fields(self):
        from netops.inventory.device_tools import parse_device_import

        records, errors = parse_device_import(self._csv([
            ',192.0.2.10,cisco_ios,',
            'sw2,not-an-ip,cisco_ios,',
            'sw3,192.0.2.12,cisco_ios,70000',
        ]))
        self.assertEqual(records, [])
        fields = {error['field'] for error in errors}
        self.assertIn('hostname', fields)
        self.assertIn('ip_address', fields)
        self.assertIn('management_port', fields)

    def test_reports_duplicates_inside_file(self):
        from netops.inventory.device_tools import parse_device_import

        records, errors = parse_device_import(self._csv([
            'sw1,192.0.2.10,cisco_ios,',
            'SW1,192.0.2.11,cisco_ios,',
            'sw2,192.0.2.10,cisco_ios,',
        ]))
        self.assertEqual(len(records), 1)
        messages = ' '.join(error['message'] for error in errors)
        self.assertIn('主机名重复', messages)
        self.assertIn('管理 IP 重复', messages)

    def test_rejects_non_utf8_content(self):
        from netops.inventory.device_tools import parse_device_import

        with self.assertRaisesMessage(ValueError, 'UTF-8'):
            parse_device_import('主机名,管理IP\n交换机,192.0.2.1'.encode('gbk'))


class DeviceImportPlanTests(SimpleTestCase):
    def _record(self, row=2, hostname='sw1', ip='192.0.2.10'):
        return {'row': row, 'hostname': hostname, 'ip_address': ip}

    def test_skip_marks_existing_devices(self):
        from netops.inventory.device_tools import plan_import

        actions, errors = plan_import(
            [self._record()], {'sw1': 'dev-1'}, {'192.0.2.10': 'dev-1'},
        )
        self.assertEqual(errors, [])
        self.assertEqual(actions[0]['action'], 'skip')
        self.assertEqual(actions[0]['device_id'], 'dev-1')

    def test_update_is_opt_in(self):
        from netops.inventory.device_tools import plan_import

        actions, _ = plan_import(
            [self._record()], {'sw1': 'dev-1'}, {'192.0.2.10': 'dev-1'},
            on_duplicate='update',
        )
        self.assertEqual(actions[0]['action'], 'update')

    def test_new_devices_are_created(self):
        from netops.inventory.device_tools import plan_import

        actions, errors = plan_import([self._record()], {}, {})
        self.assertEqual(errors, [])
        self.assertEqual(actions[0]['action'], 'create')

    def test_conflicting_hostname_and_ip_reports_error(self):
        from netops.inventory.device_tools import plan_import

        actions, errors = plan_import(
            [self._record()], {'sw1': 'dev-1'}, {'192.0.2.10': 'dev-2'},
        )
        self.assertEqual(actions, [])
        self.assertIn('分别命中不同记录', errors[0]['message'])

    def test_invalid_duplicate_strategy_is_rejected(self):
        from netops.inventory.device_tools import plan_import

        with self.assertRaisesMessage(ValueError, 'on_duplicate'):
            plan_import([self._record()], {}, {}, on_duplicate='merge')


class ConnectivityResultTests(SimpleTestCase):
    def _device(self):
        return {'id': 'dev-1', 'hostname': 'sw1', 'ip_address': '192.0.2.10'}

    def test_quick_success_requires_icmp_and_tcp(self):
        from netops.inventory.device_tools import _stage, build_probe_result

        result = build_probe_result(self._device(), 'quick', [
            _stage('icmp', 'ICMP', True, 'ok', 1.0),
            _stage('tcp', 'TCP/22', True, 'ok', 2.0),
        ])
        self.assertTrue(result['success'])
        self.assertIn('通过', result['message'])

    def test_quick_failure_reports_failed_stage(self):
        from netops.inventory.device_tools import _stage, build_probe_result

        result = build_probe_result(self._device(), 'quick', [
            _stage('icmp', 'ICMP', False, '过滤'),
            _stage('tcp', 'TCP/22', False, '不可达'),
        ])
        self.assertFalse(result['success'])
        self.assertIn('TCP/22', result['message'])

    def test_deep_failure_when_ssh_fails(self):
        from netops.inventory.device_tools import _stage, build_probe_result

        result = build_probe_result(self._device(), 'deep', [
            _stage('icmp', 'ICMP', True, 'ok'),
            _stage('tcp', 'TCP/22', True, 'ok'),
            _stage('ssh', 'SSH 登录', False, '认证失败'),
        ])
        self.assertFalse(result['success'])
        self.assertIn('SSH 登录', result['message'])

    def test_snmp_mode_only_requires_snmp_stage(self):
        from netops.inventory.device_tools import _stage, build_probe_result

        result = build_probe_result(self._device(), 'snmp', [
            _stage('snmp', 'SNMP 查询', True, 'sysName = sw1'),
        ])
        self.assertTrue(result['success'])

    def test_missing_optional_icmp_stage_is_ignored(self):
        from netops.inventory.device_tools import _stage, build_probe_result

        result = build_probe_result(self._device(), 'quick', [
            None,
            _stage('tcp', 'TCP/22', True, 'ok'),
        ])
        self.assertTrue(result['success'])
        self.assertEqual(len(result['stages']), 1)


class _RotationCursor:
    def __init__(self, rows):
        if isinstance(rows, dict):
            self.one = rows
            self.rows = [rows]
        else:
            self.one = rows[0] if rows else None
            self.rows = rows

    def fetchone(self):
        return self.one

    def fetchall(self):
        return list(self.rows)


class _RotationConnection:
    def __init__(self, responses):
        self.responses = list(responses)

    def execute(self, sql, params=()):
        return _RotationCursor(self.responses.pop(0))


class RotationHistoryTests(SimpleTestCase):
    def test_list_jobs_adds_target_counts(self):
        from netops.inventory.rotation import list_rotation_jobs

        conn = _RotationConnection([
            {'cnt': 1},
            [{'job_id': 'job-1', 'credential_id': 'cred-1', 'actor_username': 'admin',
              'status': 'succeeded', 'central_commit_status': 'committed',
              'created_at': '2026-01-01', 'updated_at': '2026-01-01',
              'central_committed_at': '2026-01-01'}],
            {'total': 2, 'succeeded': 2, 'failed': 0},
        ])
        payload = list_rotation_jobs(conn, 'cred-1', page=1, page_size=20)
        self.assertEqual(payload['total'], 1)
        job = payload['items'][0]
        self.assertEqual(job['target_count'], 2)
        self.assertEqual(job['succeeded_count'], 2)
        self.assertEqual(job['failed_count'], 0)

    def test_job_detail_exposes_target_status_without_secrets(self):
        from netops.inventory.rotation import get_rotation_job

        conn = _RotationConnection([
            {'job_id': 'job-1', 'credential_id': 'cred-1', 'actor_username': 'admin',
             'status': 'failed', 'central_commit_status': 'unchanged',
             'created_at': '2026-01-01', 'updated_at': '2026-01-01',
             'central_committed_at': ''},
            [{'device_id': 'dev-1', 'role': 'normal', 'target_username': 'ops',
              'device_snapshot_json': '{}', 'hostname': 'sw1', 'ip_address': '192.0.2.10',
              'status': 'failed', 'attempt_count': 1, 'error_message': 'auth failed',
              'started_at': '2026-01-01', 'finished_at': '2026-01-01'}],
        ])
        job = get_rotation_job(conn, 'cred-1', 'job-1')
        self.assertEqual(job['failed_count'], 1)
        self.assertEqual(job['targets'][0]['hostname'], 'sw1')
        self.assertNotIn('old_target_password', job['targets'][0])
        self.assertNotIn('new_password', job)

    def test_unknown_job_raises_lookup_error(self):
        from netops.inventory.rotation import get_rotation_job

        with self.assertRaises(LookupError):
            get_rotation_job(_RotationConnection([None]), 'cred-1', 'missing')


class RotationScheduleTests(SimpleTestCase):
    def _now(self, hour, minute):
        from datetime import datetime
        from zoneinfo import ZoneInfo

        return datetime(2026, 12, 1, hour, minute, tzinfo=ZoneInfo('Asia/Shanghai'))

    def test_policy_due_matches_schedule(self):
        from netops.inventory.rotation import policy_due

        policy = {'auto_rotate_enabled': True, 'schedule_hour': 2, 'schedule_minute': 30}
        self.assertTrue(policy_due(self._now(2, 30), policy))
        self.assertFalse(policy_due(self._now(2, 31), policy))
        self.assertFalse(policy_due(self._now(2, 30), {**policy, 'auto_rotate_enabled': False}))

    def test_scheduled_rotation_runs_once_per_day(self):
        from unittest.mock import patch

        from netops.inventory import rotation

        rotation.reset_schedule_guard()
        policy = {'auto_rotate_enabled': True, 'schedule_hour': 2, 'schedule_minute': 30}
        with patch('netops.engine.services.password_rotation_service.get_rotation_policy',
                   return_value=policy), \
             patch('netops.engine.services.password_rotation_service.run_rotation_sweep',
                   return_value={'rotated': 1}) as sweep:
            first = rotation.run_scheduled_rotation(self._now(2, 30))
            second = rotation.run_scheduled_rotation(self._now(2, 30))
        self.assertFalse(first['skipped'])
        self.assertEqual(first['rotated'], 1)
        self.assertTrue(second['skipped'])
        self.assertEqual(sweep.call_count, 1)

    def test_scheduled_rotation_skips_when_policy_disabled(self):
        from unittest.mock import patch

        from netops.inventory import rotation

        rotation.reset_schedule_guard()
        with patch('netops.engine.services.password_rotation_service.get_rotation_policy',
                   return_value={'auto_rotate_enabled': False}), \
             patch('netops.engine.services.password_rotation_service.run_rotation_sweep') as sweep:
            result = rotation.run_scheduled_rotation(self._now(2, 30))
        self.assertTrue(result['skipped'])
        self.assertFalse(sweep.called)



class RotationRecoveryTests(SimpleTestCase):
    class _Conn:
        def __init__(self, rows):
            self.rows = rows
            self.statements = []
            self.commits = 0

        def execute(self, sql, params=()):
            self.statements.append((' '.join(sql.split()), params))
            if 'FROM credential_password_sync_jobs' in sql and 'SELECT job_id, credential_id' in sql:
                return _RotationCursor(self.rows)
            return _RotationCursor([])

        def commit(self):
            self.commits += 1

    def _now(self):
        from datetime import datetime, timezone

        return datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    def test_queued_job_is_redispatched_and_running_job_needs_manual_check(self):
        from unittest.mock import patch

        from netops.inventory import rotation

        conn = self._Conn([
            {'job_id': 'job-queued', 'credential_id': 'cred-1', 'status': 'queued',
             'created_at': '2026-12-01T10:00:00+00:00',
             'updated_at': '2026-12-01T10:00:00+00:00'},
            {'job_id': 'job-running', 'credential_id': 'cred-2', 'status': 'running',
             'created_at': '2026-12-01T08:00:00+00:00',
             'updated_at': '2026-12-01T08:00:00+00:00'},
            {'job_id': 'job-fresh', 'credential_id': 'cred-3', 'status': 'running',
             'created_at': '2026-12-01T11:59:00+00:00',
             'updated_at': '2026-12-01T11:59:00+00:00'},
        ])
        with patch.object(rotation, 'start_rotation_job') as dispatch:
            result = rotation.recover_stale_rotation_jobs(conn, now=self._now())

        self.assertEqual(result, {'resumed': 1, 'manual_intervention': 1})
        dispatch.assert_called_once_with('job-queued')
        sqls = [item[0] for item in conn.statements]
        self.assertEqual(sqls[0].split()[0], 'SELECT')
        self.assertTrue(any(sql.startswith('UPDATE credential_password_sync_jobs SET updated_at') for sql in sqls))
        self.assertTrue(any("status = 'manual_intervention'" in sql for sql in sqls))
        self.assertTrue(any(sql.startswith('UPDATE job_targets') for sql in sqls))
        self.assertTrue(any(sql.startswith('DELETE FROM credential_password_sync_locks') for sql in sqls))
        self.assertTrue(all('job-fresh' not in str(item[1]) for item in conn.statements))
        self.assertEqual(conn.commits, 1)

    def test_recovery_is_noop_when_nothing_is_stale(self):
        from unittest.mock import patch

        from netops.inventory import rotation

        conn = self._Conn([
            {'job_id': 'job-fresh', 'credential_id': 'cred-1', 'status': 'queued',
             'created_at': '2026-12-01T11:59:00+00:00',
             'updated_at': '2026-12-01T11:59:00+00:00'},
        ])
        with patch.object(rotation, 'start_rotation_job') as dispatch:
            result = rotation.recover_stale_rotation_jobs(conn, now=self._now())
        self.assertEqual(result, {'resumed': 0, 'manual_intervention': 0})
        dispatch.assert_not_called()
        self.assertEqual(conn.commits, 0)


class RotationPasswordValidationTests(SimpleTestCase):
    def test_rejects_short_or_long_passwords(self):
        from rest_framework.exceptions import ValidationError

        from netops.inventory.views import _validate_rotation_password

        with self.assertRaises(ValidationError):
            _validate_rotation_password('short')
        with self.assertRaises(ValidationError):
            _validate_rotation_password('x' * 129)
        self.assertEqual(_validate_rotation_password('long-enough'), 'long-enough')


class DeviceImportExcelTests(SimpleTestCase):
    def _xlsx(self, rows, header=None):
        from io import BytesIO

        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(header or ['hostname', 'ip_address', 'platform', 'management_port'])
        for row in rows:
            sheet.append(row)
        buffer = BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()

    def test_excel_template_has_headers_and_example(self):
        from io import BytesIO

        from openpyxl import load_workbook

        from netops.inventory.device_tools import CSV_COLUMNS, template_xlsx

        workbook = load_workbook(BytesIO(template_xlsx()))
        sheet = workbook.active
        self.assertEqual([cell.value for cell in sheet[1]], list(CSV_COLUMNS))
        self.assertEqual(sheet.max_row, 2)
        self.assertEqual(sheet['A2'].value, 'sw-core-01')

    def test_parses_excel_rows_and_numeric_ports(self):
        from netops.inventory.device_tools import parse_device_import_file

        records, errors = parse_device_import_file(self._xlsx([
            ['sw1', '192.0.2.10', 'cisco_ios', 22],
            ['sw2', 'not-an-ip', 'huawei_vrp', 2222],
        ]), 'devices.xlsx')
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['management_port'], 22)
        self.assertEqual(records[0]['snmp_port'], 161)
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]['row'], 3)
        self.assertEqual(errors[0]['field'], 'ip_address')

    def test_detects_xlsx_by_magic_without_filename(self):
        from netops.inventory.device_tools import parse_device_import_file

        records, errors = parse_device_import_file(
            self._xlsx([['sw1', '192.0.2.10', 'cisco_ios', '']]),
        )
        self.assertEqual(errors, [])
        self.assertEqual(records[0]['hostname'], 'sw1')

    def test_excel_missing_required_column_is_rejected(self):
        from netops.inventory.device_tools import parse_device_import_file

        with self.assertRaisesMessage(ValueError, '缺少必需列'):
            parse_device_import_file(
                self._xlsx([['sw1']], header=['hostname']), 'devices.xlsx',
            )

    def test_invalid_excel_is_rejected(self):
        from netops.inventory.device_tools import parse_device_import_file

        with self.assertRaisesMessage(ValueError, 'Excel 文件无法解析'):
            parse_device_import_file(b'PK\x03\x04broken', 'devices.xlsx')


class _JobCursor:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _JobConn:
    def __init__(self, rows=None):
        self.rows = [dict(row) for row in (rows or [])]
        self.commits = 0
        self.writes = []

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        self.writes.append((text, params))
        if text.startswith('SELECT') and 'FROM netops_device_import_jobs' in text:
            if 'WHERE id = ?' in text:
                return _JobCursor([row for row in self.rows if row['id'] == params[0]])
            return _JobCursor(sorted(self.rows, key=lambda row: row['created_at'], reverse=True))
        if text.startswith('INSERT INTO netops_device_import_jobs'):
            job_id, filename, on_duplicate, dry_run, username, created_at = params
            self.rows.append({
                'id': job_id, 'status': 'queued', 'filename': filename,
                'total': 0, 'created_count': 0, 'updated_count': 0,
                'skipped_count': 0, 'failed_count': 0,
                'on_duplicate': on_duplicate, 'dry_run': dry_run,
                'errors_json': '[]', 'items_json': '[]',
                'created_by': username, 'created_at': created_at,
                'started_at': None, 'finished_at': None, 'message': '',
            })
        elif text.startswith("UPDATE netops_device_import_jobs SET status = 'running'"):
            self._update(params[1], status='running', started_at=params[0])
        elif text.startswith("UPDATE netops_device_import_jobs SET status = 'failed'"):
            self._update(params[2], status='failed', message=params[0], finished_at=params[1])
        elif text.startswith('UPDATE netops_device_import_jobs'):
            (status, total, created, updated, skipped, failed, errors_json,
             items_json, message, finished_at, job_id) = params
            self._update(
                job_id, status=status, total=total, created_count=created,
                updated_count=updated, skipped_count=skipped, failed_count=failed,
                errors_json=errors_json, items_json=items_json, message=message,
                finished_at=finished_at,
            )
        return _JobCursor([])

    def _update(self, job_id, **fields):
        for row in self.rows:
            if row['id'] == job_id:
                row.update(fields)

    def commit(self):
        self.commits += 1


class DeviceImportJobTests(SimpleTestCase):
    def test_create_job_queues_and_starts_background_thread(self):
        from netops.inventory import import_jobs

        conn = _JobConn()
        started = []

        class FakeThread:
            def __init__(self, target=None, args=(), **_kwargs):
                self.target = target
                self.args = args

            def start(self):
                started.append((self.target, self.args))

        with patch.object(import_jobs.threading, 'Thread', FakeThread):
            job = import_jobs.create_import_job(
                b'hostname,ip_address\nsw1,192.0.2.10\n', 'devices.csv',
                on_duplicate='update', dry_run=True, user={'username': 'admin'}, conn=conn,
            )
        self.assertEqual(job['status'], 'queued')
        self.assertEqual(job['created_by'], 'admin')
        self.assertTrue(job['dry_run'])
        self.assertEqual(conn.commits, 1)
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0][0], import_jobs.run_import_job)
        self.assertEqual(started[0][1][0], job['id'])

    def test_recovery_marks_stale_jobs_failed(self):
        from datetime import datetime, timedelta, timezone

        from netops.inventory import import_jobs

        now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
        conn = _JobConn([
            {
                'id': 'old-queued', 'status': 'queued',
                'created_at': (now - timedelta(seconds=900)).isoformat(),
                'started_at': None,
            },
            {
                'id': 'old-running', 'status': 'running',
                'created_at': (now - timedelta(hours=2)).isoformat(),
                'started_at': (now - timedelta(hours=1)).isoformat(),
            },
            {
                'id': 'fresh', 'status': 'queued',
                'created_at': (now - timedelta(seconds=30)).isoformat(),
                'started_at': None,
            },
        ])
        recovered = import_jobs.recover_stale_import_jobs(conn, now=now)
        self.assertEqual(recovered, 2)
        status_by_id = {row['id']: row['status'] for row in conn.rows}
        self.assertEqual(status_by_id['old-queued'], 'failed')
        self.assertEqual(status_by_id['old-running'], 'failed')
        self.assertEqual(status_by_id['fresh'], 'queued')
        self.assertEqual(conn.commits, 1)

    def test_import_job_permissions(self):
        from netops.inventory.views import DeviceViewSet

        self.assertEqual(
            DeviceViewSet.rbac_permissions['import_jobs'], 'netops.device.view',
        )
        self.assertEqual(
            DeviceViewSet.rbac_permissions['import_devices'], 'netops.device.manage',
        )

    def test_parser_accepts_larger_row_limit_for_jobs(self):
        from netops.inventory.device_tools import parse_device_import

        rows = ['hostname,ip_address'] + [
            f'sw{index},192.0.2.{index}' for index in range(1, 5)
        ]
        records, errors = parse_device_import('\n'.join(rows), max_rows=10)
        self.assertEqual(len(records), 4)
        self.assertEqual(errors, [])
        records, errors = parse_device_import('\n'.join(rows), max_rows=2)
        self.assertEqual(len(records), 2)
        self.assertIn('单次最多导入 2 行', errors[-1]['message'])


class CredentialPermissionMapTests(SimpleTestCase):
    def test_rotations_action_is_mapped(self):
        from netops.inventory.views import CredentialViewSet
        self.assertEqual(
            CredentialViewSet.rbac_permissions.get('rotations'),
            'netops.credential.view',
        )
        self.assertEqual(
            CredentialViewSet.required_permissions,
            ('netops.credential.view',),
        )
