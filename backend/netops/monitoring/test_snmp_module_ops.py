"""SNMP 采集模块与变体的校验、测试与发布测试。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import snmp_module_ops, telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self, variants=None):
        self.variants = variants or []
        self.executed = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        if sql.strip().upper().startswith('SELECT'):
            return _Result(self.variants)
        return _Result([])

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass


class _FakeService:
    def __init__(self, module=None, variant=None):
        self.module = module
        self.variant = variant

    def get_module(self, conn, module_id):
        return self.module

    def get_variant(self, conn, variant_id):
        return self.variant


class _FakeCompiler:
    def __init__(self, metrics=2):
        self.metrics = metrics
        self.calls = []

    def validate_oid_config(self, value):
        self.calls.append(value)
        config = value
        if isinstance(config, str):
            try:
                config = json.loads(config)
            except (TypeError, ValueError):
                config = {}
        config = config or {}
        marker = config.get('fail') if isinstance(config, dict) else None
        if marker:
            raise ValueError(marker)
        return {
            'walk': ['1.3.6.1.2.1'],
            'get': [],
            'metrics': [
                {'name': f'metric-{index}'} for index in range(self.metrics)
            ],
        }


def _row(variant_key='variant-a', enabled=True, config=None, variant_id=None):
    return {
        'id': variant_id or f'id-{variant_key}',
        'variant_key': variant_key,
        'display_name': variant_key,
        'status': 'DRAFT',
        'enabled': enabled,
        'retries': 2,
        'oid_config_json': config if config is not None else {'walk': ['1.3.6.1']},
    }


def _variant(config=None):
    return {
        'id': 'variant-1',
        'variant_key': 'if-mib-baseline',
        'status': 'DRAFT',
        'enabled': False,
        'retries': 3,
        'oid_config': config if config is not None else {'walk': ['1.3.6.1']},
    }


def _module():
    return {'id': 'module-1', 'module_key': 'generic-ifmib', 'enabled': False}


def _request():
    return SimpleNamespace(user=SimpleNamespace())


class ValidateModuleTests(SimpleTestCase):
    def _validate(self, service, conn, module_id='module-1', compiler=None):
        with mock.patch.object(
            snmp_module_ops, '_service', return_value=service,
        ), mock.patch.object(
            snmp_module_ops, '_compiler',
            return_value=compiler or _FakeCompiler(),
        ):
            return snmp_module_ops.validate_module(conn, module_id)

    def test_requires_module_id(self):
        with self.assertRaisesMessage(ValueError, 'module_id 不能为空'):
            self._validate(_FakeService(), _FakeConn(), module_id='')

    def test_missing_module_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'SNMP 采集模块不存在'):
            self._validate(_FakeService(module=None), _FakeConn())

    def test_module_without_enabled_variant_is_invalid(self):
        conn = _FakeConn([_row(enabled=False)])
        payload = self._validate(_FakeService(module=_module()), conn)
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['variant_count'], 0)
        self.assertEqual(payload['errors'], ['MODULE_HAS_NO_ENABLED_VARIANT'])

    def test_valid_variants_report_metric_count(self):
        conn = _FakeConn([_row('a'), _row('b')])
        payload = self._validate(
            _FakeService(module=_module()), conn, compiler=_FakeCompiler(metrics=3),
        )
        self.assertTrue(payload['valid'])
        self.assertEqual(payload['module_key'], 'generic-ifmib')
        self.assertEqual(payload['variant_count'], 2)
        self.assertEqual(payload['metric_count'], 6)
        self.assertEqual(payload['errors'], [])

    def test_invalid_variant_is_reported_without_oid_text(self):
        conn = _FakeConn([
            _row('a'),
            _row('b', config={'fail': 'OID_CONFIG_HAS_NO_OIDS', 'oid': '1.3.6.1.9'}),
        ])
        payload = self._validate(_FakeService(module=_module()), conn)
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['variant_count'], 2)
        self.assertEqual(payload['metric_count'], 2)
        self.assertEqual(
            payload['errors'][0],
            'VARIANT_OID_CONFIG_INVALID:b:OID_CONFIG_HAS_NO_OIDS',
        )
        self.assertNotIn('1.3.6.1.9', payload['errors'][0])

    def test_disabled_variant_is_ignored(self):
        conn = _FakeConn([_row('a'), _row('b', enabled=False)])
        payload = self._validate(_FakeService(module=_module()), conn)
        self.assertTrue(payload['valid'])
        self.assertEqual(payload['variant_count'], 1)


class TestModuleTests(SimpleTestCase):
    def _test(self, service, conn, compiler=None):
        with mock.patch.object(
            snmp_module_ops, '_service', return_value=service,
        ), mock.patch.object(
            snmp_module_ops, '_compiler',
            return_value=compiler or _FakeCompiler(),
        ):
            return snmp_module_ops.test_module(conn, 'module-1')

    def test_success_result_shape(self):
        payload = self._test(
            _FakeService(module=_module()), _FakeConn([_row()]),
        )
        self.assertEqual(payload['status'], 'SUCCESS')
        self.assertIsNone(payload['error_code'])
        self.assertEqual(payload['samples'], 0)
        self.assertEqual(payload['duration_seconds'], 0)
        self.assertEqual(payload['variant_count'], 1)
        self.assertEqual(payload['metric_count'], 2)
        self.assertEqual(payload['errors'], [])

    def test_no_variant_error_code(self):
        payload = self._test(_FakeService(module=_module()), _FakeConn([]))
        self.assertEqual(payload['status'], 'FAILED')
        self.assertEqual(payload['error_code'], 'MODULE_HAS_NO_ENABLED_VARIANT')

    def test_invalid_config_error_code(self):
        conn = _FakeConn([_row('a', config={'fail': 'OID_CONFIG_HAS_NO_METRICS'})])
        payload = self._test(_FakeService(module=_module()), conn)
        self.assertEqual(payload['status'], 'FAILED')
        self.assertEqual(payload['error_code'], 'VARIANT_OID_CONFIG_INVALID')

    def test_missing_module_raises_lookup(self):
        with self.assertRaises(LookupError):
            self._test(_FakeService(module=None), _FakeConn())


class PublishModuleTests(SimpleTestCase):
    def _publish(self, service, conn, compiler=None):
        with mock.patch.object(
            snmp_module_ops, '_service', return_value=service,
        ), mock.patch.object(
            snmp_module_ops, '_compiler',
            return_value=compiler or _FakeCompiler(),
        ):
            return snmp_module_ops.publish_module(conn, 'module-1')

    def test_missing_module_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'SNMP 采集模块不存在'):
            self._publish(_FakeService(module=None), _FakeConn())

    def test_invalid_module_is_not_published(self):
        conn = _FakeConn([])
        with self.assertRaisesMessage(ValueError, 'MODULE_HAS_NO_ENABLED_VARIANT'):
            self._publish(_FakeService(module=_module()), conn)
        self.assertEqual(conn.commits, 0)
        self.assertFalse(
            any(sql.upper().startswith('UPDATE') for sql, _ in conn.executed),
        )

    def test_publish_enables_module_and_commits(self):
        conn = _FakeConn([_row()])
        payload = self._publish(_FakeService(module=_module()), conn)
        self.assertEqual(payload, {
            'status': 'PUBLISHED',
            'module_id': 'module-1',
            'module_key': 'generic-ifmib',
        })
        sql, params = conn.executed[-1]
        self.assertIn('UPDATE snmp_modules SET enabled = 1', sql)
        self.assertEqual(params[-1], 'module-1')
        self.assertEqual(conn.commits, 1)


class TestVariantTests(SimpleTestCase):
    def _test(self, variant, compiler=None):
        service = _FakeService(variant=variant)
        with mock.patch.object(
            snmp_module_ops, '_service', return_value=service,
        ), mock.patch.object(
            snmp_module_ops, '_compiler',
            return_value=compiler or _FakeCompiler(),
        ):
            return snmp_module_ops.test_variant(object(), 'variant-1')

    def test_missing_variant_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'SNMP 采集变体不存在'):
            self._test(None)

    def test_success_result_shape(self):
        payload = self._test(_variant(), compiler=_FakeCompiler(metrics=4))
        self.assertEqual(payload['status'], 'SUCCESS')
        self.assertEqual(payload['variant_id'], 'variant-1')
        self.assertEqual(payload['variant_key'], 'if-mib-baseline')
        self.assertEqual(payload['snmp_retries'], 3)
        self.assertEqual(payload['oid_metric_count'], 4)
        self.assertEqual(payload['samples'], 0)
        self.assertEqual(payload['duration_seconds'], 0)
        self.assertIsNone(payload['error_code'])

    def test_invalid_config_returns_failed(self):
        payload = self._test(_variant({'fail': 'OID_CONFIG_INVALID_JSON'}))
        self.assertEqual(payload['status'], 'FAILED')
        self.assertEqual(payload['error_code'], 'OID_CONFIG_INVALID_JSON')
        self.assertEqual(payload['oid_metric_count'], 0)


class PublishVariantTests(SimpleTestCase):
    def _publish(self, variant, conn, compiler=None):
        service = _FakeService(variant=variant)
        with mock.patch.object(
            snmp_module_ops, '_service', return_value=service,
        ), mock.patch.object(
            snmp_module_ops, '_compiler',
            return_value=compiler or _FakeCompiler(),
        ):
            return snmp_module_ops.publish_variant(conn, 'variant-1')

    def test_missing_variant_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, 'SNMP 采集变体不存在'):
            self._publish(None, _FakeConn())

    def test_invalid_variant_is_not_written(self):
        conn = _FakeConn()
        with self.assertRaisesMessage(
            ValueError, 'OID 配置未通过校验：OID_CONFIG_HAS_NO_OIDS',
        ):
            self._publish(_variant({'fail': 'OID_CONFIG_HAS_NO_OIDS'}), conn)
        self.assertEqual(conn.commits, 0)
        self.assertFalse(
            any(sql.upper().startswith('UPDATE') for sql, _ in conn.executed),
        )

    def test_publish_sets_published_and_enabled(self):
        conn = _FakeConn()
        payload = self._publish(_variant(), conn)
        self.assertEqual(payload, {
            'status': 'PUBLISHED',
            'variant_id': 'variant-1',
            'variant_key': 'if-mib-baseline',
        })
        sql, params = conn.executed[-1]
        self.assertIn("status = 'PUBLISHED'", sql)
        self.assertIn('enabled = 1', sql)
        self.assertEqual(params[-1], 'variant-1')
        self.assertEqual(conn.commits, 1)


class SnmpModuleRouteTests(SimpleTestCase):
    def test_routes_are_registered(self):
        self.assertEqual(
            reverse('netops-telemetry-module-validate', args=['module-1']),
            '/api/netops/telemetry/modules/module-1/validate/',
        )
        self.assertEqual(
            reverse('netops-telemetry-module-test', args=['module-1']),
            '/api/netops/telemetry/modules/module-1/test/',
        )
        self.assertEqual(
            reverse('netops-telemetry-module-publish', args=['module-1']),
            '/api/netops/telemetry/modules/module-1/publish/',
        )
        self.assertEqual(
            reverse('netops-telemetry-module-variant-test', args=['variant-1']),
            '/api/netops/telemetry/module-variants/variant-1/test/',
        )
        self.assertEqual(
            reverse('netops-telemetry-module-variant-publish', args=['variant-1']),
            '/api/netops/telemetry/module-variants/variant-1/publish/',
        )


class SnmpModuleViewTests(SimpleTestCase):
    def _connection(self):
        connection = mock.patch.object(telemetry_views, 'engine_connection')
        patched = connection.start()
        self.addCleanup(connection.stop)
        patched.return_value.__enter__.return_value = object()
        return patched

    def test_validate_returns_payload(self):
        self._connection()
        payload = {'valid': True, 'variant_count': 1}
        with mock.patch.object(
            telemetry_views.snmp_module_ops, 'validate_module',
            return_value=payload,
        ) as validate:
            response = TelemetryViewSet().module_validate(
                _request(), module_id='module-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(validate.call_args.args[-1], 'module-1')

    def test_validate_translates_lookup(self):
        self._connection()
        with mock.patch.object(
            telemetry_views.snmp_module_ops, 'validate_module',
            side_effect=LookupError('SNMP 采集模块不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, 'SNMP 采集模块不存在'):
                TelemetryViewSet().module_validate(_request(), module_id='missing')

    def test_module_test_mirrors_failure(self):
        self._connection()
        payload = {
            'module_id': 'module-1', 'module_key': 'generic-ifmib',
            'status': 'FAILED', 'variant_count': 0, 'metric_count': 0,
            'samples': 0, 'duration_seconds': 0,
            'error_code': 'MODULE_HAS_NO_ENABLED_VARIANT',
            'errors': ['MODULE_HAS_NO_ENABLED_VARIANT'],
        }
        with mock.patch.object(
            telemetry_views, '_require_manage',
        ), mock.patch.object(
            telemetry_views.snmp_module_ops, 'test_module', return_value=payload,
        ), mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            response = TelemetryViewSet().module_test(
                _request(), module_id='module-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.snmp.module.test')
        self.assertEqual(mirror.call_args.kwargs['result'], 'failure')
        self.assertEqual(mirror.call_args.kwargs['severity'], 'warning')

    def test_module_publish_mirrors_event(self):
        self._connection()
        payload = {
            'status': 'PUBLISHED', 'module_id': 'module-1',
            'module_key': 'generic-ifmib',
        }
        with mock.patch.object(
            telemetry_views, '_require_manage',
        ), mock.patch.object(
            telemetry_views.snmp_module_ops, 'publish_module', return_value=payload,
        ), mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            response = TelemetryViewSet().module_publish(
                _request(), module_id='module-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.snmp.module.publish',
        )

    def test_module_publish_translates_validation(self):
        self._connection()
        with mock.patch.object(
            telemetry_views, '_require_manage',
        ), mock.patch.object(
            telemetry_views.snmp_module_ops, 'publish_module',
            side_effect=ValueError('采集模块未通过校验：模块配置未通过校验。'),
        ):
            with self.assertRaisesMessage(ValidationError, '采集模块未通过校验'):
                TelemetryViewSet().module_publish(
                    _request(), module_id='module-1',
                )

    def test_variant_test_mirrors_event(self):
        self._connection()
        payload = {
            'variant_id': 'variant-1', 'variant_key': 'if-mib-baseline',
            'status': 'SUCCESS', 'samples': 0, 'duration_seconds': 0,
            'snmp_retries': 2, 'oid_metric_count': 4, 'error_code': None,
        }
        with mock.patch.object(
            telemetry_views, '_require_manage',
        ), mock.patch.object(
            telemetry_views.snmp_module_ops, 'test_variant', return_value=payload,
        ), mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            response = TelemetryViewSet().module_variant_test(
                _request(), variant_id='variant-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.snmp.variant.test',
        )
        self.assertEqual(mirror.call_args.kwargs['result'], 'success')

    def test_variant_publish_mirrors_event(self):
        self._connection()
        payload = {
            'status': 'PUBLISHED', 'variant_id': 'variant-1',
            'variant_key': 'if-mib-baseline',
        }
        with mock.patch.object(
            telemetry_views, '_require_manage',
        ), mock.patch.object(
            telemetry_views.snmp_module_ops, 'publish_variant',
            return_value=payload,
        ), mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            response = TelemetryViewSet().module_variant_publish(
                _request(), variant_id='variant-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(
            mirror.call_args.kwargs['action'], 'netops.snmp.variant.publish',
        )