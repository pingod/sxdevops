"""SNMP 型号指标模板适配层与视图 action 的单元测试（不访问 nexora 数据库）。"""
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.exceptions import NotFound, ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.monitoring import metric_profile_ops, telemetry_views
from netops.monitoring.telemetry_views import TelemetryViewSet


@contextmanager
def _connection(conn):
    yield conn


class FakeConn:
    def __init__(self, device_ids=()):
        self.device_ids = set(device_ids)
        self.commits = 0

    def execute(self, sql, params=()):
        normalized = ' '.join(str(sql).split())
        if normalized.startswith('SELECT id FROM devices'):
            found = params and params[0] in self.device_ids
            return SimpleNamespace(fetchone=lambda: {'id': params[0]} if found else None)
        if normalized.startswith('SELECT * FROM snmp_metric_profiles WHERE id = ?'):
            row = dict(DETAIL_ROW) if params and params[0] == DETAIL_ROW['profile_id'] else None
            return SimpleNamespace(fetchone=lambda: row)
        return SimpleNamespace(fetchone=lambda: None, fetchall=lambda: [], rowcount=1)

    def commit(self):
        self.commits += 1


PROFILE_ROW = {
    'profile_id': 'snmp-profile-1',
    'vendor': 'H3C',
    'model': 'S5560',
    'template_name': 'H3C / S5560',
    'source': 'custom',
    'official_preset_id': '',
    'metric_keys': ['cpu', 'memory'],
    'configured': True,
    'cpu_oid': '1.3.6.1.4.1.25506.2.6.1.1.1.1.6',
    'memory_oid': '1.3.6.1.4.1.25506.2.6.1.1.1.1.8',
    'verification_status': 'verified',
    'interface_configured': False,
    'interface_verification_status': 'unverified',
    'collector_status': 'active',
    'bound_device_count': 1,
    'inventory_device_count': 2,
    'unbound_device_count': 1,
    'platforms': ['h3c_comware'],
    'scope_priority': 10,
    'internal_secret': 'must-not-leak',
}

DETAIL_ROW = dict(
    PROFILE_ROW,
    metric_definitions={'cpu': {'mode': 'direct_percent', 'oid': PROFILE_ROW['cpu_oid']}},
    interface_config={},
)


class FakeService:
    def __init__(self, items=None, detail=None):
        self.items = items if items is not None else [dict(PROFILE_ROW)]
        self.detail = detail if detail is not None else dict(DETAIL_ROW)
        self.calls = []

    def profile_metric_definitions(self, row):
        return dict(row.get('metric_definitions') or {})

    def list_model_metric_profiles(self, conn, search=''):
        self.calls.append(('list', search))
        return self.items

    def list_model_metric_profiles_page(self, conn, search='', page=1, page_size=20):
        self.calls.append(('page', search, page, page_size))
        return {
            'items': self.items, 'total': len(self.items),
            'page': page, 'page_size': page_size, 'total_pages': 1,
        }

    def get_model_metric_profile_mapping(self, conn, profile_id):
        return {
            'matched_device_count': 1,
            'bound_device_count': 1,
            'devices': [{
                'device_id': 'd1', 'hostname': 'sw-core-01',
                'ip_address': '192.0.2.10', 'status': 'online',
                'password': 'must-not-leak',
            }],
        }

    def list_model_metric_profile_devices(self, conn, profile_id):
        return [{
            'device_id': 'd1', 'hostname': 'sw-core-01',
            'ip_address': '192.0.2.10', 'vendor': 'H3C',
            'platform': 'h3c_comware', 'model': 'S5560',
            'version': '7.1.070', 'status': 'online',
            'profile_id': profile_id, 'snmp_community': 'must-not-leak',
        }]

    def create_model_metric_profile(self, conn, payload, actor=''):
        self.calls.append(('create', payload, actor))
        return {'id': 'snmp-profile-1'}

    def update_model_metric_profile(self, conn, profile_id, payload, actor=''):
        self.calls.append(('update', profile_id, payload, actor))
        return {'id': profile_id}

    def delete_model_metric_profile(self, conn, profile_id):
        self.calls.append(('delete', profile_id))
        return True

    def bind_model_metric_profile(self, conn, profile_id, device_ids):
        self.calls.append(('bind', profile_id, list(device_ids)))
        return {'bound_device_count': len(device_ids)}

    def unbind_model_metric_profile(self, conn, profile_id, device_ids):
        self.calls.append(('unbind', profile_id, list(device_ids)))
        return {'bound_device_count': 0}

    def mark_model_metric_profile_test(self, conn, profile_id, device_id, passed=None,
                                       message='', *, hardware_passed=None,
                                       interface_passed=None, interface_message=''):
        self.calls.append((
            'mark', profile_id, device_id, hardware_passed, interface_passed, message,
        ))
        return {'id': profile_id}

    def apply_official_model_preset(self, conn, preset_id, actor=''):
        self.calls.append(('preset', preset_id, actor))
        return {'id': 'snmp-profile-1', 'applied_mode': 'created'}


