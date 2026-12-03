"""知识来源手动抓取与版本登记的单元测试（不访问 nexora 数据库、不发外网请求）。"""
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import source_collect_ops
from netops.knowledge.views import KnowledgeSourceViewSet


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


def _view(method='POST'):
    view = KnowledgeSourceViewSet()
    view.request = _request(method=method)
    view.format_kwarg = None
    view.kwargs = {}
    view.action = 'fetch' if method == 'POST' else 'versions'
    return view


def _collect_payload(**overrides):
    payload = {
        'source_id': 'source-1',
        'fetch': {
            'final_url': 'https://docs.example.test/a',
            'status_code': 200,
            'content_type': 'text/html',
            'redirect_chain': ['https://docs.example.test/'],
            'resolved_addresses': ['203.0.113.10'],
            'bytes_read': 4096,
            'elapsed_ms': 120,
            'source_etag': '"etag-1"',
            'source_last_modified': '',
            'not_modified': False,
        },
        'version': {
            'id': 'version-9',
            'source_registry_id': 'source-1',
            'tenant_id': 'tenant-1',
            'version_no': 2,
            'content_hash': 'a' * 64,
            'byte_size': 4096,
            'parser_name': 'html',
            'parser_version': '1.0.0',
            'status': 'fetched',
            'original_content': 'RAW-BODY-SHOULD-NOT-LEAK',
            'normalized_content': 'NORMALIZED-SHOULD-NOT-LEAK',
            'metadata': {'source_manifest': {'raw_content': {'path': '/tmp/x'}}},
            'deduplicated': False,
            'refresh_observation_id': 'obs-1',
            'detection_type': 'version_updated',
            'idempotency': {'decision': 'new_version', 'replayed': False},
        },
        'policy': {
            'robots': {
                'policy': 'respect',
                'outcome': 'allowed',
                'allowed': True,
                'error_code': '',
                'status_code': 200,
                'bytes_read': 64,
                'review_required': False,
                'user_agent': 'NexoraKnowledgeEngine/2.0',
                'host': 'docs.example.test',
                'path': '/robots.txt',
            }
        },
        'refresh': {
            'outcome': 'changed',
            'content_hash': 'a' * 64,
            'source_version_id': 'version-9',
            'observation_id': 'obs-1',
            'detection_type': 'version_updated',
            'replacement_url': '',
            'change_application': None,
        },
    }
    payload.update(overrides)
    return payload


class SourceCollectPermissionTests(SimpleTestCase):
    def test_permissions_split_read_and_manage(self):
        mapping = KnowledgeSourceViewSet.rbac_permissions
        self.assertEqual(mapping['fetch'], 'netops.knowledge.manage')
        self.assertEqual(mapping['versions'], 'netops.knowledge.view')


