"""知识导入作业与企业 SOP / 本地官方文件导入的单元测试（不访问 nexora 数据库）。"""
import io
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops.knowledge import ingestion
from netops.knowledge.views import (
    KnowledgeIngestionImportViewSet,
    KnowledgeIngestionJobViewSet,
)


def _request(data=None, params=None, method='GET', files=None):
    return SimpleNamespace(
        method=method,
        query_params=params or {},
        data=data or {},
        FILES=files or {},
        user=SimpleNamespace(username='tester', get_username=lambda: 'tester'),
    )


def _upload(name='sop.md', content=b'# SOP\n\nswitch reload procedure', content_type='text/markdown'):
    return SimpleNamespace(
        name=name,
        size=len(content),
        content_type=content_type,
        read=lambda *args, **kwargs: content,
    )


def _job_row(**overrides):
    values = {
        'id': 'ing_demo0001',
        'tenant_id': 'tenant-default',
        'job_kind': 'document_import',
        'idempotency_key': 'enterprise-sop:abc',
        'scope_fingerprint': 'fp-demo',
        'status': 'running',
        'lifecycle_status': 'running',
        'execution_state': 'running',
        'phase': 'fetched',
        'phase_started_at': '2026-12-02T00:00:00Z',
        'started_at': '2026-12-02T00:00:00Z',
        'finished_at': None,
        'created_at': '2026-12-02T00:00:00Z',
        'updated_at': '2026-12-02T00:01:00Z',
        'retry_of_job_id': '',
        'total_count': 1,
        'processed_count': 0,
        'parsed_count': 0,
        'failed_count': 0,
        'succeeded_count': 0,
        'skipped_count': 0,
        'retryable_failed_count': 0,
        'error_count': 0,
        'progress_percent': 0.0,
        'retry_count': 0,
        'max_retries': 1,
        'attempt_no': 1,
        'next_retry_at': None,
        'last_error_code': '',
        'last_error_at': None,
        'cancel_requested_at': None,
        'cancelled_at': None,
        'lease_held': True,
        'lease_owner': '',
        'fencing_token': '',
        'cancellation_reason': '',
        'errors': [],
        'phase_history': [
            {'before': 'accepted', 'after': 'scoped', 'actor': 'worker', 'created_at': '2026-12-02T00:00:10Z'},
            {'before': 'scoped', 'after': 'fetched', 'actor': 'worker', 'created_at': '2026-12-02T00:00:20Z'},
        ],
        'audit_events': [
            {'event_type': 'job_created', 'attempt_no': 0, 'created_at': '2026-12-02T00:00:00Z', 'tenant_id': 'tenant-default'},
        ],
    }
    values.update(overrides)
    return values


class _FakeJob:
    def __init__(self, row):
        self._row = dict(row)

    def to_public_dict(self):
        return dict(self._row)