class FakePresetService:
    def list_preset_profiles(self):
        return [
            {
                'id': 'md-h3c-comware-v7', 'vendor': 'H3C',
                'model': 'Comware V7', 'category': 'Campus Switch',
                'metric_definitions': {'cpu': {'oid': '1.3.6.1'}, 'fan': {'oid': '1.3.6.2'}},
                'interface_config': {'enabled': True},
                'testable': True,
                'source_oids': {'system': 'must-not-leak'},
            },
            {
                'id': 'md-unverified', 'vendor': 'Huawei', 'model': 'VRP',
                'metric_definitions': {}, 'testable': False,
            },
        ]


def _service(**kwargs):
    return mock.patch.object(metric_profile_ops, '_service', return_value=FakeService(**kwargs))


class MetricProfileListTests(SimpleTestCase):
    def test_page_defaults_and_whitelisted_fields(self):
        with _service() as service:
            payload = metric_profile_ops.list_profiles(FakeConn(), {})
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page'], 1)
        self.assertEqual(payload['page_size'], 20)
        item = payload['items'][0]
        self.assertEqual(item['profile_id'], 'snmp-profile-1')
        self.assertNotIn('internal_secret', item)
        self.assertEqual(service.return_value.calls[0], ('page', '', 1, 20))

    def test_search_is_passed_through(self):
        fake = FakeService()
        with mock.patch.object(metric_profile_ops, '_service', return_value=fake):
            metric_profile_ops.list_profiles(FakeConn(), {'search': ' H3C '})
        self.assertEqual(fake.calls[0], ('page', 'H3C', 1, 20))

    def test_invalid_paging_is_rejected(self):
        for params in ({'page': '0'}, {'page': 'x'}, {'page_size': '0'}, {'page_size': '101'}):
            with self.assertRaises(ValueError):
                metric_profile_ops.list_profiles(FakeConn(), params)

    def test_search_length_is_limited(self):
        with self.assertRaisesMessage(ValueError, 'search'):
            metric_profile_ops.list_profiles(FakeConn(), {'search': 'x' * 129})


class MetricProfileDetailTests(SimpleTestCase):
    def test_detail_includes_mapping_and_filters_devices(self):
        with _service():
            payload = metric_profile_ops.get_profile(FakeConn(), 'snmp-profile-1')
        self.assertEqual(payload['profile_id'], 'snmp-profile-1')
        self.assertEqual(payload['metric_definitions']['cpu']['mode'], 'direct_percent')
        self.assertEqual(payload['mapping']['matched_device_count'], 1)
        self.assertNotIn('password', payload['devices'][0])
        self.assertNotIn('internal_secret', payload)

    def test_missing_profile_is_not_found(self):
        with _service(items=[]):
            with self.assertRaisesMessage(LookupError, '指标模板不存在'):
                metric_profile_ops.get_profile(FakeConn(), 'missing')

    def test_device_list_filters_sensitive_fields(self):
        with _service():
            payload = metric_profile_ops.list_devices(FakeConn(), 'snmp-profile-1')
        self.assertEqual(payload['total'], 1)
        self.assertNotIn('snmp_community', payload['items'][0])


