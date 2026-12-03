"""配置 Diff 合规规则维护的单元测试（不访问数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import compliance_rule_ops, wave2_views
from netops.config.wave2_views import ConfigDiffViewSet

RULE_ROW = {
    'id': 'rule-1',
    'name': '禁用明文口令',
    'description': '运行配置不得出现明文口令。',
    'scope_json': '{"platforms": ["vendor-a"]}',
    'rule_type': 'forbid',
    'pattern': 'password 7',
    'minimum_count': 1,
    'severity': 'high',
    'remediation': '改用加密口令。',
    'enabled': 1,
    'created_by': 'tester',
    'created_at': '2026-12-03T00:00:00+00:00',
    'updated_at': '2026-12-03T00:00:00+00:00',
    'internal_trace_id': 'trace-1',
}


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self, rows=None, existing=True):
        self.rows = list(rows or [])
        self.existing = existing
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('SELECT ID FROM CONFIG_COMPLIANCE_RULES'):
            return _Result([{'id': params[0]}] if self.existing else [])
        if text.startswith('SELECT') and 'FROM CONFIG_COMPLIANCE_RULES' in text:
            return _Result(self.rows)
        if text.startswith(('INSERT INTO CONFIG_COMPLIANCE_RULES', 'UPDATE CONFIG_COMPLIANCE_RULES', 'DELETE FROM CONFIG_COMPLIANCE_RULES')):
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


def _request(data=None, method='GET'):
    return SimpleNamespace(
        method=method,
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = ConfigDiffViewSet()
    view.request = request
    return view


def _payload(**overrides):
    payload = {
        'name': '必须配置 NTP',
        'description': '设备需同步时间。',
        'pattern': 'ntp server',
        'rule_type': 'require',
        'severity': 'medium',
        'minimum_count': 1,
        'scope': {'platforms': ['vendor-a']},
        'remediation': '配置 ntp server。',
        'enabled': True,
    }
    payload.update(overrides)
    return payload


class RouteAndPermissionTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-config-diff-compliance-rules'),
            '/api/netops/config-diff/compliance/rules/',
        )
        self.assertEqual(
            reverse(
                'netops-config-diff-compliance-rule',
                kwargs={'rule_id': 'rule-1'},
            ),
            '/api/netops/config-diff/compliance/rules/rule-1/',
        )

    def test_permissions_split_view_and_manage(self):
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['compliance_rules'],
            'netops.config.view',
        )
        self.assertEqual(
            ConfigDiffViewSet.rbac_permissions['compliance_rule'],
            'netops.config.manage',
        )


class ListRulesTests(SimpleTestCase):
    def test_projects_whitelisted_fields(self):
        conn = _Conn(rows=[RULE_ROW])
        payload = compliance_rule_ops.list_rules(conn)
        self.assertEqual(payload['total'], 1)
        item = payload['items'][0]
        self.assertEqual(
            set(item),
            {
                'id', 'name', 'description', 'scope', 'rule_type', 'pattern',
                'minimum_count', 'severity', 'remediation', 'enabled',
                'created_by', 'created_at', 'updated_at',
            },
        )
        self.assertEqual(item['scope'], {'platforms': ['vendor-a']})
        self.assertTrue(item['enabled'])
        self.assertNotIn('scope_json', item)
        self.assertNotIn('internal_trace_id', item)

    def test_orders_by_severity_then_name(self):
        conn = _Conn()
        compliance_rule_ops.list_rules(conn)
        self.assertIn('ORDER BY SEVERITY, NAME', conn.calls[0][0])

    def test_disabled_flag_is_boolean(self):
        conn = _Conn(rows=[{**RULE_ROW, 'enabled': 0, 'scope_json': 'not-json'}])
        item = compliance_rule_ops.list_rules(conn)['items'][0]
        self.assertFalse(item['enabled'])
        self.assertEqual(item['scope'], {})


class ValidationTests(SimpleTestCase):
    def _assert_invalid(self, message, **overrides):
        with self.assertRaisesMessage(ValueError, message):
            compliance_rule_ops.save_rule(_Conn(), _payload(**overrides), SimpleNamespace(username='tester'))

    def test_name_is_required_and_bounded(self):
        self._assert_invalid('合规规则名称不能为空', name='   ')
        self._assert_invalid('合规规则名称不能超过 160 字符', name='x' * 161)

    def test_pattern_is_required_and_bounded(self):
        self._assert_invalid('规则匹配内容不能为空', pattern='  ')
        self._assert_invalid('规则匹配内容不能超过 2000 字符', pattern='x' * 2001)
        self._assert_invalid('规则匹配内容不是合法的正则表达式', pattern='ntp (server')

    def test_rule_type_and_severity_are_enumerated(self):
        self._assert_invalid('rule_type 只能是 require 或 forbid', rule_type='allow')
        self._assert_invalid('severity 只能是', severity='blocker')

    def test_minimum_count_is_bounded(self):
        self._assert_invalid('minimum_count 必须是 1 到 1000 之间的整数', minimum_count=0)
        self._assert_invalid('minimum_count 必须是 1 到 1000 之间的整数', minimum_count=1001)
        self._assert_invalid('minimum_count 必须是 1 到 1000 之间的整数', minimum_count='abc')

    def test_scope_must_be_object(self):
        self._assert_invalid('scope 必须是对象', scope=['bad'])

    def test_text_limits(self):
        self._assert_invalid('规则描述不能超过 2000 字符', description='x' * 2001)
        self._assert_invalid('整改建议不能超过 2000 字符', remediation='x' * 2001)

    def test_non_dict_payload_is_rejected(self):
        with self.assertRaisesMessage(ValueError, '规则参数必须是对象'):
            compliance_rule_ops.save_rule(_Conn(), ['bad'], SimpleNamespace(username='tester'))


class SaveRuleTests(SimpleTestCase):
    def test_create_inserts_and_commits(self):
        conn = _Conn()
        result = compliance_rule_ops.save_rule(conn, _payload(), SimpleNamespace(username='tester'))
        self.assertTrue(result['created'])
        self.assertTrue(result['success'])
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_COMPLIANCE_RULES', insert_sql)
        self.assertEqual(insert_args[1], '必须配置 NTP')
        self.assertEqual(json.loads(insert_args[3]), {'platforms': ['vendor-a']})
        self.assertEqual(insert_args[4], 'require')
        self.assertEqual(insert_args[9], 1)
        self.assertEqual(insert_args[10], 'tester')
        self.assertEqual(conn.commits, 1)

    def test_update_requires_existing_rule(self):
        with self.assertRaisesMessage(LookupError, '合规规则不存在'):
            compliance_rule_ops.save_rule(
                _Conn(existing=False), _payload(), SimpleNamespace(username='tester'),
                rule_id='rule-x',
            )

    def test_update_writes_enabled_flag(self):
        conn = _Conn()
        result = compliance_rule_ops.save_rule(
            conn, _payload(enabled=False, minimum_count=2),
            SimpleNamespace(username='tester'), rule_id='rule-1',
        )
        self.assertFalse(result['created'])
        update_sql, update_args = conn.calls[-1]
        self.assertIn('UPDATE CONFIG_COMPLIANCE_RULES', update_sql)
        self.assertEqual(update_args[5], 2)
        self.assertEqual(update_args[8], 0)
        self.assertEqual(update_args[-1], 'rule-1')
        self.assertEqual(conn.commits, 1)


class DeleteRuleTests(SimpleTestCase):
    def test_missing_rule_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '合规规则不存在'):
            compliance_rule_ops.delete_rule(_Conn(existing=False), 'rule-x')

    def test_delete_commits(self):
        conn = _Conn()
        result = compliance_rule_ops.delete_rule(conn, 'rule-1')
        self.assertTrue(result['success'])
        self.assertIn('DELETE FROM CONFIG_COMPLIANCE_RULES', conn.calls[-1][0])
        self.assertEqual(conn.commits, 1)


class ViewTests(SimpleTestCase):
    def test_list_returns_items_and_permissions(self):
        request = _request()
        conn = _Conn(rows=[RULE_ROW])
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ):
            response = _view(request).compliance_rules(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertTrue(response.data['permissions']['manage'])

    def test_create_requires_manage_permission(self):
        request = _request(_payload(), method='POST')
        with mock.patch(
            'rbac.services.user_has_permissions', return_value=False,
        ):
            with self.assertRaises(PermissionDenied):
                _view(request).compliance_rules(request)

    def test_create_mirrors_event(self):
        request = _request(_payload(), method='POST')
        conn = _Conn()
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch(
            'rbac.services.user_has_permissions', return_value=True,
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).compliance_rules(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.compliance_rule.create',
        )

    def test_update_maps_lookup_to_404(self):
        request = _request(_payload(), method='PUT')
        with mock.patch.object(
            wave2_views, 'engine_connection',
            return_value=_Context(_Conn(existing=False)),
        ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaises(NotFound):
                _view(request).compliance_rule(request, rule_id='rule-x')
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.compliance_rule.update',
        )

    def test_update_maps_validation_to_400(self):
        request = _request(_payload(name=''), method='PUT')
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(wave2_views, 'mirror_failure'):
            with self.assertRaises(ValidationError):
                _view(request).compliance_rule(request, rule_id='rule-1')

    def test_delete_returns_204_and_mirrors(self):
        request = _request(method='DELETE')
        conn = _Conn()
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).compliance_rule(request, rule_id='rule-1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.compliance_rule.delete',
        )