class _EngineError(ValueError):
    """模拟引擎错误：带 code / status_code / details。"""

    def __init__(self, code, message, *, status_code=400, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def _pipeline_engine():
    engine = mock.MagicMock()
    engine.IngestionPipelineError = _EngineError
    engine.ingestion_pipeline.list_jobs_page.return_value = ([_job_row()], 1)
    engine.ingestion_pipeline.get_job.return_value = _FakeJob(_job_row())
    engine.ingestion_pipeline.request_cancel.return_value = _FakeJob(
        _job_row(execution_state='cancelled', phase='cancelled', status='cancelled', lease_held=False)
    )
    engine.ingestion_pipeline.retry_job.return_value = _FakeJob(
        _job_row(id='ing_retry0001', execution_state='queued', phase='accepted', retry_of_job_id='ing_demo0001')
    )
    return engine


def _sop_engine():
    engine = mock.MagicMock()
    engine.EnterpriseSopImportError = _EngineError
    engine.import_enterprise_sop_file.return_value = {
        'success': True,
        'job': _job_row(),
        'source': {
            'id': 'src-demo', 'name': 'SOP', 'canonical_url': 'https://internal.nexora.local/x',
            'tenant_id': 'tenant-default', 'status': 'disabled',
        },
        'version': {'id': 'ver-1', 'content_hash': 'abc123', 'tenant_id': 'tenant-default'},
        'provenance': {'proof_type': 'tenant_owned_local_file_hash', 'content_hash': 'abc123',
                       'classification': 'INTERNAL', 'filename': 'sop.md'},
        'classification': 'INTERNAL',
        'replayed': False,
        'continuation_required': True,
    }
    return engine


def _official_engine():
    engine = mock.MagicMock()
    engine.LocalOfficialFileImportError = _EngineError
    engine.import_local_official_file.return_value = {
        'success': True,
        'job': _job_row(),
        'source': {'id': 'src-demo', 'canonical_url': 'https://vendor.example/x'},
        'version': {'id': 'ver-1', 'content_hash': 'abc123'},
        'provenance': {'proof_type': 'official_source_url_plus_local_content_hash'},
        'replayed': False,
        'continuation_required': True,
    }
    return engine


def _source_engine(valid=True):
    engine = mock.MagicMock()
    engine.SourceRegistryError = _EngineError
    engine.validate_official_url_input.return_value = {
        'valid': valid,
        'canonical_url': 'https://vendor.example/docs/a',
        'error_code': '' if valid else 'OFFICIAL_SOURCE_NOT_ALLOWLISTED',
    }
    return engine


class IngestionRouteTests(SimpleTestCase):
    def test_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-list'),
            '/api/netops/knowledge/ingestion/jobs/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-enterprise-sop'),
            '/api/netops/knowledge/ingestion/enterprise-sop/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-file'),
            '/api/netops/knowledge/ingestion/official-file/',
        )

    def test_permissions_split_read_and_write(self):
        job_mapping = KnowledgeIngestionJobViewSet.rbac_permissions
        self.assertEqual(job_mapping['list'], 'netops.knowledge.view')
        self.assertEqual(job_mapping['retrieve'], 'netops.knowledge.view')
        self.assertEqual(job_mapping['errors'], 'netops.knowledge.view')
        self.assertEqual(job_mapping['cancel'], 'netops.knowledge.manage')
        self.assertEqual(job_mapping['retry'], 'netops.knowledge.manage')
        import_mapping = KnowledgeIngestionImportViewSet.rbac_permissions
        self.assertEqual(import_mapping['enterprise_sop'], 'netops.knowledge.manage')
        self.assertEqual(import_mapping['official_file'], 'netops.knowledge.manage')

    def test_job_lookup_allows_any_id_shape(self):
        self.assertEqual(KnowledgeIngestionJobViewSet.lookup_value_regex, '[^/]+')


class IngestionJobListTests(SimpleTestCase):
    def test_list_projects_whitelist_and_drops_internal_fields(self):
        engine = _pipeline_engine()
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            payload = ingestion.list_jobs({}, {'id': 'user-1', 'role': 'Administrator'})
        item = payload['items'][0]
        self.assertEqual(set(item) - {'execution_state_label', 'phase_label'}, set(ingestion.JOB_SUMMARY_FIELDS))
        self.assertNotIn('tenant_id', item)
        self.assertNotIn('idempotency_key', item)
        self.assertNotIn('lease_owner', item)
        self.assertNotIn('fencing_token', item)
        self.assertEqual(item['execution_state_label'], '执行中')
        self.assertEqual(item['phase_label'], '已获取')
        self.assertEqual(payload['total'], 1)

    def test_list_passes_filters_and_paging(self):
        engine = _pipeline_engine()
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            ingestion.list_jobs(
                {'execution_state': 'FAILED', 'phase': 'fetched', 'job_kind': 'Document_Import',
                 'search': 'ing_', 'page': '2', 'page_size': '50'},
                {'id': 'user-1'},
            )
        kwargs = engine.ingestion_pipeline.list_jobs_page.call_args.kwargs
        self.assertEqual(kwargs['execution_state'], 'failed')
        self.assertEqual(kwargs['job_kind'], 'document_import')
        self.assertEqual(kwargs['page'], 2)
        self.assertEqual(kwargs['page_size'], 50)

    def test_list_rejects_out_of_range_paging(self):
        with self.assertRaises(ValueError) as ctx:
            ingestion.list_jobs({'page_size': 101}, {'id': 'user-1'})
        self.assertIn('page_size', str(ctx.exception))
        with self.assertRaises(ValueError):
            ingestion.list_jobs({'page': 0}, {'id': 'user-1'})

    def test_owner_scope_narrows_for_read_only_accounts(self):
        with mock.patch('netops.engine.core.rbac.authorize_resource', return_value=False):
            self.assertEqual(ingestion._owner_scope({'id': 'user-1'}), 'user-1')
        with mock.patch('netops.engine.core.rbac.authorize_resource', return_value=True):
            self.assertIsNone(ingestion._owner_scope({'id': 'user-1'}))