class MetricProfileWriteTests(SimpleTestCase):
    def test_create_commits_and_reads_back(self):
        conn = FakeConn()
        with _service():
            payload = metric_profile_ops.create_profile(conn, {'model': 'S5560'}, 'tester')
        self.assertEqual(payload['profile_id'], 'snmp-profile-1')
        self.assertEqual(conn.commits, 1)
        self.assertNotIn('internal_secret', payload)

    def test_update_requires_existing_profile(self):
        conn = FakeConn()
        with _service(items=[]):
            with self.assertRaises(LookupError):
                metric_profile_ops.update_profile(conn, 'missing', {'model': 'X'})
        self.assertEqual(conn.commits, 0)

    def test_delete_maps_bound_conflict(self):
        conn = FakeConn()
        service = FakeService()
        service.delete_model_metric_profile = mock.Mock(
            side_effect=ValueError('Template is still bound to devices; unbind it before deleting'),
        )
        with mock.patch.object(metric_profile_ops, '_service', return_value=service):
            with self.assertRaises(FileExistsError) as caught:
                metric_profile_ops.delete_profile(conn, 'snmp-profile-1')
        self.assertIn('解绑', str(caught.exception))
        self.assertEqual(conn.commits, 0)

    def test_official_template_edit_is_rejected(self):
        conn = FakeConn()
        service = FakeService()
        service.update_model_metric_profile = mock.Mock(
            side_effect=ValueError('Official templates are read-only; clone the template before editing'),
        )
        with mock.patch.object(metric_profile_ops, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '只读'):
                metric_profile_ops.update_profile(conn, 'snmp-profile-1', {'model': 'S5560'})

    def test_bind_requires_device_ids(self):
        conn = FakeConn()
        with _service():
            for value in (None, '', [], ['  ']):
                with self.assertRaisesMessage(ValueError, '至少选择一个设备'):
                    metric_profile_ops.bind_devices(conn, 'snmp-profile-1', value)
        self.assertEqual(conn.commits, 0)

    def test_bind_and_unbind_commit(self):
        conn = FakeConn()
        with _service():
            bound = metric_profile_ops.bind_devices(conn, 'snmp-profile-1', ['d1', 'd1', 'd2'])
            unbound = metric_profile_ops.unbind_devices(conn, 'snmp-profile-1', ['d1'])
        self.assertEqual(bound['device_ids'], ['d1', 'd2'])
        self.assertEqual(unbound['device_ids'], ['d1'])
        self.assertEqual(conn.commits, 2)

    def test_bind_rejects_oversized_batch(self):
        with _service():
            with self.assertRaisesMessage(ValueError, '最多绑定'):
                metric_profile_ops.bind_devices(
                    FakeConn(), 'snmp-profile-1', [f'd{index}' for index in range(501)],
                )

    def test_mark_test_requires_a_verdict(self):
        with _service():
            with self.assertRaisesMessage(ValueError, 'hardware_passed'):
                metric_profile_ops.mark_test(FakeConn(), 'snmp-profile-1', {})

    def test_mark_test_checks_device_existence(self):
        with _service():
            with self.assertRaisesMessage(LookupError, '设备不存在'):
                metric_profile_ops.mark_test(
                    FakeConn(device_ids={'d2'}), 'snmp-profile-1',
                    {'device_id': 'd1', 'hardware_passed': True},
                )

    def test_mark_test_commits_and_reports(self):
        conn = FakeConn(device_ids={'d1'})
        with _service():
            payload = metric_profile_ops.mark_test(
                conn, 'snmp-profile-1',
                {'device_id': 'd1', 'hardware_passed': 'true', 'message': 'ok'},
            )
        self.assertEqual(payload['profile_id'], 'snmp-profile-1')
        self.assertEqual(conn.commits, 1)


class OfficialPresetTests(SimpleTestCase):
    def test_presets_hide_internal_sources(self):
        with mock.patch.object(
            metric_profile_ops, '_preset_service', return_value=FakePresetService(),
        ):
            payload = metric_profile_ops.list_official_presets()
        self.assertEqual(payload['total'], 2)
        first = payload['items'][0]
        self.assertEqual(first['metric_keys'], ['cpu', 'fan'])
        self.assertTrue(first['interface_configured'])
        self.assertNotIn('source_oids', first)
        self.assertFalse(payload['items'][1]['testable'])

    def test_apply_requires_preset_id(self):
        with self.assertRaisesMessage(ValueError, 'preset_id'):
            metric_profile_ops.apply_official_preset(FakeConn(), '  ')

    def test_apply_maps_unverified_preset(self):
        service = FakeService()
        service.apply_official_model_preset = mock.Mock(
            side_effect=ValueError('This official SNMP preset must be verified before it can be applied'),
        )
        with mock.patch.object(metric_profile_ops, '_service', return_value=service):
            with self.assertRaisesMessage(ValueError, '尚未通过验证'):
                metric_profile_ops.apply_official_preset(FakeConn(), 'md-unverified')

    def test_apply_commits_and_reports_mode(self):
        conn = FakeConn()
        with _service():
            payload = metric_profile_ops.apply_official_preset(conn, 'md-h3c-comware-v7', 'tester')
        self.assertEqual(payload['applied_mode'], 'created')
        self.assertEqual(payload['applied_preset_id'], 'md-h3c-comware-v7')
        self.assertEqual(conn.commits, 1)


