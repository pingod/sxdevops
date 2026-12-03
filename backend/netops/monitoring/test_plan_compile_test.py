"""采集计划编译自检的单元测试（不访问数据库，不连接设备）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.engine.services.monitoring_compiler import CompileError
from netops.monitoring import plan_compile_test, snmp_service
from netops.monitoring.telemetry_views import TelemetryViewSet

PLAN = {
    'id': 'plan-1',
    'name': '核心采集',
    'enabled': True,
    'config': {
        'modules': [
            {'module': 'mod-a', 'variant': 'var-a', 'interval': 60, 'scrape_timeout': 20},
        ],
    },
}

MODULES = [
    {'module_key': 'mod-a', 'enabled': 1},
    {'module_key': 'mod-b', 'enabled': 1},
]

VARIANTS = [
    {'variant_key': 'var-a', 'module_key': 'mod-a', 'status': 'PUBLISHED', 'enabled': 1},
    {'variant_key': 'var-b', 'module_key': 'mod-b', 'status': 'TESTED', 'enabled': 1},
]


class _Result:
    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return list(self.rows)


class _Conn:
    def __init__(self, modules=None, variants=None):
        self.modules = MODULES if modules is None else modules
        self.variants = VARIANTS if variants is None else variants
        self.calls = []

    def execute(self, sql, params=()):
        normalized = ' '.join(sql.split()).upper()
        self.calls.append(normalized)
        if 'FROM SNMP_MODULES' in normalized:
            return _Result(self.modules)
        if 'FROM SNMP_MODULE_VARIANTS' in normalized:
            return _Result(self.variants)
        raise AssertionError(f'未预期的查询：{normalized}')


class _Context:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *exc):
        return False


def _codes(result):
    return [item['code'] for item in result['errors']]


def _run(plan=None, modules=None, variants=None, rendered=None, render_error=None):
    conn = _Conn(modules, variants)
    render = mock.Mock(
        return_value=rendered if rendered is not None else {'var-a': {'walk': []}},
    )
    if render_error is not None:
        render.side_effect = render_error
    with mock.patch.object(
        snmp_service, 'get_plan', return_value=PLAN if plan is None else plan,
    ), mock.patch(
        'netops.engine.services.monitoring_compiler.render_exporter_modules', new=render,
    ):
        result = plan_compile_test.compile_test_plan(conn, 'plan-1')
    return result, render, conn


class CompileTestOpsTests(SimpleTestCase):
    def test_requires_plan_id(self):
        with self.assertRaisesMessage(ValueError, 'plan_id 不能为空'):
            plan_compile_test.compile_test_plan(_Conn(), '  ')
        with self.assertRaisesMessage(ValueError, 'plan_id 长度不能超过'):
            plan_compile_test.compile_test_plan(_Conn(), 'x' * 200)

    def test_missing_plan_raises_lookup_without_catalog_query(self):
        conn = _Conn()
        with mock.patch.object(snmp_service, 'get_plan', return_value=None):
            with self.assertRaisesMessage(LookupError, 'SNMP 采集计划不存在'):
                plan_compile_test.compile_test_plan(conn, 'plan-x')
        self.assertEqual(conn.calls, [])

    def test_valid_plan_reports_no_errors(self):
        result, render, _conn = _run()
        self.assertTrue(result['valid'])
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['plan_name'], '核心采集')
        self.assertTrue(result['plan_enabled'])
        self.assertEqual(result['module_count'], 1)
        self.assertEqual(result['exported_module_count'], 1)
        self.assertEqual(result['enabled_module_count'], 2)
        self.assertEqual(result['enabled_variant_count'], 2)
        self.assertEqual(result['checks'][0]['variant_status'], 'PUBLISHED')
        self.assertTrue(result['checks'][0]['ok'])
        self.assertEqual(result['checks'][0]['interval'], 60)
        self.assertFalse(result['truncated'])
        render.assert_called_once()
        assignments = render.call_args.args[0]
        self.assertEqual(assignments, [{'variant_key': 'var-a', 'enabled': True}])

    def test_plan_without_modules_reports_error(self):
        result, render, _conn = _run(
            plan={**PLAN, 'config': {'modules': []}},
        )
        self.assertFalse(result['valid'])
        self.assertEqual(_codes(result), ['PLAN_HAS_NO_MODULES'])
        self.assertEqual(result['module_count'], 0)
        self.assertEqual(result['checks'], [])
        render.assert_not_called()

    def test_missing_or_disabled_module_is_reported(self):
        result, _render, _conn = _run(modules=[MODULES[1]])
        self.assertIn('MODULE_NOT_FOUND', _codes(result))
        self.assertFalse(result['checks'][0]['module_found'])
        self.assertFalse(result['checks'][0]['ok'])

    def test_missing_variant_is_reported(self):
        result, _render, _conn = _run(variants=[VARIANTS[1]])
        self.assertIn('MODULE_VARIANT_NOT_FOUND', _codes(result))
        self.assertFalse(result['checks'][0]['variant_found'])
        self.assertNotIn('MODULE_VARIANT_NOT_PUBLISHED', _codes(result))

    def test_unpublished_variant_is_reported(self):
        result, _render, _conn = _run(
            variants=[{**VARIANTS[0], 'status': 'DRAFT'}],
        )
        self.assertIn('MODULE_VARIANT_NOT_PUBLISHED', _codes(result))
        self.assertEqual(result['checks'][0]['variant_status'], 'DRAFT')

    def test_timeout_not_smaller_than_interval_is_reported(self):
        plan = {
            **PLAN,
            'config': {'modules': [{**PLAN['config']['modules'][0], 'scrape_timeout': 60}]},
        }
        result, _render, _conn = _run(plan=plan)
        self.assertIn('TIMEOUT_INVALID', _codes(result))

    def test_invalid_durations_are_reported(self):
        plan = {
            **PLAN,
            'config': {'modules': [{
                **PLAN['config']['modules'][0],
                'interval': 'every-minute',
                'scrape_timeout': 'soon',
            }]},
        }
        result, _render, _conn = _run(plan=plan)
        self.assertEqual(_codes(result), ['INTERVAL_INVALID'])
        self.assertIsNone(result['checks'][0]['interval'])

    def test_render_error_is_reported(self):
        result, _render, _conn = _run(
            render_error=CompileError('OID_CONFIG_MISSING:var-a'),
        )
        self.assertFalse(result['valid'])
        self.assertEqual(_codes(result), ['COMPILE_ERROR'])
        self.assertIn('OID_CONFIG_MISSING:var-a', result['errors'][0]['message'])
        self.assertEqual(result['exported_module_count'], 0)

    def test_checks_are_capped_at_fifty(self):
        plan = {
            **PLAN,
            'config': {'modules': [
                {'module': 'mod-a', 'variant': 'var-a'} for _index in range(60)
            ]},
        }
        result, _render, _conn = _run(plan=plan)
        self.assertEqual(result['module_count'], 60)
        self.assertEqual(len(result['checks']), 50)

    def test_errors_are_deduplicated_and_capped(self):
        plan = {
            **PLAN,
            'config': {'modules': [
                {'module': 'missing', 'variant': 'missing'} for _index in range(3)
            ]},
        }
        result, _render, _conn = _run(plan=plan)
        codes = _codes(result)
        self.assertEqual(codes, ['MODULE_NOT_FOUND', 'MODULE_VARIANT_NOT_FOUND'])
        self.assertEqual(result['error_count'], 2)
        self.assertFalse(result['truncated'])

    def test_catalog_queries_only_enabled_rows(self):
        _result, _render, conn = _run()
        self.assertEqual(len(conn.calls), 2)
        self.assertTrue(all('ENABLED = 1' in sql for sql in conn.calls))


class CompileTestRouteAndViewTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-telemetry-compile-test-plan', args=['plan-1']),
            '/api/netops/telemetry/collection-plans/plan-1/compile-test/',
        )

    def test_requires_monitoring_view_permission(self):
        self.assertEqual(
            TelemetryViewSet.required_permissions,
            ('netops.monitoring.view',),
        )
        self.assertNotIn('compile_test_plan', TelemetryViewSet.rbac_permissions)

    def test_view_returns_result(self):
        view = TelemetryViewSet()
        request = SimpleNamespace(
            method='POST', query_params={}, data={},
            user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
        )
        view.request = request
        payload = {'plan_id': 'plan-1', 'valid': True, 'errors': []}
        with mock.patch(
            'netops.monitoring.telemetry_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            plan_compile_test, 'compile_test_plan', return_value=payload,
        ) as tested:
            response = view.compile_test_plan(request, plan_id='plan-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, payload)
        self.assertEqual(tested.call_args.args[1], 'plan-1')

    def test_view_maps_missing_plan_to_not_found(self):
        view = TelemetryViewSet()
        request = SimpleNamespace(
            method='POST', query_params={}, data={},
            user=SimpleNamespace(get_username=lambda: 'tester', username='tester'),
        )
        view.request = request
        with mock.patch(
            'netops.monitoring.telemetry_views.engine_connection',
            return_value=_Context(_Conn()),
        ), mock.patch.object(
            plan_compile_test, 'compile_test_plan',
            side_effect=LookupError('SNMP 采集计划不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, 'SNMP 采集计划不存在'):
                view.compile_test_plan(request, plan_id='plan-x')