class IngestionJobDetailTests(SimpleTestCase):
    def test_detail_includes_errors_and_history_without_internal_ids(self):
        engine = _pipeline_engine()
        engine.ingestion_pipeline.get_job.return_value = _FakeJob(_job_row(
            error_count=1,
            last_error_code='SOURCE_TIMEOUT',
            errors=[{'code': 'SOURCE_TIMEOUT', 'safe_message': 'source timed out', 'phase': 'fetched',
                     'attempt_no': 1, 'retryable': True, 'correlation_id': 'req-secret'}],
        ))
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            payload = ingestion.get_job('ing_demo0001', {'id': 'user-1'})
        self.assertEqual(payload['errors'][0]['code_label'], '导入失败')
        self.assertNotIn('correlation_id', payload['errors'][0])
        self.assertEqual(set(payload['errors'][0]) - {'code_label'}, set(ingestion.ERROR_FIELDS))
        self.assertEqual(payload['phase_history'][0]['after_label'], '已定范围')
        self.assertNotIn('tenant_id', payload['audit_events'][0])

    def test_missing_job_returns_404(self):
        engine = _pipeline_engine()
        engine.ingestion_pipeline.get_job.return_value = None
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.get_job('ing_missing', {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(ctx.exception.code, 'JOB_NOT_FOUND')

    def test_errors_endpoint_projects_bounded_payload(self):
        engine = _pipeline_engine()
        engine.ingestion_pipeline.get_job.return_value = _FakeJob(_job_row(
            error_count=1,
            errors=[{'code': 'PARSER_CONTRACT', 'safe_message': 'parser', 'phase': 'parsed',
                     'item_id': 'item-1', 'source_id': 'src-1', 'attempt_no': 1,
                     'retryable': False, 'occurred_at': '2026-12-02T00:00:00Z',
                     'correlation_id': 'req-1'}],
        ))
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            payload = ingestion.list_errors('ing_demo0001', {'id': 'user-1'})
        self.assertEqual(payload['job_id'], 'ing_demo0001')
        self.assertEqual(payload['error_count'], 1)
        self.assertEqual(payload['errors'][0]['code'], 'PARSER_CONTRACT')
        self.assertNotIn('correlation_id', payload['errors'][0])


class IngestionJobControlTests(SimpleTestCase):
    def test_cancel_requires_confirmation(self):
        with self.assertRaises(ValueError):
            ingestion.cancel_job('ing_demo0001', {}, {'id': 'user-1'})

    def test_cancel_passes_actor_and_reason(self):
        engine = _pipeline_engine()
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            payload = ingestion.cancel_job(
                'ing_demo0001', {'confirm': True, 'reason': '不再需要'}, {'id': 'user-1'}
            )
        kwargs = engine.ingestion_pipeline.request_cancel.call_args.kwargs
        self.assertEqual(kwargs['reason'], '不再需要')
        self.assertEqual(kwargs['actor'], 'user-1')
        self.assertEqual(payload['execution_state'], 'cancelled')

    def test_cancel_translates_engine_conflict(self):
        engine = _pipeline_engine()

        def _raise(*args, **kwargs):
            raise engine.IngestionPipelineError('CANCEL_NOT_ALLOWED', 'not allowed', status_code=409)

        engine.ingestion_pipeline.request_cancel.side_effect = _raise
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.cancel_job('ing_demo0001', {'confirm': True}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(str(ctx.exception), '当前状态的导入作业不能取消。')

    def test_retry_returns_child_job(self):
        engine = _pipeline_engine()
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            payload = ingestion.retry_job('ing_demo0001', {}, {'id': 'user-1'})
        kwargs = engine.ingestion_pipeline.retry_job.call_args.kwargs
        self.assertEqual(kwargs['write_tenant_id'], 'tenant-default')
        self.assertEqual(payload['id'], 'ing_retry0001')
        self.assertEqual(payload['retry_of_job_id'], 'ing_demo0001')

    def test_retry_duplicate_schedule_returns_409(self):
        engine = _pipeline_engine()

        def _raise(*args, **kwargs):
            raise engine.IngestionPipelineError('RETRY_ALREADY_SCHEDULED', 'dup', status_code=409)

        engine.ingestion_pipeline.retry_job.side_effect = _raise
        with mock.patch.object(ingestion, '_pipeline_engine', return_value=engine), \
                mock.patch.object(ingestion, '_owner_scope', return_value=None):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.retry_job('ing_demo0001', {}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.code, 'RETRY_ALREADY_SCHEDULED')


class EnterpriseSopImportTests(SimpleTestCase):
    def test_import_passes_file_and_forces_internal(self):
        engine = _sop_engine()
        with mock.patch.object(ingestion, '_sop_engine', return_value=engine):
            payload = ingestion.import_enterprise_sop(
                _upload(), {'title': '交换机割接 SOP', 'max_retries': '2'}, {'id': 'user-1'}
            )
        kwargs = engine.import_enterprise_sop_file.call_args.kwargs
        self.assertEqual(kwargs['filename'], 'sop.md')
        self.assertTrue(kwargs['content'].startswith(b'# SOP'))
        sent = engine.import_enterprise_sop_file.call_args.args[1]
        self.assertEqual(sent['classification'], 'INTERNAL')
        self.assertEqual(sent['max_retries'], 2)
        self.assertTrue(payload['success'])
        self.assertEqual(payload['classification'], 'INTERNAL')
        self.assertNotIn('tenant_id', payload['source'])
        self.assertNotIn('tenant_id', payload['version'])

    def test_import_rejects_external_source(self):
        engine = _sop_engine()

        def _raise(*args, **kwargs):
            raise engine.EnterpriseSopImportError(
                'SOP_EXTERNAL_SOURCE_FORBIDDEN', 'external', status_code=403
            )

        engine.import_enterprise_sop_file.side_effect = _raise
        with mock.patch.object(ingestion, '_sop_engine', return_value=engine):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_enterprise_sop(_upload(), {'source_url': 'https://x.example/a'}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(str(ctx.exception), '企业 SOP 导入不接受外部来源 URL。')

    def test_import_requires_file(self):
        with self.assertRaises(ingestion.IngestionError):
            ingestion.import_enterprise_sop(None, {}, {'id': 'user-1'})

    def test_import_rejects_oversized_file_before_engine(self):
        engine = _sop_engine()
        big = SimpleNamespace(name='big.md', size=ingestion.MAX_IMPORT_BYTES + 1,
                              content_type='text/markdown', read=lambda *a, **k: b'x')
        with mock.patch.object(ingestion, '_sop_engine', return_value=engine):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_enterprise_sop(big, {}, {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 413)
        engine.import_enterprise_sop_file.assert_not_called()

    def test_import_rejects_out_of_range_retries(self):
        with self.assertRaises(ValueError):
            ingestion.import_enterprise_sop(_upload(), {'max_retries': 9}, {'id': 'user-1'})


class OfficialFileImportTests(SimpleTestCase):
    def _data(self, **overrides):
        data = {
            'source_url': 'https://vendor.example/docs/a',
            'source_kind': 'product_page',
            'vendor': 'VendorA',
            'product_family': 'Switch',
            'version_scope_primary': 'V1R1',
            'version_scope_compatibility': 'V1R1',
            'terms_review_status': 'approved',
        }
        data.update(overrides)
        return data

    def test_import_checks_allowlist_and_builds_scope(self):
        official = _official_engine()
        source = _source_engine(valid=True)
        with mock.patch.object(ingestion, '_official_engine', return_value=official), \
                mock.patch.object(ingestion, '_source_engine', return_value=source):
            payload = ingestion.import_official_file(_upload('guide.md'), self._data(), {'id': 'user-1'})
        source.validate_official_url_input.assert_called_once()
        sent = official.import_local_official_file.call_args.args[1]
        self.assertEqual(sent['version_scope'], {'primary': 'V1R1', 'compatibility': 'V1R1'})
        self.assertTrue(payload['success'])

    def test_import_accepts_json_version_scope(self):
        official = _official_engine()
        source = _source_engine(valid=True)
        with mock.patch.object(ingestion, '_official_engine', return_value=official), \
                mock.patch.object(ingestion, '_source_engine', return_value=source):
            ingestion.import_official_file(
                _upload('guide.md'),
                self._data(version_scope=json.dumps({'primary': 'V2R1', 'compatibility': 'V1R9'})),
                {'id': 'user-1'},
            )
        sent = official.import_local_official_file.call_args.args[1]
        self.assertEqual(sent['version_scope'], {'primary': 'V2R1', 'compatibility': 'V1R9'})

    def test_import_rejects_source_outside_allowlist(self):
        source = _source_engine(valid=False)
        with mock.patch.object(ingestion, '_source_engine', return_value=source), \
                mock.patch.object(ingestion, '_official_engine', return_value=_official_engine()) as official:
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_file(_upload('guide.md'), self._data(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(ctx.exception.code, 'OFFICIAL_SOURCE_NOT_ALLOWLISTED')
        official.import_local_official_file.assert_not_called()

    def test_import_surfaces_allowlist_unavailable_as_503(self):
        source = _source_engine()

        def _raise(*args, **kwargs):
            raise source.SourceRegistryError('ALLOWLIST_UNAVAILABLE', 'missing', status_code=503)

        source.validate_official_url_input.side_effect = _raise
        with mock.patch.object(ingestion, '_source_engine', return_value=source), \
                mock.patch.object(ingestion, '_official_engine', return_value=_official_engine()):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_file(_upload('guide.md'), self._data(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertIn('官方来源白名单不可用', str(ctx.exception))

    def test_import_translates_terms_review_required(self):
        official = _official_engine()

        def _raise(*args, **kwargs):
            raise official.LocalOfficialFileImportError(
                'IMPORT_TERMS_REVIEW_REQUIRED', 'terms', status_code=403
            )

        official.import_local_official_file.side_effect = _raise
        with mock.patch.object(ingestion, '_official_engine', return_value=official), \
                mock.patch.object(ingestion, '_source_engine', return_value=_source_engine(valid=True)):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_file(_upload('guide.md'), self._data(), {'id': 'user-1'})
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(str(ctx.exception), '请先完成官方来源的条款复核。')

    def test_import_requires_version_scope(self):
        with mock.patch.object(ingestion, '_source_engine', return_value=_source_engine(valid=True)), \
                mock.patch.object(ingestion, '_official_engine', return_value=_official_engine()):
            with self.assertRaises(ingestion.IngestionError) as ctx:
                ingestion.import_official_file(
                    _upload('guide.md'),
                    self._data(version_scope_primary='', version_scope_compatibility=''),
                    {'id': 'user-1'},
                )
        self.assertEqual(ctx.exception.code, 'IMPORT_VERSION_SCOPE_INVALID')


class IngestionViewSetTests(SimpleTestCase):
    def _view(self, view_class, request):
        view = view_class()
        view.request = request
        view.netops_user = lambda: {'id': 'user-1'}
        return view

    def test_job_list_view_delegates_to_adapter(self):
        with mock.patch.object(ingestion, 'list_jobs', return_value={'items': [], 'total': 0, 'page': 1, 'page_size': 20}) as call:
            view = self._view(KnowledgeIngestionJobViewSet, _request(params={'page': '1'}))
            response = view.list(view.request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 0)
        call.assert_called_once()

    def test_enterprise_sop_view_returns_202_when_continuation_required(self):
        result = {
            'success': True, 'continuation_required': True,
            'job': {'id': 'ing_demo0001'}, 'classification': 'INTERNAL',
        }
        request = _request(method='POST', data={'title': 'SOP'}, files={'file': _upload()})
        with mock.patch.object(ingestion, 'import_enterprise_sop', return_value=result), \
                mock.patch('netops.knowledge.views.mirror_event') as mirror:
            view = self._view(KnowledgeIngestionImportViewSet, request)
            response = view.enterprise_sop(request)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data['job']['id'], 'ing_demo0001')
        mirror.assert_called_once()
