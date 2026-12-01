"""配置合规接口与引擎审计行为的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import compliance_views
from netops.config.compliance_views import ComplianceViewSet
from netops.config.urls import router
from netops.engine.services import compliance_service

RULE = {
    'id': 'TIME-001',
    'name': 'NTP Configured',
    'description': 'Devices must synchronize time.',
    'category': 'Logging and Time',
    'severity': 'medium',
    'platforms': ['*'],
    'logic': {'type': 'config_present_any', 'patterns': ['ntp server']},
    'remediation': 'Configure NTP.',
    'reference': 'Standard',
}


class FakeRows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class FakeConn:
    def __init__(self, devices, findings, snapshots=None):
        self.devices = devices
        self.findings = findings
        self.snapshots = snapshots or {}
        self.updates = []
        self.inserts = []
        self.commits = 0
        self.closed = False

    def execute(self, sql, params=()):
        text = ' '.join(sql.split())
        if text.startswith('SELECT') and 'FROM devices' in text:
            return FakeRows(self.devices)
        if text.startswith('SELECT') and 'FROM config_snapshots' in text:
            return FakeRows([
                {'device_id': key, 'count': value}
                for key, value in self.snapshots.items()
            ])
        if text.startswith('SELECT') and 'FROM compliance_findings' in text:
            return FakeRows(self.findings)
        if text.startswith('UPDATE compliance_findings'):
            self.updates.append((text, params))
            return SimpleNamespace(rowcount=1)
        if text.startswith('INSERT INTO compliance_findings'):
            self.inserts.append(params)
            return SimpleNamespace(rowcount=1)
        if text.startswith('INSERT INTO compliance_runs'):
            return SimpleNamespace(rowcount=1)
        if text.startswith('UPDATE compliance_runs'):
            return SimpleNamespace(rowcount=1)
        if text.startswith('UPDATE devices'):
            return SimpleNamespace(rowcount=1)
        raise AssertionError(f'未预期的 SQL: {text}')

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


class ComplianceRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        prefixes = {prefix for prefix, _view, _base in router.registry}
        self.assertIn('compliance', prefixes)
        self.assertEqual(
            reverse('netops-compliance-overview'),
            '/api/netops/compliance/overview/',
        )
        self.assertEqual(
            reverse('netops-compliance-rules'),
            '/api/netops/compliance/rules/',
        )
        self.assertEqual(
            reverse('netops-compliance-findings'),
            '/api/netops/compliance/findings/',
        )
        self.assertEqual(
            reverse('netops-compliance-run'),
            '/api/netops/compliance/run/',
        )

    def test_permissions_map_to_config_scope(self):
        self.assertEqual(ComplianceViewSet.netops_module, 'config')
        self.assertEqual(
            ComplianceViewSet.rbac_permissions['overview'],
            'netops.config.view',
        )
        self.assertEqual(
            ComplianceViewSet.rbac_permissions['update_finding'],
            'netops.config.manage',
        )
        self.assertEqual(
            ComplianceViewSet.rbac_permissions['run'],
            'netops.config.manage',
        )


class ComplianceViewTests(SimpleTestCase):
    class View(ComplianceViewSet):
        def __init__(self):
            super().__init__()
            self.request = SimpleNamespace(data={})

        def netops_user(self):
            return {'id': 'u1', 'username': 'tester', 'role': 'Administrator'}

        def get_pagination(self, default_page_size=20, max_page_size=200):
            return SimpleNamespace(
                page=2,
                page_size=10,
                envelope=lambda items, total: {
                    'items': list(items or []),
                    'total': int(total or 0),
                    'page': 2,
                    'page_size': 10,
                },
            )

    def test_put_finding_requires_manage_permission(self):
        view = ComplianceViewSet()
        view.action = 'finding'
        view.request = SimpleNamespace(method='PUT')
        with mock.patch.object(compliance_views, 'IsAuthenticated') as auth, \
                mock.patch.object(
                    compliance_views, 'build_rbac_permission',
                ) as build:
            view.get_permissions()
        auth.assert_called_once()
        build.assert_called_once_with('netops.config.manage')

    def test_findings_passes_filters_and_pagination(self):
        service = mock.MagicMock()
        service.list_findings.return_value = {
            'items': [{'id': 'f1'}], 'total': 11,
        }
        view = self.View()
        request = SimpleNamespace(query_params={
            'severity': 'high', 'status': 'open',
            'category': 'Logging and Time', 'search': 'r1',
        })
        with mock.patch.object(compliance_views, '_service', return_value=service):
            response = view.findings(request)
        self.assertEqual(response.data['total'], 11)
        self.assertEqual(response.data['page'], 2)
        service.list_findings.assert_called_once_with(
            severity='high', status='open',
            category='Logging and Time', search='r1',
            page=2, page_size=10,
        )

    def test_findings_rejects_unknown_severity(self):
        view = self.View()
        request = SimpleNamespace(query_params={'severity': 'urgent'})
        with self.assertRaisesMessage(ValidationError, '不支持的值'):
            view.findings(request)

    def test_update_finding_requires_a_change(self):
        view = self.View()
        view.request = SimpleNamespace(data={})
        with self.assertRaisesMessage(ValidationError, '请提供'):
            view.update_finding(view.request, 'f1')

    def test_update_finding_rejects_unknown_status(self):
        view = self.View()
        view.request = SimpleNamespace(data={'status': 'closed'})
        with self.assertRaisesMessage(ValidationError, '不支持的值'):
            view.update_finding(view.request, 'f1')

    def test_update_finding_writes_event(self):
        service = mock.MagicMock()
        service.update_finding.return_value = {
            'id': 'f1', 'title': 'NTP Configured', 'status': 'accepted_risk',
            'owner': 'noc', 'rule_id': 'TIME-001', 'device_id': 'd1',
        }
        view = self.View()
        view.request = SimpleNamespace(data={
            'status': 'accepted_risk', 'owner': 'noc', 'note': '已接受',
        })
        with mock.patch.object(compliance_views, '_service', return_value=service), \
                mock.patch.object(compliance_views, 'mirror_event') as mirror:
            response = view.update_finding(view.request, 'f1')
        self.assertEqual(response.data['status'], 'accepted_risk')
        service.update_finding.assert_called_once_with(
            'f1', status='accepted_risk', owner='noc', note='已接受',
        )
        mirror.assert_called_once()
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'compliance.finding.update',
        )

    def test_update_finding_missing_returns_404(self):
        service = mock.MagicMock()
        service.update_finding.return_value = None
        view = self.View()
        view.request = SimpleNamespace(data={'status': 'resolved'})
        with mock.patch.object(compliance_views, '_service', return_value=service):
            with self.assertRaisesMessage(Exception, '合规发现不存在'):
                view.update_finding(view.request, 'missing')

    def test_run_deduplicates_devices_and_writes_event(self):
        service = mock.MagicMock()
        service.run_compliance_audit.return_value = {
            'run_id': 'run-1', 'total_devices': 2, 'total_rules': 8,
            'score': 90, 'failed_checks': 2,
        }
        view = self.View()
        view.request = SimpleNamespace(data={'device_ids': ['d1', 'd1', 'd2']})
        with mock.patch.object(compliance_views, '_service', return_value=service), \
                mock.patch.object(compliance_views, 'mirror_event') as mirror:
            response = view.run(view.request)
        self.assertEqual(response.status_code, 201)
        service.run_compliance_audit.assert_called_once_with(
            device_ids=['d1', 'd2'], initiated_by='tester',
            actor_id='u1', actor_role='Administrator',
        )
        self.assertEqual(mirror.call_args.kwargs['action'], 'compliance.run')

    def test_run_rejects_too_many_devices(self):
        view = self.View()
        view.request = SimpleNamespace(data={
            'device_ids': [f'd{i}' for i in range(501)],
        })
        with self.assertRaisesMessage(ValidationError, '单次最多审计'):
            view.run(view.request)


class ComplianceAuditEngineTests(SimpleTestCase):
    def _run(self, conn, findings):
        with mock.patch.object(
            compliance_service, 'ensure_builtin_rules', return_value=None,
        ), mock.patch.object(
            compliance_service, 'list_rules', return_value=[RULE],
        ), mock.patch.object(
            compliance_service, 'get_db_connection', return_value=conn,
        ), mock.patch.object(compliance_service, 'log_audit_event'):
            return compliance_service.run_compliance_audit(
                initiated_by='tester', actor_id='u1',
                actor_role='Administrator',
            )

    def test_resolved_finding_reopens_without_duplicate_insert(self):
        findings = [{
            'id': 'f1', 'fingerprint': 'd1::TIME-001', 'rule_id': 'TIME-001',
            'device_id': 'd1', 'status': 'resolved', 'severity': 'medium',
            'category': 'Logging and Time', 'title': 'NTP Configured',
        }]
        conn = FakeConn(
            [{'id': 'd1', 'hostname': 'r1', 'platform': 'cisco_ios',
              'current_config': '', 'snmp_community': 'public'}],
            findings,
        )
        summary = self._run(conn, findings)
        self.assertEqual(conn.inserts, [])
        self.assertTrue(conn.updates)
        reopen = conn.updates[0]
        self.assertIn('resolved_at = NULL', reopen[0])
        self.assertIn('open', reopen[1])
        self.assertEqual(summary['failed_checks'], 1)
        self.assertEqual(summary['score'], 0)
        self.assertTrue(conn.closed)

    def test_accepted_risk_status_survives_rerun(self):
        findings = [{
            'id': 'f1', 'fingerprint': 'd1::TIME-001', 'rule_id': 'TIME-001',
            'device_id': 'd1', 'status': 'accepted_risk', 'severity': 'medium',
            'category': 'Logging and Time', 'title': 'NTP Configured',
        }]
        conn = FakeConn(
            [{'id': 'd1', 'hostname': 'r1', 'platform': 'cisco_ios',
              'current_config': '', 'snmp_community': 'public'}],
            findings,
        )
        self._run(conn, findings)
        self.assertEqual(conn.inserts, [])
        self.assertIn('accepted_risk', conn.updates[0][1])

    def test_recovered_finding_is_resolved(self):
        findings = [{
            'id': 'f1', 'fingerprint': 'd1::TIME-001', 'rule_id': 'TIME-001',
            'device_id': 'd1', 'status': 'open', 'severity': 'medium',
            'category': 'Logging and Time', 'title': 'NTP Configured',
        }]
        conn = FakeConn(
            [{'id': 'd1', 'hostname': 'r1', 'platform': 'cisco_ios',
              'current_config': 'ntp server 192.0.2.1',
              'snmp_community': 'public'}],
            findings,
        )
        summary = self._run(conn, findings)
        self.assertEqual(conn.inserts, [])
        self.assertTrue(any(
            "status = 'resolved'" in sql for sql, _params in conn.updates
        ))
        self.assertEqual(summary['failed_checks'], 0)
        self.assertEqual(summary['score'], 100)