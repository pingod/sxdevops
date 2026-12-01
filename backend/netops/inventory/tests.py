"""Wave 1 凭据/设备接口的单元测试（不访问 nexora 数据库）。"""
from types import SimpleNamespace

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
        self.assertEqual(prefixes, {'credentials', 'devices', 'tags'})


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
            ('﻿' + self._csv(['sw1,192.0.2.10,cisco_ios,'])).encode('utf-8')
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
