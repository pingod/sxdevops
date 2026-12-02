"""拓扑协议证据浏览与按设备采集的单元测试（不连接真实数据库）。"""
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import resolve, reverse
from rest_framework.exceptions import ValidationError

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.core.views import NetopsEngineError
from netops.monitoring import topology_protocol_ops
from netops.monitoring import views as monitoring_views
from netops.monitoring.views import TopologyViewSet


def _observation(**overrides):
    base = {
        'id': 'obs-1',
        'discovery_run_id': 'run-1',
        'source_device_id': 'dev-1',
        'target_device_id': 'dev-2',
        'target_identity': '192.0.2.2',
        'target_ip': '192.0.2.2',
        'source_interface': 'Gi0/1',
        'target_interface': 'Gi0/2',
        'protocol': 'ospf',
        'relation_type': 'L3_NEIGHBOR',
        'direction': 'undirected',
        'observation_json': json.dumps({
            'semantic_relation': 'L3_NEIGHBOR',
            'metadata': {
                'category': 'ospf',
                'state': 'FULL',
                'area': '0.0.0.0',
                'description': 'd' * 400,
                'raw_output': 'show ip ospf neighbor',
            },
        }),
        'confidence': 0.75,
        'status': 'active',
        'first_seen': '2026-12-02T00:00:00+00:00',
        'last_seen': '2026-12-02T01:00:00+00:00',
        'is_active': 1,
        'source_hostname': 'sw-core-1',
        'source_ip': '192.0.2.1',
        'target_hostname': 'sw-core-2',
        'internal_secret': 'hidden',
    }
    base.update(overrides)
    return base


class _FakeConn:
    def __init__(self, observations=None, summary=None, device=None):
        self.observations = observations if observations is not None else [_observation()]
        self.summary = summary if summary is not None else [
            {'protocol': 'ospf', 'active_count': 2, 'stale_count': 1},
            {'protocol': 'bgp', 'active_count': 1, 'stale_count': 0},
        ]
        self.device = device
        self.statements = []

    def execute(self, sql, params=()):
        self.statements.append((sql, params))
        return self

    def fetchone(self):
        sql = self.statements[-1][0]
        if 'COUNT(*)' in sql:
            return {'total': len(self.observations)}
        return self.device

    def fetchall(self):
        sql = self.statements[-1][0]
        if 'GROUP BY o.protocol' in sql:
            return self.summary
        return self.observations


def _request(params=None, method='GET', data=None):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        user=SimpleNamespace(get_username=lambda: 'tester'),
    )


class TopologyProtocolRouteTests(SimpleTestCase):
    def test_evidence_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-topology-protocol-evidence'),
            '/api/netops/topology/protocol-evidence/',
        )

    def test_collect_route_is_reversible(self):
        self.assertEqual(
            reverse(
                'netops-topology-collect-protocol-evidence',
                kwargs={'device_id': 'dev-1'},
            ),
            '/api/netops/topology/protocol-evidence/collect/dev-1/',
        )

    def test_routes_resolve_to_topology_view(self):
        for path in (
            '/api/netops/topology/protocol-evidence/',
            '/api/netops/topology/protocol-evidence/collect/dev-1/',
        ):
            match = resolve(path)
            self.assertIs(match.func.cls, TopologyViewSet)

    def test_permissions(self):
        self.assertEqual(
            TopologyViewSet.rbac_permissions['protocol_evidence'],
            'netops.topology.view',
        )


class TopologyProtocolFilterTests(SimpleTestCase):
    def test_defaults(self):
        filters = topology_protocol_ops.normalize_filters({})
        self.assertEqual(filters['protocol'], '')
        self.assertFalse(filters['include_inactive'])
        self.assertEqual(filters['page'], 1)
        self.assertEqual(filters['page_size'], 20)

    def test_all_protocol_means_no_filter(self):
        self.assertEqual(
            topology_protocol_ops.normalize_filters({'protocol': 'all'})['protocol'],
            '',
        )

    def test_unknown_protocol_raises_value_error(self):
        with self.assertRaises(ValueError):
            topology_protocol_ops.normalize_filters({'protocol': 'rip'})

    def test_page_size_bounds(self):
        with self.assertRaises(ValueError):
            topology_protocol_ops.normalize_filters({'page_size': 500})
        with self.assertRaises(ValueError):
            topology_protocol_ops.normalize_filters({'page_size': 'abc'})
        with self.assertRaises(ValueError):
            topology_protocol_ops.normalize_filters({'page': 0})

    def test_query_length_limit(self):
        with self.assertRaises(ValueError):
            topology_protocol_ops.normalize_filters({'q': 'x' * 200})


