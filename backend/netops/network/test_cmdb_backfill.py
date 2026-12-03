"""CMDB 字段权威回填的单元测试（不访问 nexora 数据库、不改真实台账）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.network import cmdb_resource_ops
from netops.network import views as network_views
from netops.network.views import CmdbResourceViewSet


@contextmanager
def _connection(conn):
    yield conn


class _Conn:
    def __init__(self):
        self.commits = 0

    def execute(self, sql, params=()):  # noqa: ARG002 - 回填由引擎函数 mock 接管
        raise AssertionError('回填测试不应直接执行 SQL')

    def commit(self):
        self.commits += 1


class _EngineError(Exception):
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


def _request(data=None):
    return SimpleNamespace(
        method='POST',
        query_params={},
        data=data or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _quality(**overrides):
    summary = {
        'devices': 3, 'interfaces': 8, 'ip_addresses': 5,
        'topology_links': 2, 'issue_count': 1,
    }
    summary.update(overrides)
    return {
        'scope': 'cmdb_ipam_field_authority',
        'summary': summary,
        'issues': {'site_id_missing': 1, 'asset_id_orphaned': 0},
    }


def _engine_payload(**updated):
    counters = {
        'devices_site_id': 0,
        'ip_addresses_interface_id': 0,
        'topology_source_interface_id': 0,
        'topology_target_interface_id': 0,
    }
    counters.update(updated)
    return {'updated': counters, 'quality': _quality()}


class BackfillProjectionTests(SimpleTestCase):
    def test_projects_chinese_labels_and_total(self):
        result = cmdb_resource_ops.project_backfill_result(
            _engine_payload(devices_site_id=2, ip_addresses_interface_id=3),
        )
        self.assertEqual(result['changed'], 5)
        labels = {item['key']: item for item in result['updated']}
        self.assertEqual(labels['devices_site_id']['label'], '设备补齐站点 ID')
        self.assertEqual(labels['devices_site_id']['count'], 2)
        self.assertEqual(
            labels['topology_target_interface_id']['label'],
            '链路目标端补齐接口 ID',
        )
        self.assertEqual(labels['topology_target_interface_id']['count'], 0)
        self.assertEqual(
            result['quality']['summary']['issue_count'], 1,
        )

    def test_tolerates_missing_or_malformed_payload(self):
        for payload in (None, {}, {'updated': None}, {'updated': 'bad'}):
            result = cmdb_resource_ops.project_backfill_result(payload)
            self.assertEqual(result['changed'], 0)
            self.assertEqual(len(result['updated']), 4)
            self.assertEqual(result['quality']['issues'], [])

    def test_never_returns_ledger_rows(self):
        payload = _engine_payload(devices_site_id=1)
        payload['rows'] = [{'hostname': 'edge-sw', 'ip_address': '192.0.2.10'}]
        result = cmdb_resource_ops.project_backfill_result(payload)
        self.assertEqual(set(result), {'updated', 'changed', 'quality'})
        self.assertNotIn('edge-sw', str(result))


class BackfillViewTests(SimpleTestCase):
    def _call(self, side_effect=None):
        patches = [
            mock.patch.object(
                network_views, 'engine_connection',
                lambda: _connection(_Conn()),
            ),
            mock.patch(
                'netops.engine.services.cmdb_service.backfill_field_authority',
                side_effect=side_effect,
                return_value=_engine_payload(devices_site_id=1),
            ),
        ]
        with patches[0], patches[1] as backfill, \
                mock.patch.object(network_views, 'mirror_event') as event:
            response = CmdbResourceViewSet().backfill_authority(_request())
        return response, backfill, event

    def test_view_backfills_and_mirrors_event(self):
        response, backfill, event = self._call()
        self.assertTrue(backfill.called)
        self.assertEqual(response.data['changed'], 1)
        self.assertEqual(event.call_args.kwargs['action'], 'netops.cmdb.backfill_authority')
        self.assertEqual(
            event.call_args.kwargs['metadata']['devices_site_id'], 1,
        )

    def test_view_mirrors_failure_and_translates_validation_error(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.backfill_field_authority',
            side_effect=_EngineError('台账关联冲突，无法回填。', 400),
        ), mock.patch.object(network_views, 'mirror_failure') as failure:
            with self.assertRaisesMessage(ValidationError, '台账关联冲突'):
                CmdbResourceViewSet().backfill_authority(_request())
        self.assertEqual(
            failure.call_args.kwargs['action'], 'netops.cmdb.backfill_authority',
        )

    def test_view_maps_permission_and_not_found(self):
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.backfill_field_authority',
            side_effect=_EngineError('拒绝访问。', 403),
        ), mock.patch.object(network_views, 'mirror_failure'):
            with self.assertRaises(PermissionDenied):
                CmdbResourceViewSet().backfill_authority(_request())
        with mock.patch.object(
            network_views, 'engine_connection', lambda: _connection(_Conn()),
        ), mock.patch(
            'netops.engine.services.cmdb_service.backfill_field_authority',
            side_effect=_EngineError('资源不存在。', 404),
        ), mock.patch.object(network_views, 'mirror_failure'):
            with self.assertRaises(NotFound):
                CmdbResourceViewSet().backfill_authority(_request())
