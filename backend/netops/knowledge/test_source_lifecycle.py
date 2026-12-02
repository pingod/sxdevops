"""知识来源版本 / 刷新观测 / 刷新状态的单元测试（不访问 nexora 数据库）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import sources
from netops.knowledge.views import KnowledgeSourceViewSet


def _version(**overrides):
    values = {
        'id': 'version-1',
        'source_version_id': 'version-1',
        'source_registry_id': 'source-1',
        'document_id': 'doc-1',
        'tenant_id': 'tenant-1',
        'version_no': 3,
        'fetched_at': '2026-12-02T08:00:00+00:00',
        'content_hash': 'a' * 64,
        'byte_size': 2048,
        'parser_name': 'html',
        'parser_version': '1.0',
        'source_etag': '"etag-1"',
        'source_last_modified': 'Wed, 02 Dec 2026 08:00:00 GMT',
        'fetch_url': 'https://docs.example.test/a',
        'response_content_type': 'text/html',
        'http_status': 200,
        'verification_method': 'sha256',
        'error_code': '',
        'status': 'fetched',
        'original_content': 'RAW-BODY-SHOULD-NOT-LEAK',
        'normalized_content': 'NORMALIZED-SHOULD-NOT-LEAK',
        'created_at': '2026-12-02T08:00:01+00:00',
    }
    values.update(overrides)
    return values


def _observation(**overrides):
    values = {
        'id': 'obs-1',
        'tenant_id': 'tenant-1',
        'source_registry_id': 'source-1',
        'source_version_id': 'version-1',
        'checked_at': '2026-12-02T09:00:00+00:00',
        'request_method': 'GET',
        'http_status': 200,
        'outcome': 'changed',
        'content_hash': 'b' * 64,
        'byte_size': 1024,
        'source_etag': '"etag-2"',
        'source_last_modified': '',
        'fetch_url': 'https://docs.example.test/a',
        'response_content_type': 'text/html',
        'error_code': '',
        'error': {'message': 'SHOULD-NOT-LEAK'},
        'metadata': {'internal': 'SHOULD-NOT-LEAK'},
        'observation_count': 2,
        'detection_type': 'version_updated',
        'replacement_url': '',
        'version_signal': {'signal': 'etag'},
        'created_at': '2026-12-02T09:00:01+00:00',
    }
    values.update(overrides)
    return values


class SourceLifecycleRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-source-versions', args=['s-1']),
            '/api/netops/knowledge/sources/s-1/versions/',
        )
        self.assertEqual(
            reverse('netops-knowledge-source-refresh-observations', args=['s-1']),
            '/api/netops/knowledge/sources/s-1/refresh-observations/',
        )
        self.assertEqual(
            reverse('netops-knowledge-source-refresh-status', args=['s-1']),
            '/api/netops/knowledge/sources/s-1/refresh-status/',
        )

    def test_permissions_are_read_only(self):
        mapping = KnowledgeSourceViewSet.rbac_permissions
        for action in ('versions', 'refresh_observations', 'refresh_status'):
            self.assertEqual(mapping[action], 'netops.knowledge.view')


class SourceVersionTests(SimpleTestCase):
    def test_versions_are_paginated_and_projected(self):
        rows = [_version(id=f'version-{index}', fetched_at=f'2026-12-0{index}T00:00:00+00:00')
                for index in range(1, 4)]
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_versions.return_value = rows
            payload = sources.list_versions(
                's-1', {'page': '2', 'page_size': '1'}, {'id': 'user-1'}
            )
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['page'], 2)
        self.assertEqual(payload['page_size'], 1)
        self.assertEqual(payload['offset'], 1)
        self.assertEqual([item['id'] for item in payload['items']], ['version-2'])

    def test_versions_project_whitelist_only(self):
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_versions.return_value = [_version()]
            payload = sources.list_versions('s-1', {}, {'id': 'user-1'})
        item = payload['items'][0]
        self.assertEqual(set(item), set(sources.VERSION_FIELDS))
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('original_content', item)
        self.assertNotIn('normalized_content', item)
        self.assertEqual(item['source_registry_id'], 'source-1')
        self.assertEqual(item['byte_size'], 2048)

    def test_versions_sort_asc_keeps_empty_last(self):
        rows = [
            _version(id='b', fetched_at='2026-12-02T00:00:00+00:00'),
            _version(id='empty', fetched_at=None),
            _version(id='a', fetched_at='2026-12-01T00:00:00+00:00'),
        ]
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_versions.return_value = rows
            payload = sources.list_versions(
                's-1', {'sort_order': 'asc'}, {'id': 'user-1'}
            )
        self.assertEqual([item['id'] for item in payload['items']], ['a', 'b', 'empty'])

    def test_versions_sort_by_byte_size_is_numeric(self):
        rows = [
            _version(id='big', byte_size=900),
            _version(id='small', byte_size=100),
        ]
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_versions.return_value = rows
            payload = sources.list_versions(
                's-1', {'sort_by': 'byte_size', 'sort_order': 'asc'}, {'id': 'user-1'}
            )
        self.assertEqual([item['id'] for item in payload['items']], ['small', 'big'])

    def test_versions_reject_unknown_sort_field(self):
        with self.assertRaises(ValueError):
            sources.list_versions('s-1', {'sort_by': 'tenant_id'}, {'id': 'user-1'})
        with self.assertRaises(ValueError):
            sources.list_versions('s-1', {'sort_order': 'sideways'}, {'id': 'user-1'})

    def test_versions_reject_out_of_range_page(self):
        with self.assertRaises(ValueError):
            sources.list_versions('s-1', {'page': '0'}, {'id': 'user-1'})
        with self.assertRaises(ValueError):
            sources.list_versions('s-1', {'page_size': '101'}, {'id': 'user-1'})
        with self.assertRaises(ValueError):
            sources.list_versions('s-1', {'page': 'abc'}, {'id': 'user-1'})


class SourceRefreshObservationTests(SimpleTestCase):
    def test_observations_bound_limit_and_page_size(self):
        rows = [_observation(id=f'obs-{index}') for index in range(1, 4)]
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_refresh_observations.return_value = rows
            payload = sources.list_refresh_observations(
                's-1', {'limit': '2', 'page_size': '50'}, {'id': 'user-1'}
            )
        engine.return_value.list_source_refresh_observations.assert_called_once_with(
            's-1', {'id': 'user-1'}, limit=2
        )
        self.assertEqual(payload['page_size'], 2)
        self.assertEqual(payload['limit'], 2)
        self.assertEqual(len(payload['items']), 2)

    def test_observations_project_whitelist_only(self):
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_refresh_observations.return_value = [
                _observation()
            ]
            payload = sources.list_refresh_observations('s-1', {}, {'id': 'user-1'})
        item = payload['items'][0]
        self.assertEqual(set(item), set(sources.OBSERVATION_FIELDS))
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('metadata', item)
        self.assertNotIn('error', item)
        self.assertEqual(item['detection_type'], 'version_updated')
        self.assertEqual(item['observation_count'], 2)

    def test_observations_default_limit(self):
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_refresh_observations.return_value = []
            payload = sources.list_refresh_observations('s-1', {}, {'id': 'user-1'})
        engine.return_value.list_source_refresh_observations.assert_called_once_with(
            's-1', {'id': 'user-1'}, limit=50
        )
        self.assertEqual(payload['total'], 0)
        self.assertEqual(payload['page'], 1)

    def test_observations_reject_out_of_range_limit(self):
        with self.assertRaises(ValueError):
            sources.list_refresh_observations(
                's-1', {'limit': '201'}, {'id': 'user-1'}
            )
        with self.assertRaises(ValueError):
            sources.list_refresh_observations(
                's-1', {'limit': '0'}, {'id': 'user-1'}
            )


class SourceRefreshStatusTests(SimpleTestCase):
    def test_refresh_status_projects_whitelist(self):
        engine_payload = {
            'source_id': 'source-1',
            'tenant_id': 'tenant-1',
            'registry_status': 'active',
            'validation_status': 'valid',
            'fetch_enabled': True,
            'freshness_status': 'attention',
            'last_checked_at': '2026-12-02T09:00:00+00:00',
            'last_outcome': 'changed',
            'last_detection_type': 'replacement',
            'last_error_code': '',
            'last_content_hash': 'b' * 64,
            'last_source_version_id': 'version-1',
            'last_http_status': 200,
            'observation_count': 4,
            'counts': {'changed': 1},
            'latest_version': {'id': 'version-1', 'byte_size': 1024},
            'internal_note': 'SHOULD-NOT-LEAK',
        }
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.get_source_refresh_status.return_value = engine_payload
            payload = sources.refresh_status('source-1', {'id': 'user-1'})
        self.assertEqual(set(payload), set(sources.REFRESH_STATUS_FIELDS))
        self.assertNotIn('tenant_id', payload)
        self.assertNotIn('internal_note', payload)
        self.assertEqual(payload['freshness_status'], 'attention')
        self.assertEqual(payload['observation_count'], 4)

    def test_refresh_status_handles_empty_engine_payload(self):
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.get_source_refresh_status.return_value = {}
            payload = sources.refresh_status('source-1', {'id': 'user-1'})
        self.assertEqual(set(payload), set(sources.REFRESH_STATUS_FIELDS))
        self.assertIsNone(payload['latest_version'])


class SourceLifecycleErrorTests(SimpleTestCase):
    def test_engine_not_found_propagates(self):
        error = ValueError('Source was not found')
        error.status_code = 404
        with mock.patch.object(sources, '_engine') as engine:
            engine.return_value.list_source_versions.side_effect = error
            with self.assertRaises(ValueError):
                sources.list_versions('missing', {}, {'id': 'user-1'})

    def test_view_translates_engine_not_found(self):
        from rest_framework.exceptions import NotFound

        error = ValueError('Source was not found')
        error.status_code = 404
        request = SimpleNamespace(
            method='GET',
            query_params={},
            data={},
            user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
        )
        view = KnowledgeSourceViewSet()
        view.request = request
        view.format_kwarg = None
        view.kwargs = {}
        with mock.patch.object(sources, '_engine') as engine, \
                mock.patch.object(KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}):
            engine.return_value.get_source_refresh_status.side_effect = error
            with self.assertRaises(NotFound):
                view.refresh_status(request, pk='missing')