class TopologyProtocolListTests(SimpleTestCase):
    def test_record_trims_metadata_and_parses_observation(self):
        record = topology_protocol_ops._record(_observation())
        self.assertEqual(record['source_hostname'], 'sw-core-1')
        self.assertEqual(record['metadata']['state'], 'FULL')
        self.assertNotIn('raw_output', record['metadata'])
        self.assertEqual(len(record['metadata']['description']), 200)
        self.assertNotIn('observation_json', record)
        self.assertNotIn('internal_secret', record)
        self.assertTrue(record['is_active'])
        self.assertEqual(record['confidence'], 0.75)

    def test_invalid_observation_json_is_tolerated(self):
        record = topology_protocol_ops._record(
            _observation(observation_json='{not json'),
        )
        self.assertEqual(record['metadata'], {})
        self.assertEqual(record['semantic_relation'], '')

    def test_list_filters_active_rows_by_default(self):
        conn = _FakeConn()
        payload = topology_protocol_ops.list_evidence({'page_size': 10}, conn=conn)
        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['page_size'], 10)
        self.assertEqual(len(payload['items']), 1)
        list_sql = [sql for sql, _ in conn.statements if 'ORDER BY o.last_seen' in sql][0]
        self.assertIn('o.is_active = 1', list_sql)
        self.assertIn('o.tenant_id = ?', list_sql)
        self.assertTrue(list_sql.strip().endswith('LIMIT ? OFFSET ?'))

    def test_list_include_inactive_skips_active_filter(self):
        conn = _FakeConn()
        payload = topology_protocol_ops.list_evidence(
            {'include_inactive': 'true'}, conn=conn,
        )
        self.assertTrue(payload['include_inactive'])
        list_sql = [sql for sql, _ in conn.statements if 'ORDER BY o.last_seen' in sql][0]
        self.assertNotIn('o.is_active = 1', list_sql)

    def test_list_device_and_query_filters(self):
        conn = _FakeConn()
        topology_protocol_ops.list_evidence(
            {'device_id': 'dev-1', 'query': 'core'}, conn=conn,
        )
        list_sql, params = [item for item in conn.statements if 'ORDER BY o.last_seen' in item[0]][0]
        self.assertIn('o.source_device_id = ?', list_sql)
        self.assertIn('LIKE ?', list_sql)
        self.assertIn('dev-1', params)
        self.assertIn('%core%', params)

    def test_list_protocol_options_and_summary(self):
        conn = _FakeConn()
        payload = topology_protocol_ops.list_evidence({'protocol': 'ospf'}, conn=conn)
        self.assertEqual(
            [item['value'] for item in payload['protocols']],
            list(topology_protocol_ops.PROTOCOLS),
        )
        self.assertEqual(payload['summary']['active'], 3)
        self.assertEqual(payload['summary']['stale'], 1)
        self.assertEqual(payload['summary']['total'], 4)
        labels = {item['protocol']: item['label'] for item in payload['summary']['by_protocol']}
        self.assertEqual(labels['ospf'], 'OSPF 邻居')

    def test_total_pages(self):
        conn = _FakeConn(observations=[_observation()] * 3)
        payload = topology_protocol_ops.list_evidence({'page_size': 2}, conn=conn)
        self.assertEqual(payload['total_pages'], 2)


