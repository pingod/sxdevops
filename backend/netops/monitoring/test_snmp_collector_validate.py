"""SNMP 采集器配置校验：清单、制品与视图测试。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import collector_compile_service, telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet


class _Result:
    def __init__(self, row=None):
        self._row = row

    def fetchone(self):
        return self._row

    def fetchall(self):
        return [self._row] if self._row else []


class _FakeConn:
    def __init__(self, collector=None, latest=None):
        self.collector = collector
        self.latest = latest
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        if 'monitoring_collectors' in sql:
            return _Result(self.collector)
        if 'monitoring_config_versions' in sql:
            return _Result(self.latest)
        return _Result(None)


def _collector():
    return {'id': 'collector-1', 'code': 'snmp-a', 'enabled': 1, 'collector_type': 'LOCAL'}


def _latest(manifest=None, artifact_path='/artifacts/v3', version=3, status='COMPILED'):
    return {
        'id': 'config-1',
        'collector_id': 'collector-1',
        'config_version': version,
        'status': status,
        'artifact_path': artifact_path,
        'manifest_json': json.dumps(manifest if manifest is not None else {
            'schema_version': '1.0', 'config_version': 3, 'checksum': 'abc',
        }),
        'checksum': 'abc',
        'error_code': '',
        'error_message': '',
        'created_at': '2026-12-02T00:00:00Z',
        'applied_at': None,
        'rolled_back_at': None,
    }


class ValidateCollectorConfigTests(SimpleTestCase):
    def _validate(self, conn, verified=None, error=None):
        patcher = mock.patch(
            'netops.engine.services.monitoring_compiler.validate_artifact',
            return_value=verified or {'valid': True, 'checked_files': 7},
            side_effect=error,
        )
        with patcher:
            return collector_compile_service.validate_collector_config(conn, 'collector-1')

    def test_missing_collector_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '采集器不存在'):
            self._validate(_FakeConn(collector=None))

    def test_missing_config_raises_lookup(self):
        with self.assertRaisesMessage(LookupError, '尚无已编译配置'):
            self._validate(_FakeConn(collector=_collector(), latest=None))

    def test_valid_configuration(self):
        payload = self._validate(_FakeConn(collector=_collector(), latest=_latest()))
        self.assertTrue(payload['valid'])
        self.assertEqual(payload['errors'], [])
        self.assertEqual(payload['collector_id'], 'collector-1')
        self.assertEqual(payload['config_version'], 3)
        self.assertEqual(payload['manifest_schema_version'], '1.0')
        self.assertEqual(payload['checksum'], 'abc')
        self.assertEqual(payload['checked_files'], 7)
        self.assertEqual(payload['status'], 'COMPILED')

    def test_manifest_schema_missing(self):
        latest = _latest(manifest={'config_version': 3})
        payload = self._validate(_FakeConn(collector=_collector(), latest=latest))
        self.assertFalse(payload['valid'])
        self.assertIn('MANIFEST_SCHEMA_MISSING', payload['errors'])

    def test_manifest_version_mismatch(self):
        latest = _latest(manifest={'schema_version': '1.0', 'config_version': 2})
        payload = self._validate(_FakeConn(collector=_collector(), latest=latest))
        self.assertFalse(payload['valid'])
        self.assertIn('MANIFEST_VERSION_MISMATCH', payload['errors'])

    def test_manifest_invalid_json_is_treated_as_missing(self):
        latest = _latest()
        latest['manifest_json'] = 'not-json'
        payload = self._validate(_FakeConn(collector=_collector(), latest=latest))
        self.assertFalse(payload['valid'])
        self.assertIn('MANIFEST_SCHEMA_MISSING', payload['errors'])

    def test_artifact_path_missing(self):
        latest = _latest(artifact_path='')
        payload = self._validate(_FakeConn(collector=_collector(), latest=latest))
        self.assertFalse(payload['valid'])
        self.assertIn('ARTIFACT_PATH_MISSING', payload['errors'])
        self.assertEqual(payload['checked_files'], 0)

    def test_artifact_compile_error_is_reported(self):
        from netops.engine.services.monitoring_compiler import CompileError

        payload = self._validate(
            _FakeConn(collector=_collector(), latest=_latest()),
            error=CompileError('CHECKSUM_MISMATCH:snmp_exporter/snmp.yml'),
        )
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['errors'], ['CHECKSUM_MISMATCH:snmp_exporter/snmp.yml'])
        self.assertEqual(payload['checked_files'], 0)

    def test_artifact_unreadable_is_reported(self):
        payload = self._validate(
            _FakeConn(collector=_collector(), latest=_latest()),
            error=OSError('permission denied'),
        )
        self.assertFalse(payload['valid'])
        self.assertEqual(payload['errors'], ['ARTIFACT_UNREADABLE'])
        self.assertNotIn('permission denied', payload['errors'][0])

    def test_does_not_write_or_commit(self):
        conn = _FakeConn(collector=_collector(), latest=_latest())
        self._validate(conn)
        self.assertFalse(
            any(
                sql.strip().upper().startswith(('UPDATE', 'INSERT', 'DELETE'))
                for sql, _ in conn.executed
            ),
        )


class CollectorValidateRouteTests(SimpleTestCase):
    def test_route_is_registered(self):
        self.assertEqual(
            reverse('netops-telemetry-collector-validate', args=['collector-1']),
            '/api/netops/telemetry/snmp-collectors/collector-1/validate/',
        )


class CollectorValidateViewTests(SimpleTestCase):
    def _connection(self):
        patcher = mock.patch.object(telemetry_views, 'engine_connection')
        patched = patcher.start()
        self.addCleanup(patcher.stop)
        patched.return_value.__enter__.return_value = object()

    def test_returns_payload(self):
        self._connection()
        payload = {'collector_id': 'collector-1', 'valid': True, 'errors': []}
        with mock.patch.object(
            telemetry_views.collector_compile_service, 'validate_collector_config',
            return_value=payload,
        ) as validate:
            response = TelemetryViewSet().collector_validate(
                SimpleNamespace(user=SimpleNamespace()), collector_id='collector-1',
            )
        self.assertEqual(response.data, payload)
        self.assertEqual(validate.call_args.args[-1], 'collector-1')

    def test_translates_missing_collector(self):
        self._connection()
        with mock.patch.object(
            telemetry_views.collector_compile_service, 'validate_collector_config',
            side_effect=LookupError('采集器不存在。'),
        ):
            with self.assertRaisesMessage(NotFound, '采集器不存在'):
                TelemetryViewSet().collector_validate(
                    SimpleNamespace(user=SimpleNamespace()), collector_id='missing',
                )

    def test_does_not_mirror_event(self):
        self._connection()
        with mock.patch.object(
            telemetry_views.collector_compile_service, 'validate_collector_config',
            return_value={'valid': True},
        ), mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            TelemetryViewSet().collector_validate(
                SimpleNamespace(user=SimpleNamespace()), collector_id='collector-1',
            )
        mirror.assert_not_called()