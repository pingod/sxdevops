"""从配置搜索生成合规规则的单元测试（不访问数据库）。"""
import os
import re
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.config import compliance_rule_ops, search_service, wave2_views
from netops.config.wave2_views import ConfigSearchViewSet


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    def __init__(self):
        self.calls = []
        self.commits = 0

    def execute(self, sql, params=()):
        text = ' '.join(sql.split()).upper()
        self.calls.append((text, tuple(params)))
        if text.startswith('INSERT INTO CONFIG_COMPLIANCE_RULES'):
            return _Result()
        if text.startswith('SELECT'):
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


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _view(request):
    view = ConfigSearchViewSet()
    view.request = request
    return view


def _payload(**overrides):
    payload = {
        'name': '禁止明文口令',
        'query': 'password 7',
        'rule_type': 'forbid',
        'severity': 'high',
        'minimum_count': 1,
        'description': '来自配置搜索。',
        'remediation': '改用加密口令。',
    }
    payload.update(overrides)
    return payload


class CreateFromSearchTests(SimpleTestCase):
    def _create(self, payload, options=('TEXT', 'LATEST_VALID_RUNNING')):
        conn = _Conn()
        with mock.patch.object(
            search_service, 'validate_options', return_value=options,
        ):
            result = compliance_rule_ops.create_from_search(
                conn, payload, SimpleNamespace(username='tester'),
            )
        return result, conn

    def test_literal_query_is_escaped(self):
        result, conn = self._create(_payload())
        self.assertEqual(result['pattern'], re.escape('password 7'))
        self.assertEqual(result['rule_type'], 'forbid')
        insert_sql, insert_args = conn.calls[-1]
        self.assertIn('INSERT INTO CONFIG_COMPLIANCE_RULES', insert_sql)
        self.assertEqual(insert_args[3], '{}')
        self.assertEqual(insert_args[5], re.escape('password 7'))
        self.assertEqual(conn.commits, 1)

    def test_regex_query_is_kept_verbatim(self):
        result, _conn = self._create(
            _payload(query='ntp (server|peer)'), options=('REGEX', 'LATEST_VALID_RUNNING'),
        )
        self.assertEqual(result['pattern'], 'ntp (server|peer)')

    def test_result_includes_saved_id(self):
        result, _conn = self._create(_payload())
        self.assertTrue(result['success'])
        self.assertTrue(result['created'])
        self.assertTrue(result['id'])

    def test_query_is_required_and_bounded(self):
        with self.assertRaisesMessage(ValueError, '查询条件不能为空'):
            self._create(_payload(query='   '))
        with self.assertRaisesMessage(ValueError, '查询条件不能超过 512 字符'):
            self._create(_payload(query='x' * 513))

    def test_invalid_search_type_is_rejected(self):
        conn = _Conn()
        with mock.patch.object(
            search_service, 'validate_options',
            side_effect=ValueError('不支持的搜索类型'),
        ):
            with self.assertRaisesMessage(ValueError, '不支持的搜索类型'):
                compliance_rule_ops.create_from_search(
                    conn, _payload(search_type='FULLTEXT'), SimpleNamespace(username='tester'),
                )
        self.assertEqual(conn.calls, [])

    def test_rule_validation_still_applies(self):
        with self.assertRaisesMessage(ValueError, '合规规则名称不能为空'):
            self._create(_payload(name=''))
        with self.assertRaisesMessage(ValueError, 'rule_type 只能是 require 或 forbid'):
            self._create(_payload(rule_type='allow'))

    def test_non_dict_payload_is_rejected(self):
        with mock.patch.object(
            search_service, 'validate_options', return_value=('TEXT', 'LATEST_VALID_RUNNING'),
        ):
            with self.assertRaisesMessage(ValueError, '查询条件不能为空'):
                compliance_rule_ops.create_from_search(
                    _Conn(), ['bad'], SimpleNamespace(username='tester'),
                )


class RouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-config-search-compliance-rule-from-search'),
            '/api/netops/config-search/compliance-rules/',
        )

    def test_requires_manage_permission(self):
        self.assertEqual(
            ConfigSearchViewSet.rbac_permissions['compliance_rule_from_search'],
            'netops.config.manage',
        )

    def test_view_creates_rule_and_mirrors_event(self):
        request = _request(_payload())
        conn = _Conn()
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(conn),
        ), mock.patch.object(
            search_service, 'validate_options', return_value=('TEXT', 'LATEST_VALID_RUNNING'),
        ), mock.patch.object(wave2_views, 'mirror_event') as event:
            response = _view(request).compliance_rule_from_search(request)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            event.call_args.kwargs['action'],
            'netops.config.search.compliance_rule',
        )

    def test_view_maps_value_error_to_400(self):
        request = _request(_payload(query=''))
        with mock.patch.object(
            wave2_views, 'engine_connection', return_value=_Context(_Conn()),
        ), mock.patch.object(wave2_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '查询条件不能为空'):
                _view(request).compliance_rule_from_search(request)
        self.assertEqual(
            failure.call_args.kwargs['action'],
            'netops.config.search.compliance_rule',
        )