class TopologyProtocolCollectTests(SimpleTestCase):
    def test_missing_device_raises_lookup(self):
        with self.assertRaises(LookupError):
            topology_protocol_ops.collect_evidence('dev-x', conn=_FakeConn(device=None))

    def test_empty_device_id_rejected(self):
        with self.assertRaises(ValueError):
            topology_protocol_ops.collect_evidence('', conn=_FakeConn(device={'id': 'dev-1'}))

    def test_collect_payload_is_trimmed(self):
        conn = _FakeConn(device={
            'id': 'dev-1',
            'hostname': 'sw-core-1',
            'ip_address': '192.0.2.1',
            'platform': 'PlatformA',
            'password': 'secret',
        })
        with mock.patch(
            'netops.engine.services.topology_protocol_service.collect_protocol_evidence',
            return_value={
                'success': True,
                'observations_count': 5,
                'protocols': ['ospf', 'bgp'],
                'categories': [
                    {'key': 'ospf', 'success': True, 'count': 3, 'parse_status': 'ok'},
                    {'key': 'bgp', 'success': False, 'count': 0, 'parse_status': 'failed'},
                    'junk',
                ],
                'raw_output': 'show run',
            },
        ) as collect:
            payload = topology_protocol_ops.collect_evidence('dev-1', conn=conn)
        self.assertTrue(collect.called)
        self.assertEqual(payload['observations_count'], 5)
        self.assertEqual(payload['protocols'], ['ospf', 'bgp'])
        self.assertEqual(len(payload['categories']), 2)
        self.assertEqual(payload['device']['hostname'], 'sw-core-1')
        self.assertNotIn('password', payload['device'])
        self.assertNotIn('raw_output', payload)

    def test_engine_failure_becomes_runtime_error(self):
        conn = _FakeConn(device={'id': 'dev-1'})
        with mock.patch(
            'netops.engine.services.topology_protocol_service.collect_protocol_evidence',
            side_effect=ConnectionError('boom'),
        ):
            with self.assertRaises(RuntimeError):
                topology_protocol_ops.collect_evidence('dev-1', conn=conn)

    def test_engine_unsuccessful_result_rejected(self):
        conn = _FakeConn(device={'id': 'dev-1'})
        with mock.patch(
            'netops.engine.services.topology_protocol_service.collect_protocol_evidence',
            return_value={'success': False, 'error': 'ssh failed'},
        ):
            with self.assertRaises(RuntimeError):
                topology_protocol_ops.collect_evidence('dev-1', conn=conn)


class TopologyProtocolViewTests(SimpleTestCase):
    def test_evidence_view_passes_query_params(self):
        with mock.patch.object(
            monitoring_views, 'engine_connection',
            return_value=mock.MagicMock(__enter__=mock.Mock(return_value=_FakeConn()),
                                        __exit__=mock.Mock(return_value=False)),
        ), mock.patch.object(
            topology_protocol_ops, 'list_evidence',
            return_value={'items': [], 'total': 0},
        ) as list_evidence:
            response = TopologyViewSet().protocol_evidence(
                _request({'protocol': 'ospf'}),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list_evidence.call_args.args[0], {'protocol': 'ospf'})

    def test_collect_requires_manage_permission(self):
        with mock.patch.object(monitoring_views, '_require_permission') as required, \
                mock.patch.object(
                    monitoring_views, 'engine_connection',
                    return_value=mock.MagicMock(
                        __enter__=mock.Mock(return_value=_FakeConn(device={'id': 'dev-1'})),
                        __exit__=mock.Mock(return_value=False),
                    ),
                ), mock.patch.object(
                    topology_protocol_ops, 'collect_evidence',
                    return_value={
                        'success': True,
                        'device': {'id': 'dev-1', 'hostname': 'sw-core-1'},
                        'observations_count': 2,
                        'protocols': ['ospf'],
                        'categories': [],
                    },
                ), mock.patch.object(monitoring_views, 'mirror_event') as mirror:
            response = TopologyViewSet().collect_protocol_evidence(
                _request(method='POST'), device_id='dev-1',
            )
        required.assert_called_once()
        self.assertEqual(required.call_args.args[1], 'netops.topology.manage')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(mirror.call_args.kwargs['resource_id'], 'dev-1')

    def test_collect_failure_writes_event_and_reraises(self):
        with mock.patch.object(monitoring_views, '_require_permission'), \
                mock.patch.object(
                    monitoring_views, 'engine_connection',
                    return_value=mock.MagicMock(
                        __enter__=mock.Mock(return_value=_FakeConn(device={'id': 'dev-1'})),
                        __exit__=mock.Mock(return_value=False),
                    ),
                ), mock.patch.object(
                    topology_protocol_ops, 'collect_evidence',
                    side_effect=RuntimeError('failed'),
                ), mock.patch.object(monitoring_views, 'mirror_failure') as failure:
            with self.assertRaises(NetopsEngineError):
                TopologyViewSet().collect_protocol_evidence(
                    _request(method='POST'), device_id='dev-1',
                )
        self.assertTrue(failure.called)