class MetricProfileActionTests(SimpleTestCase):
    def _request(self, data=None, params=None, method='GET'):
        return SimpleNamespace(
            method=method,
            query_params=params or {},
            data=data or {},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )

    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-telemetry-metric-profiles'),
            '/api/netops/telemetry/metric-profiles/',
        )
        self.assertEqual(
            reverse('netops-telemetry-metric-profile-detail', args=['snmp-profile-1']),
            '/api/netops/telemetry/metric-profiles/snmp-profile-1/',
        )
        self.assertEqual(
            reverse('netops-telemetry-metric-profile-mark-test', args=['snmp-profile-1']),
            '/api/netops/telemetry/metric-profiles/snmp-profile-1/mark-test/',
        )
        self.assertEqual(
            reverse('netops-telemetry-apply-official-preset', args=['md-h3c-comware-v7']),
            '/api/netops/telemetry/official-presets/md-h3c-comware-v7/apply/',
        )

    def test_list_action_returns_page(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'list_profiles',
                    return_value={'items': [], 'total': 0},
                ) as listed:
            response = TelemetryViewSet().metric_profiles(
                self._request(params={'search': 'H3C'}),
            )
        self.assertEqual(response.data['total'], 0)
        self.assertEqual(listed.call_args.args[1]['search'], 'H3C')

    def test_create_action_mirrors_event(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(telemetry_views, '_require_manage'), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'create_profile',
                    return_value={'profile_id': 'snmp-profile-1', 'template_name': 'H3C / S5560'},
                ) as created, \
                mock.patch.object(telemetry_views, 'mirror_event') as mirror:
            response = TelemetryViewSet().metric_profiles(
                self._request(data={'model': 'S5560'}, method='POST'),
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(created.call_args.args[2], 'tester')
        self.assertEqual(mirror.call_args.kwargs['action'], 'netops.snmp.metric_profile.add')

    def test_delete_action_mirrors_failure(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(telemetry_views, '_require_manage'), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'delete_profile',
                    side_effect=FileExistsError('模板仍绑定设备，请先解绑后再删除。'),
                ), \
                mock.patch.object(telemetry_views, 'mirror_failure') as failure:
            with self.assertRaises(Exception):
                TelemetryViewSet().metric_profile_detail(
                    self._request(method='DELETE'), profile_id='snmp-profile-1',
                )
        self.assertEqual(failure.call_args.kwargs['action'], 'netops.snmp.metric_profile.del')

    def test_bind_action_requires_device_ids_from_payload(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(telemetry_views, '_require_manage'), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'bind_devices',
                    return_value={'bound_device_count': 2, 'device_ids': ['d1', 'd2']},
                ) as bound, \
                mock.patch.object(telemetry_views, 'mirror_event'):
            TelemetryViewSet().metric_profile_bind(
                self._request(data={'device_ids': ['d1', 'd2']}, method='POST'),
                profile_id='snmp-profile-1',
            )
        self.assertEqual(bound.call_args.args[2], ['d1', 'd2'])

    def test_mark_test_action_surfaces_validation_error(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(telemetry_views, '_require_manage'), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'mark_test',
                    side_effect=ValidationError('请至少提供 hardware_passed 或 interface_passed。'),
                ), \
                mock.patch.object(telemetry_views, 'mirror_failure'):
            with self.assertRaises(ValidationError):
                TelemetryViewSet().metric_profile_mark_test(
                    self._request(data={}, method='POST'), profile_id='snmp-profile-1',
                )

    def test_missing_profile_action_is_not_found(self):
        with mock.patch.object(telemetry_views, 'engine_connection', lambda: _connection(mock.Mock())), \
                mock.patch.object(
                    telemetry_views.metric_profile_ops, 'get_profile',
                    side_effect=NotFound('指标模板不存在。'),
                ):
            with self.assertRaises(NotFound):
                TelemetryViewSet().metric_profile_detail(
                    self._request(), profile_id='missing',
                )

    def test_official_presets_action_is_read_only(self):
        with mock.patch.object(
            telemetry_views.metric_profile_ops, 'list_official_presets',
            return_value={'items': [], 'total': 0},
        ):
            response = TelemetryViewSet().official_presets(self._request())
        self.assertEqual(response.data['total'], 0)
