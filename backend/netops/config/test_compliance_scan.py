"""配置 Diff 合规扫描的单元测试（不访问数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import compliance_scan_ops, wave2_views
from netops.config.wave2_views import ConfigDiffViewSet

DEVICE = {
    'id': 'device-1',
    'hostname': 'edge-sw',
    'vendor': 'vendor-a',
    'platform': 'vendor-a',
    'role': 'access',
    'site': 'site-1',
}

SNAPSHOT = {
    'id': 'snap-1',
    'device_id': 'device-1',
    'config_type': 'running',
    'integrity_status': 'valid',
    'timestamp': '2026-12-03T00:00:00+00:00',
}

RULES = [
    {
        'id': 'rule-1',
        'name': '必须配置 NTP',
        'description': '',
        'scope_json': '{}',
        'rule_type': 'require',
        'pattern': 'ntp server',
        'minimum_count': 1,
        'severity': 'medium',
        'remediation': '',
        'enabled': 1,
        'created_by': 'tester',
        'created_at': '',
        'updated_at': '',
    },
    {
        'id': 'rule-2',
        'name': '已停用规则',
        'description': '',
        'scope_json': '{}',
        'rule_type': 'forbid',
        'pattern': 'debug',
        'minimum_count': 1,
        'severity': 'low',
        'remediation': '',
        'enabled': 0,
        'created_by': 'tester',
        'created_at': '',
        'updated_at': '',
    },
]

EVALUATION = {
    'compliant_count': 3,
    'noncompliant_count': 1,
    'compliance_rate': 75.0,
    'findings': [
        {'rule_id': 'rule-1', 'name': '必须配置 NTP', 'status': 'missing'},
    ],
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, devices=None, snapshot=SNAPSHOT, rules=None):
        self.devices = [DEVICE] if devices is None else list(devices)
        self.snapshot = snapshot
        self.rules = RULES if rules is None else list(rules)
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if 'FROM DEVICES' in text:
            return _Result(self.devices)
        if 'FROM CONFIG_SNAPSHOTS' in text:
            return _Result([self.snapshot] if self.snapshot else [])
        if 'FROM CONFIG_COMPLIANCE_RULES' in text:
            return _Result(self.rules)
        if text.startswith('INSERT INTO CONFIG_COMPLIANCE_SCAN_RESULTS'):
            return _Result()
        raise AssertionError(f'未预期的 SQL: {text}')

    def commit(self):
        self.commits += 1


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _engine(content='ntp server 192.0.2.1', evaluation=None):
    return {
        'read_snapshot_content': lambda snapshot: content,
        'evaluate_compliance': lambda body, rules, device: evaluation or EVALUATION,
    }


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = ConfigDiffViewSet()
    view.request = request
    return view


class ScanTests(SimpleTestCase):
    def _scan(self, conn, payload=None, engine=None):
        with mock.patch.object(
            compliance_scan_ops, '_engine', return_value=engine or _engine(),
        ):
            return compliance_scan_ops.scan(
                conn, payload or {}, SimpleNamespace(username='tester'),
            )

    def test_scan_all_devices_writes_results(self):
        conn = _Conn()
        result = self._scan(conn)
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['completed'], 1)
        item = result['items'][0]
        self.assertEqual(item['status'], 'completed')
        self.assertEqual(item['compliant_count'], 3)
        self.assertEqual(item['compliance_rate'], 75.0)
        self.assertEqual(item['findings'][0]['rule_id'], 'rule-1')
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_COMPLIANCE_SCAN_RESULTS', insert_sql)
        self.assertEqual(insert_args[1], 'device-1')
        self.assertEqual(insert_args[2], 'snap-1')
        self.assertEqual(json.loads(insert_args[6])[0]['rule_id'], 'rule-1')
        self.assertEqual(insert_args[7], 'tester')
        self.assertEqual(conn.commits, 1)

    def test_only_enabled_rules_are_evaluated(self):
        conn = _Conn()
        seen = {}

        def evaluate(body, rules, device):
            seen['rules'] = rules
            return EVALUATION

        self._scan(conn, engine={
            'read_snapshot_content': lambda snapshot: 'ntp server',
            'evaluate_compliance': evaluate,
        })
        self.assertEqual([rule['id'] for rule in seen['rules']], ['rule-1'])

    def test_device_filter_uses_in_clause(self):
        conn = _Conn()
        self._scan(conn, {'device_ids': ['device-1', ' device-1 ', '']})
        sql, params = conn.calls[0]
        self.assertIn('WHERE ID IN (?)', sql)
        self.assertEqual(params, ('device-1',))

    def test_all_devices_are_capped(self):
        conn = _Conn()
        self._scan(conn)
        self.assertIn(f'LIMIT {compliance_scan_ops.MAX_DEVICES}', conn.calls[0][0])

    def test_invalid_device_ids_are_rejected(self):
        with self.assertRaisesMessage(ValueError, 'device_ids 必须是数组'):
            self._scan(_Conn(), {'device_ids': 'device-1'})
        with self.assertRaisesMessage(ValueError, '单次最多扫描 500 台设备'):
            self._scan(
                _Conn(),
                {'device_ids': [f'device-{index}' for index in range(501)]},
            )

    def test_missing_snapshot_is_reported_without_insert(self):
        conn = _Conn(snapshot=None)
        result = self._scan(conn)
        self.assertEqual(result['items'][0]['status'], 'no_valid_snapshot')
        self.assertEqual(result['completed'], 0)
        self.assertFalse(any('INSERT' in call[0] for call in conn.calls))
        self.assertEqual(conn.commits, 1)

    def test_snapshot_read_failure_is_masked(self):
        conn = _Conn()

        def boom(snapshot):
            raise RuntimeError('internal path /srv/secret')

        result = self._scan(conn, engine={
            'read_snapshot_content': boom,
            'evaluate_compliance': lambda *args: EVALUATION,
        })
        item = result['items'][0]
        self.assertEqual(item['status'], 'error')
        self.assertEqual(item['message'], '配置快照读取或解析失败。')
        self.assertNotIn('secret', json.dumps(item, ensure_ascii=False))
        self.assertEqual(result['completed'], 0)

    def test_snapshot_query_skips_invalid_configs(self):
        conn = _Conn()
        self._scan(conn)
        sql = next(call[0] for call in conn.calls if 'FROM CONFIG_SNAPSHOTS' in call[0])
        self.assertIn("COALESCE(CONFIG_TYPE, 'RUNNING') = 'RUNNING'", sql)
        self.assertIn("NOT IN ('INVALID', 'CORRUPT')", sql)
        self.assertIn('ORDER BY TIMESTAMP DESC LIMIT 1', sql)


class RouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-diff-compliance-scan'),
            '/api/netops/config-diff/compliance/scan/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['compliance_scan'],
            'netops.config.manage',
        )

    def test_view_returns_summary_and_mirrors_event(self):
        request = _request({'device_ids': ['device-1']})
        conn = _Conn()
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch.object(
            compliance_scan_ops, '_engine', return_value=_engine(),
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).compliance_scan(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['completed'], 1)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.compliance_scan',
        )

    def test_view_maps_validation_error(self):
        request = _request({'device_ids': 'device-1'})
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, 'device_ids 必须是数组'):
                _view(request).compliance_scan(request)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.compliance_scan',
        )
