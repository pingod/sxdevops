"""单条官方 URL 导入的单元测试（不访问 nexora 数据库、不发起外网请求）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import ingestion
from netops.knowledge.views import KnowledgeIngestionImportViewSet


class _EngineError(ValueError):
    def __init__(self, code, message='engine failure', status_code=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _request(method='POST', data=None, query_params=None):
    return SimpleNamespace(
        method=method,
        data=data or {},
        query_params=query_params or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _base_payload(**overrides):
    payload = {
        'url': 'https://docs.example.test/guide/a',
        'vendor': 'Example',
        'product_family': 'ExampleOS',
        'version_scope': {'primary': '10.1', 'compatibility': '10.0'},
        'terms_review_status': 'approved',
    }
    payload.update(overrides)
    return payload


def _engine_result(**overrides):
    result = {
        'success': True,
        'replayed': False,
        'continuation_required': True,
        'published': False,
        'merged': False,
        'job': {'id': 'job-1', 'execution_state': 'running', 'phase': 'fetched'},
        'source': {
            'id': 'source-1',
            'name': 'Example guide',
            'canonical_url': 'https://docs.example.test/guide/a',
            'tenant_id': 'tenant-1',
        },
        'version': {
            'id': 'version-1',
            'version_no': 1,
            'content_hash': 'a' * 64,
            'byte_size': 1024,
            'status': 'fetched',
            'original_content': 'RAW-BODY-SHOULD-NOT-LEAK',
            'tenant_id': 'tenant-1',
            'created_at': '2026-12-03T00:00:00+00:00',
        },
        'document': {
            'id': 'doc-1',
            'document_id': 'doc-1',
            'tenant_id': 'tenant-1',
            'status': 'draft',
            'lifecycle_status': 'draft',
            'created_at': '2026-12-03T00:00:00+00:00',
            'original_content': 'SHOULD-NOT-LEAK',
        },
        'document_version': {
            'id': 'dv-1', 'version_no': 1, 'content_hash': 'a' * 64,
            'byte_size': 1024, 'status': 'fetched', 'tenant_id': 'tenant-1',
            'document_kind': 'official_manual',
        },
        'document_version_decision': 'new_version',
        'publication': None,
        'fetch': {
            'final_url': 'https://docs.example.test/guide/a',
            'status_code': 200,
            'content_type': 'text/html',
            'bytes_read': 1024,
            'resolved_addresses': ['203.0.113.10'],
            'redirect_chain': ['https://docs.example.test/'],
            'not_modified': False,
        },
        'policy': {'robots': {'host': 'docs.example.test', 'outcome': 'allowed'}},
        'source_observation': {'id': 'obs-1', 'outcome': 'changed', 'tenant_id': 'tenant-1'},
        'error': None,
    }
    result.update(overrides)
    return result


class OfficialUrlRouteTests(SimpleTestCase):
    def test_route_is_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-url'),
            '/api/netops/knowledge/ingestion/official-url/',
        )

    def test_permission_is_manage(self):
        self.assertEqual(
            KnowledgeIngestionImportViewSet.rbac_permissions['official_url'],
            'netops.knowledge.manage',
        )


class ImportOfficialUrlTests(SimpleTestCase):
    def test_engine_call_is_trimmed_and_policy_enforced(self):
        data = _base_payload(
            url='  https://docs.example.test/guide/a  ',
            source_kind='Product_Page',
            name='  ',
            publish_to_knowledge_base='true',
            max_retries='2',
        )
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.import_single_official_url.return_value = _engine_result()
            ingestion.import_official_url(data, {'id': 'user-1'})
        args, kwargs = engine.return_value.import_single_official_url.call_args
        payload = args[1]
        self.assertEqual(args[0], {'id': 'user-1'})
        self.assertTrue(kwargs['operational_policy'])
        self.assertEqual(payload['url'], 'https://docs.example.test/guide/a')
        self.assertEqual(payload['source_kind'], 'product_page')
        self.assertEqual(payload['name'], '')
        self.assertEqual(payload['max_retries'], 2)
        self.assertTrue(payload['publish_to_knowledge_base'])

    def test_flat_version_scope_keys_are_supported(self):
        data = _base_payload()
        data.pop('version_scope')
        data['version_scope_primary'] = '10.1'
        data['version_scope_compatibility'] = '10.0'
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.import_single_official_url.return_value = _engine_result()
            ingestion.import_official_url(data, {'id': 'user-1'})
        payload = engine.return_value.import_single_official_url.call_args[0][1]
        self.assertEqual(
            payload['version_scope'], {'primary': '10.1', 'compatibility': '10.0'}
        )

    def test_requires_url_vendor_and_family(self):
        for field in ('url', 'vendor', 'product_family'):
            data = _base_payload()
            data.pop(field)
            with self.assertRaises(ValueError) as ctx:
                ingestion.import_official_url(data, {'id': 'user-1'})
            self.assertIn(field, str(ctx.exception))

    def test_requires_complete_version_scope(self):
        data = _base_payload(version_scope={'primary': '10.1'})
        with self.assertRaises(ingestion.IngestionError) as ctx:
            ingestion.import_official_url(data, {'id': 'user-1'})
        self.assertIn('version_scope', str(ctx.exception))

    def test_requires_terms_review(self):
        data = _base_payload()
        data.pop('terms_review_status')
        with self.assertRaises(ValueError) as ctx:
            ingestion.import_official_url(data, {'id': 'user-1'})
        self.assertIn('terms_review_status', str(ctx.exception))

    def test_result_is_projected_without_internal_fields(self):
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.import_single_official_url.return_value = _engine_result()
            result = ingestion.import_official_url(_base_payload(), {'id': 'user-1'})
        self.assertTrue(result['success'])
        self.assertIsNone(result['publication'])
        self.assertNotIn('tenant_id', result['source'])
        self.assertNotIn('original_content', result['version'])
        self.assertNotIn('tenant_id', result['version'])
        self.assertNotIn('tenant_id', result['document'])
        self.assertNotIn('original_content', result['document'])
        self.assertNotIn('resolved_addresses', result['fetch'])
        self.assertNotIn('redirect_chain', result['fetch'])
        self.assertNotIn('policy', result)
        self.assertNotIn('tenant_id', result['source_observation'])
        self.assertEqual(result['document_version_decision'], 'new_version')

    def test_publication_is_projected(self):
        result = _engine_result(
            published=True,
            continuation_required=False,
            publication={
                'published': True,
                'replayed': False,
                'document_id': 'doc-1',
                'storage_document_id': 'internal-storage',
                'name': 'Example guide',
                'chunk_count': 12,
                'content_hash': 'a' * 64,
                'parser_name': 'html',
                'parser_version': '1.0',
                'cleaner_name': 'html-cleaner',
                'cleaner_version': '1',
            },
        )
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.import_single_official_url.return_value = result
            payload = ingestion.import_official_url(
                _base_payload(publish_to_knowledge_base=True), {'id': 'user-1'}
            )
        publication = payload['publication']
        self.assertTrue(publication['published'])
        self.assertEqual(publication['chunk_count'], 12)
        self.assertNotIn('storage_document_id', publication)
        self.assertNotIn('name', publication)

    def test_failed_import_keeps_error_code_label(self):
        result = _engine_result(
            success=False,
            continuation_required=False,
            version=None,
            error={
                'code': 'OFFICIAL_URL_NOT_ALLOWLISTED',
                'safe_message': 'not allowlisted',
                'phase': 'scoped',
                'retryable': False,
            },
        )
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.import_single_official_url.return_value = result
            payload = ingestion.import_official_url(_base_payload(), {'id': 'user-1'})
        self.assertFalse(payload['success'])
        self.assertEqual(payload['error']['code'], 'OFFICIAL_URL_NOT_ALLOWLISTED')
        self.assertEqual(payload['error']['code_label'], '该官方 URL 不在官方来源白名单内。')


class ImportOfficialUrlErrorTests(SimpleTestCase):
    def test_allowlist_rejection_is_translated(self):
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.OfficialUrlImportError = _EngineError
            engine.return_value.import_single_official_url.side_effect = _EngineError(
                'OFFICIAL_URL_NOT_ALLOWLISTED', status_code=403
            )
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_url(_base_payload(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn('白名单', str(ctx.exception))
        self.assertNotIn('engine failure', str(ctx.exception))

    def test_terms_review_rejection_is_translated(self):
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.OfficialUrlImportError = _EngineError
            engine.return_value.import_single_official_url.side_effect = _EngineError(
                'IMPORT_TERMS_REVIEW_REQUIRED', status_code=403
            )
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_url(_base_payload(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn('条款复核', str(ctx.exception))

    def test_source_state_conflict_is_preserved(self):
        with mock.patch.object(ingestion, '_official_url_engine') as engine:
            engine.return_value.OfficialUrlImportError = _EngineError
            engine.return_value.import_single_official_url.side_effect = _EngineError(
                'SOURCE_NOT_COLLECTABLE', status_code=409
            )
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_url(_base_payload(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 409)


class ImportOfficialUrlViewTests(SimpleTestCase):
    def _view(self, payload):
        view = KnowledgeIngestionImportViewSet()
        view.request = _request('POST', payload)
        view.format_kwarg = None
        view.kwargs = {}
        view.action = 'official_url'
        return view

    def test_returns_202_when_continuation_required(self):
        view = self._view(_base_payload())
        with mock.patch.object(ingestion, '_official_url_engine') as engine, \
                mock.patch('netops.knowledge.views.mirror_event') as mirror, \
                mock.patch.object(
                    KnowledgeIngestionImportViewSet, 'netops_user',
                    return_value={'id': 'user-1'},
                ):
            engine.return_value.import_single_official_url.return_value = _engine_result()
            response = view.official_url(view.request)
        self.assertEqual(response.status_code, 202)
        self.assertTrue(response.data['success'])
        self.assertEqual(mirror.call_args.kwargs['action'], 'knowledge.ingestion.official_url')

    def test_returns_200_when_already_complete(self):
        view = self._view(_base_payload(publish_to_knowledge_base=True))
        with mock.patch.object(ingestion, '_official_url_engine') as engine, \
                mock.patch('netops.knowledge.views.mirror_event'), \
                mock.patch.object(
                    KnowledgeIngestionImportViewSet, 'netops_user',
                    return_value={'id': 'user-1'},
                ):
            engine.return_value.import_single_official_url.return_value = _engine_result(
                continuation_required=False, published=True
            )
            response = view.official_url(view.request)
        self.assertEqual(response.status_code, 200)

    def test_returns_502_with_error_body_when_import_failed(self):
        view = self._view(_base_payload())
        failed = _engine_result(
            success=False,
            continuation_required=False,
            error={'code': 'OUTBOUND_TIMEOUT', 'safe_message': 'timeout'},
        )
        with mock.patch.object(ingestion, '_official_url_engine') as engine, \
                mock.patch('netops.knowledge.views.mirror_event') as mirror, \
                mock.patch.object(
                    KnowledgeIngestionImportViewSet, 'netops_user',
                    return_value={'id': 'user-1'},
                ):
            engine.return_value.import_single_official_url.return_value = failed
            response = view.official_url(view.request)
        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.data['success'])
        self.assertEqual(response.data['error']['code'], 'OUTBOUND_TIMEOUT')
        self.assertEqual(mirror.call_args.kwargs['result'], 'failure')

    def test_preflight_error_maps_to_permission_denied(self):
        from rest_framework.exceptions import PermissionDenied

        view = self._view(_base_payload())
        with mock.patch.object(ingestion, '_official_url_engine') as engine, \
                mock.patch.object(
                    KnowledgeIngestionImportViewSet, 'netops_user',
                    return_value={'id': 'user-1'},
                ):
            engine.return_value.OfficialUrlImportError = _EngineError
            engine.return_value.import_single_official_url.side_effect = _EngineError(
                'OFFICIAL_URL_NOT_ALLOWLISTED', status_code=403
            )
            with self.assertRaises(PermissionDenied):
                view.official_url(view.request)