class CollectSourceTests(SimpleTestCase):
    def test_default_method_is_get(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.return_value = _collect_payload()
            source_collect_ops.collect_source('source-1', {}, {'id': 'user-1'})
        args, kwargs = engine.return_value.collect_source.call_args
        self.assertEqual(args[0], 'source-1')
        self.assertEqual(args[1], {'method': 'GET'})
        self.assertEqual(kwargs['operational_policy'], True)

    def test_method_is_normalized_to_upper(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.return_value = _collect_payload()
            source_collect_ops.collect_source('source-1', {'method': 'head'}, {'id': 'user-1'})
        self.assertEqual(
            engine.return_value.collect_source.call_args[0][1], {'method': 'HEAD'}
        )

    def test_unsupported_method_is_rejected_before_engine(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
                source_collect_ops.collect_source('source-1', {'method': 'POST'}, {'id': 'u'})
        engine.return_value.collect_source.assert_not_called()
        self.assertIn('GET 或 HEAD', str(ctx.exception))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_result_is_projected_without_addresses_or_body(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.return_value = _collect_payload()
            payload = source_collect_ops.collect_source('source-1', {}, {'id': 'user-1'})
        self.assertNotIn('resolved_addresses', payload['fetch'])
        self.assertNotIn('redirect_chain', payload['fetch'])
        self.assertNotIn('user_agent', payload['robots'])
        self.assertNotIn('host', payload['robots'])
        self.assertNotIn('bytes_read', payload['robots'])
        version = payload['version']
        self.assertNotIn('tenant_id', version)
        self.assertNotIn('original_content', version)
        self.assertNotIn('normalized_content', version)
        self.assertNotIn('metadata', version)
        self.assertEqual(version['id'], 'version-9')
        self.assertEqual(version['status_label'], '已抓取')
        self.assertEqual(version['idempotency_decision'], 'new_version')
        self.assertEqual(payload['fetch']['bytes_read'], 4096)

    def test_not_modified_keeps_version_empty(self):
        payload = _collect_payload(version=None)
        payload['fetch']['not_modified'] = True
        payload['refresh'] = {
            'outcome': 'not_modified',
            'content_hash': 'a' * 64,
            'source_version_id': 'version-1',
            'observation_id': 'obs-2',
            'detection_type': 'none',
            'change_application': None,
        }
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.return_value = payload
            result = source_collect_ops.collect_source('source-1', {}, {'id': 'user-1'})
        self.assertIsNone(result['version'])
        self.assertEqual(result['refresh']['outcome'], 'not_modified')
        self.assertTrue(result['fetch']['not_modified'])

    def test_removed_change_application_is_projected(self):
        payload = _collect_payload(version=None)
        payload['refresh']['outcome'] = 'changed'
        payload['refresh']['collection_outcome'] = 'failed'
        payload['refresh']['error_code'] = 'OFFICIAL_SOURCE_REMOVED'
        payload['refresh']['detection_type'] = 'removed'
        payload['refresh']['change_application'] = {
            'source_id': 'source-1',
            'applied': True,
            'detection_type': 'removed',
            'action_id': 'v1change-obs-1',
            'action_status': 'applied',
            'error_code': '',
            'documents_quarantined': 3,
            'document_errors': [{'message': 'SHOULD-NOT-LEAK'}],
        }
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.return_value = payload
            result = source_collect_ops.collect_source('source-1', {}, {'id': 'user-1'})
        application = result['refresh']['change_application']
        self.assertNotIn('document_errors', application)
        self.assertNotIn('source_id', application)
        self.assertTrue(application['applied'])
        self.assertEqual(application['documents_quarantined'], 3)


class CollectSourceErrorTests(SimpleTestCase):
    def _assert_translated(self, code, status, fragment):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.collect_source.side_effect = _EngineError(
                code, status_code=status
            )
            with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
                source_collect_ops.collect_source('source-1', {}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, status)
        self.assertEqual(ctx.exception.code, code)
        self.assertIn(fragment, str(ctx.exception))
        self.assertNotIn('engine failure', str(ctx.exception))

    def test_robots_denial_is_forbidden(self):
        self._assert_translated('ROBOTS_DISALLOWED', 403, 'robots')

    def test_unvalidated_source_is_conflict(self):
        self._assert_translated('OUTBOUND_SOURCE_NOT_VALIDATED', 409, '尚未通过校验')

    def test_client_error_is_bad_gateway(self):
        self._assert_translated('OUTBOUND_HTTP_4XX', 502, '客户端错误')

    def test_timeout_is_gateway_timeout(self):
        self._assert_translated('OUTBOUND_TIMEOUT', 504, '超时')

    def test_too_large_is_413(self):
        self._assert_translated('OUTBOUND_RESPONSE_TOO_LARGE', 413, '体积')

    def test_unknown_code_uses_default_message(self):
        self._assert_translated('SOMETHING_NEW', 502, '知识来源抓取或版本登记失败')


class RegisterVersionTests(SimpleTestCase):
    def test_requires_hash_or_content(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1', {'parser_name': 'html', 'parser_version': '1.0'}, {'id': 'u'}
            )
        self.assertIn('content_hash 或 content', str(ctx.exception))

    def test_rejects_malformed_hash(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1',
                {'content_hash': 'XYZ', 'parser_name': 'html', 'parser_version': '1.0'},
                {'id': 'u'},
            )
        self.assertIn('SHA-256', str(ctx.exception))

    def test_requires_parser_pin(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1', {'content_hash': 'a' * 64}, {'id': 'u'}
            )
        self.assertIn('parser_name', str(ctx.exception))

    def test_rejects_unknown_field(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'a' * 64,
                    'parser_name': 'html',
                    'parser_version': '1.0',
                    'tenant_id': 'tenant-1',
                },
                {'id': 'u'},
            )
        self.assertIn('tenant_id', str(ctx.exception))

    def test_rejects_out_of_range_http_status(self):
        with self.assertRaises(ValueError):
            source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'a' * 64,
                    'parser_name': 'html',
                    'parser_version': '1.0',
                    'http_status': 700,
                },
                {'id': 'u'},
            )

    def test_rejects_unknown_status(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'a' * 64,
                    'parser_name': 'html',
                    'parser_version': '1.0',
                    'status': 'archived',
                },
                {'id': 'u'},
            )
        self.assertIn('版本状态', str(ctx.exception))

    def test_rejects_secret_metadata(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'a' * 64,
                    'parser_name': 'html',
                    'parser_version': '1.0',
                    'metadata': {'api_token': 'value'},
                },
                {'id': 'u'},
            )
        self.assertIn('密钥类字段', str(ctx.exception))

    def test_rejects_authorization_text_in_metadata(self):
        with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
            source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'a' * 64,
                    'parser_name': 'html',
                    'parser_version': '1.0',
                    'metadata': {'note': 'Bearer abc'},
                },
                {'id': 'u'},
            )
        self.assertIn('授权信息', str(ctx.exception))

    def test_payload_is_trimmed_and_forwarded(self):
        row = {
            'id': 'version-3',
            'source_registry_id': 'source-1',
            'tenant_id': 'tenant-1',
            'content_hash': 'a' * 64,
            'byte_size': 12,
            'parser_name': 'html',
            'parser_version': '1.0',
            'status': 'fetched',
            'deduplicated': True,
            'idempotency': {'decision': 'replay_same_url_same_content', 'replayed': True},
        }
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.record_source_version.return_value = row
            result = source_collect_ops.register_version(
                'source-1',
                {
                    'content_hash': 'A' * 64,
                    'parser_name': ' html ',
                    'parser_version': '1.0',
                    'http_status': '200',
                    'source_etag': '',
                    'fetched_at': '',
                },
                {'id': 'u'},
            )
        payload = engine.return_value.record_source_version.call_args[0][1]
        self.assertEqual(payload['content_hash'], 'a' * 64)
        self.assertEqual(payload['parser_name'], 'html')
        self.assertEqual(payload['http_status'], 200)
        self.assertEqual(payload['status'], 'fetched')
        self.assertNotIn('source_etag', payload)
        self.assertNotIn('fetched_at', payload)
        self.assertNotIn('content', payload)
        self.assertTrue(result['deduplicated'])
        self.assertEqual(result['idempotency_decision'], 'replay_same_url_same_content')
        self.assertNotIn('tenant_id', result)

    def test_content_and_hash_are_forwarded_together(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.record_source_version.return_value = {'id': 'v'}
            source_collect_ops.register_version(
                'source-1',
                {
                    'content': 'hello',
                    'content_hash': 'b' * 64,
                    'parser_name': 'text',
                    'parser_version': '1',
                },
                {'id': 'u'},
            )
        payload = engine.return_value.record_source_version.call_args[0][1]
        self.assertEqual(payload['content'], 'hello')
        self.assertEqual(payload['content_hash'], 'b' * 64)


class RegisterVersionErrorTests(SimpleTestCase):
    def test_inactive_source_is_conflict(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.record_source_version.side_effect = _EngineError(
                'SOURCE_NOT_ACTIVE', status_code=409
            )
            with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
                source_collect_ops.register_version(
                    'source-1',
                    {'content_hash': 'a' * 64, 'parser_name': 'h', 'parser_version': '1'},
                    {'id': 'u'},
                )
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn('已启用', str(ctx.exception))

    def test_missing_source_is_not_found(self):
        with mock.patch.object(source_collect_ops, '_engine') as engine:
            engine.return_value.record_source_version.side_effect = _EngineError(
                'SOURCE_NOT_FOUND', status_code=404
            )
            with self.assertRaises(source_collect_ops.SourceCollectFailure) as ctx:
                source_collect_ops.register_version(
                    'missing',
                    {'content_hash': 'a' * 64, 'parser_name': 'h', 'parser_version': '1'},
                    {'id': 'u'},
                )
        self.assertEqual(ctx.exception.status_code, 404)


class SourceCollectViewTests(SimpleTestCase):
    def test_fetch_translates_robots_denial_to_permission_denied(self):
        from rest_framework.exceptions import PermissionDenied

        with mock.patch.object(source_collect_ops, '_engine') as engine, \
                mock.patch.object(
                    KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}
                ):
            engine.return_value.collect_source.side_effect = _EngineError(
                'ROBOTS_DISALLOWED', status_code=403
            )
            view = _view('POST')
            with self.assertRaises(PermissionDenied):
                view.fetch(view.request, pk='source-1')

    def test_fetch_translates_missing_source_to_not_found(self):
        from rest_framework.exceptions import NotFound

        with mock.patch.object(source_collect_ops, '_engine') as engine, \
                mock.patch.object(
                    KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}
                ):
            engine.return_value.collect_source.side_effect = _EngineError(
                'SOURCE_NOT_FOUND', status_code=404
            )
            view = _view('POST')
            with self.assertRaises(NotFound):
                view.fetch(view.request, pk='missing')

    def test_fetch_requires_manage_on_post_versions(self):
        from rest_framework.exceptions import PermissionDenied

        view = _view('POST')
        view.action = 'versions'
        view.request.data = {'content_hash': 'a' * 64, 'parser_name': 'h', 'parser_version': '1'}
        with mock.patch('rbac.services.user_has_permissions', return_value=False):
            with self.assertRaises(PermissionDenied):
                view.versions(view.request, pk='source-1')

    def test_post_versions_registers_with_manage(self):
        row = {
            'id': 'version-5',
            'content_hash': 'a' * 64,
            'parser_name': 'html',
            'parser_version': '1.0',
            'status': 'fetched',
            'deduplicated': False,
        }
        view = _view('POST')
        view.action = 'versions'
        view.request.data = {
            'content_hash': 'a' * 64, 'parser_name': 'html', 'parser_version': '1.0',
        }
        with mock.patch.object(source_collect_ops, '_engine') as engine, \
                mock.patch('rbac.services.user_has_permissions', return_value=True), \
                mock.patch('netops.knowledge.views.mirror_event') as mirror, \
                mock.patch.object(
                    KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}
                ):
            engine.return_value.record_source_version.return_value = row
            response = view.versions(view.request, pk='source-1')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['id'], 'version-5')
        mirror.assert_called_once()
        self.assertEqual(mirror.call_args.kwargs['action'], 'knowledge.source.version.register')

    def test_get_versions_still_lists(self):
        view = _view('GET')
        view.action = 'versions'
        view.request.query_params = {'page': '1'}
        with mock.patch('netops.knowledge.views.sources.list_versions', return_value={
            'items': [], 'total': 0,
        }) as listed, mock.patch.object(
            KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}
        ):
            response = view.versions(view.request, pk='source-1')
        self.assertEqual(response.data['total'], 0)
        listed.assert_called_once()

    def test_fetch_mirrors_event(self):
        view = _view('POST')
        with mock.patch.object(source_collect_ops, '_engine') as engine, \
                mock.patch('netops.knowledge.views.mirror_event') as mirror, \
                mock.patch.object(
                    KnowledgeSourceViewSet, 'netops_user', return_value={'id': 'user-1'}
                ):
            engine.return_value.collect_source.return_value = _collect_payload()
            response = view.fetch(view.request, pk='source-1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['version']['id'], 'version-9')
        self.assertEqual(mirror.call_args.kwargs['action'], 'knowledge.source.fetch')
