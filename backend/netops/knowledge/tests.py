"""知识库与文档治理的单元测试（不访问 nexora 数据库）。"""
import json
import os
from contextlib import contextmanager
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.knowledge import (
    ai_config,
    assistant,
    catalog,
    diagnostics,
    services,
    sources,
    uat,
)
from netops.knowledge.urls import router
from netops.knowledge.views import (
    KnowledgeAssistantViewSet,
    KnowledgeBaseViewSet,
    KnowledgeCatalogViewSet,
    KnowledgeConversationViewSet,
    KnowledgeDiagnosticCaseViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeIngestionImportViewSet,
    KnowledgeIngestionJobViewSet,
    KnowledgeModelViewSet,
    KnowledgeOverviewViewSet,
    KnowledgeProviderViewSet,
    KnowledgeReindexJobViewSet,
    KnowledgeUatViewSet,
)


class KnowledgeRouteTests(SimpleTestCase):
    def test_wave9_knowledge_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {
                'knowledge',
                'knowledge/bases',
                'knowledge/directories',
                'knowledge/documents',
                'knowledge/reindex-jobs',
                'knowledge/sources',
                'knowledge/catalog',
                'knowledge/collections',
                'knowledge/conversations',
                'knowledge/assistant',
                'knowledge/diagnostic-cases',
                'knowledge/providers',
                'knowledge/models',
                'knowledge/uat',
                'knowledge/retrieval-traces',
                'knowledge/ingestion/jobs',
                'knowledge/ingestion',
                'ai/prompts',
            },
        )

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_knowledge')
        self.assertEqual(config.name, 'netops.knowledge')

    def test_knowledge_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-knowledge-stats'), '/api/netops/knowledge/stats/'
        )
        self.assertEqual(
            reverse('netops-knowledge-base-list'),
            '/api/netops/knowledge/bases/',
        )
        self.assertEqual(
            reverse('netops-knowledge-directory-list'),
            '/api/netops/knowledge/directories/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-list'),
            '/api/netops/knowledge/documents/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-impact', args=['d-1']),
            '/api/netops/knowledge/documents/d-1/impact/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-actions', args=['d-1']),
            '/api/netops/knowledge/documents/d-1/actions/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-batch-delete'),
            '/api/netops/knowledge/documents/batch-delete/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-export'),
            '/api/netops/knowledge/documents/export/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-import'),
            '/api/netops/knowledge/documents/import/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-upload'),
            '/api/netops/knowledge/documents/upload/',
        )
        self.assertEqual(
            reverse('netops-knowledge-document-reindex', args=['d-1']),
            '/api/netops/knowledge/documents/d-1/reindex/',
        )
        self.assertEqual(
            reverse('netops-knowledge-reindex-job-detail', args=['job-1']),
            '/api/netops/knowledge/reindex-jobs/job-1/',
        )
        self.assertEqual(
            reverse('netops-knowledge-source-list'),
            '/api/netops/knowledge/sources/',
        )
        self.assertEqual(
            reverse('netops-knowledge-source-validate', args=['s-1']),
            '/api/netops/knowledge/sources/s-1/validate/',
        )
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
        self.assertEqual(
            reverse('netops-knowledge-collection-list'),
            '/api/netops/knowledge/collections/',
        )
        self.assertEqual(
            reverse('netops-knowledge-collection-boundary'),
            '/api/netops/knowledge/collections/boundary/',
        )
        self.assertEqual(
            reverse('netops-knowledge-collection-archive', args=['col-1']),
            '/api/netops/knowledge/collections/col-1/archive/',
        )
        self.assertEqual(
            reverse('netops-knowledge-catalog-aliases'),
            '/api/netops/knowledge/catalog/aliases/',
        )
        self.assertEqual(
            reverse('netops-knowledge-catalog-resolve'),
            '/api/netops/knowledge/catalog/resolve/',
        )
        self.assertEqual(
            reverse('netops-knowledge-conversation-list'),
            '/api/netops/knowledge/conversations/',
        )
        self.assertEqual(
            reverse('netops-knowledge-assistant-chat'),
            '/api/netops/knowledge/assistant/chat/',
        )
        self.assertEqual(
            reverse('netops-knowledge-assistant-status'),
            '/api/netops/knowledge/assistant/status/',
        )
        self.assertEqual(
            reverse('netops-knowledge-assistant-models'),
            '/api/netops/knowledge/assistant/models/',
        )
        self.assertEqual(
            reverse('netops-knowledge-assistant-stream'),
            '/api/netops/knowledge/assistant/stream/',
        )
        self.assertEqual(
            reverse('netops-knowledge-conversation-feedback', args=['c-1']),
            '/api/netops/knowledge/conversations/c-1/feedback/',
        )
        self.assertEqual(
            reverse('netops-knowledge-conversation-model', args=['c-1']),
            '/api/netops/knowledge/conversations/c-1/model/',
        )
        self.assertEqual(
            reverse('netops-knowledge-diagnostic-case-list'),
            '/api/netops/knowledge/diagnostic-cases/',
        )
        self.assertEqual(
            reverse('netops-knowledge-provider-list'),
            '/api/netops/knowledge/providers/',
        )
        self.assertEqual(
            reverse('netops-knowledge-provider-security', args=['p-1']),
            '/api/netops/knowledge/providers/p-1/security/',
        )
        self.assertEqual(
            reverse('netops-knowledge-model-list'),
            '/api/netops/knowledge/models/',
        )
        self.assertEqual(
            reverse('netops-knowledge-uat-list'),
            '/api/netops/knowledge/uat/',
        )
        self.assertEqual(
            reverse('netops-knowledge-uat-sign', args=['UAT-HUA-01']),
            '/api/netops/knowledge/uat/UAT-HUA-01/sign/',
        )
        self.assertEqual(
            reverse('netops-knowledge-uat-history', args=['UAT-HUA-01']),
            '/api/netops/knowledge/uat/UAT-HUA-01/history/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-list'),
            '/api/netops/knowledge/ingestion/jobs/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-detail', args=['ing_demo']),
            '/api/netops/knowledge/ingestion/jobs/ing_demo/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-errors', args=['ing_demo']),
            '/api/netops/knowledge/ingestion/jobs/ing_demo/errors/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-cancel', args=['ing_demo']),
            '/api/netops/knowledge/ingestion/jobs/ing_demo/cancel/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-job-retry', args=['ing_demo']),
            '/api/netops/knowledge/ingestion/jobs/ing_demo/retry/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-enterprise-sop'),
            '/api/netops/knowledge/ingestion/enterprise-sop/',
        )
        self.assertEqual(
            reverse('netops-knowledge-ingestion-official-file'),
            '/api/netops/knowledge/ingestion/official-file/',
        )


class KnowledgeFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'knowledge'])
    def test_wave9_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.knowledge.view'))
        self.assertTrue(features.permission_enabled('netops.knowledge.manage'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave9_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.knowledge.view'))

    def test_views_are_gated_by_knowledge_module(self):
        for view_class in (
            KnowledgeOverviewViewSet,
            KnowledgeBaseViewSet,
            KnowledgeDirectoryViewSet,
            KnowledgeDocumentViewSet,
            KnowledgeReindexJobViewSet,
            KnowledgeIngestionJobViewSet,
            KnowledgeIngestionImportViewSet,
        ):
            self.assertEqual(view_class.netops_module, 'knowledge')

    def test_document_actions_require_manage(self):
        self.assertEqual(
            KnowledgeDocumentViewSet.rbac_permissions['list'],
            'netops.knowledge.view',
        )
        self.assertEqual(
            KnowledgeDocumentViewSet.rbac_permissions['actions'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeDirectoryViewSet.rbac_permissions['destroy'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeDocumentViewSet.rbac_permissions['export'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeDocumentViewSet.rbac_permissions['import_bundle'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeDocumentViewSet.rbac_permissions['reindex'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeReindexJobViewSet.rbac_permissions['retrieve'],
            'netops.knowledge.view',
        )


class KnowledgePayloadTests(SimpleTestCase):
    def test_base_name_is_required(self):
        with self.assertRaisesMessage(ValueError, 'name 不能为空'):
            services.create_base({'name': ''}, {'username': 'tester'})

    def test_base_acl_must_be_object(self):
        with self.assertRaisesMessage(ValueError, 'acl 必须是对象'):
            services.create_base(
                {'name': 'KB', 'acl': ['public']}, {'username': 'tester'}
            )

    def test_directory_name_is_required(self):
        with self.assertRaisesMessage(ValueError, 'name 不能为空'):
            services.create_directory({}, {'username': 'tester'})

    def test_document_page_size_is_bounded(self):
        with self.assertRaisesMessage(ValueError, 'page_size'):
            services.list_documents({'page_size': '500'})

    def test_document_sort_falls_back_to_created_at(self):
        params = services._document_params({'sort_by': 'content'})
        self.assertEqual(params['sort_by'], 'created_at')
        self.assertEqual(params['sort_order'], 'desc')

    def test_document_action_allowlist(self):
        with self.assertRaisesMessage(ValueError, '仅支持 enable / disable / delete'):
            services.document_action('d-1', {'action': 'reindex'}, {'username': 't'})

    def test_batch_delete_validates_confirmation_and_size(self):
        with self.assertRaisesMessage(ValueError, 'doc_ids 必须是数组'):
            services.batch_delete({'doc_ids': 'd-1'}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'doc_ids 不能为空'):
            services.batch_delete({'doc_ids': []}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'confirm=true'):
            services.batch_delete(
                {'doc_ids': ['d-1'], 'confirm': False}, {'username': 't'}
            )
        too_many = [f'd-{index}' for index in range(services.MAX_BATCH_DELETE + 1)]
        with self.assertRaisesMessage(ValueError, '单次最多删除'):
            services.batch_delete(
                {'doc_ids': too_many, 'confirm': True}, {'username': 't'}
            )

    def test_export_params_default_to_active_and_no_scope(self):
        options = services._export_params({'vendor': ' Acme '})
        self.assertEqual(options['status'], 'active')
        self.assertIsNone(options['knowledge_scope'])
        self.assertEqual(options['vendor'], 'Acme')
        self.assertEqual(options['search'], '')

    def test_export_params_validate_scope_and_status(self):
        self.assertEqual(
            services._export_params({'knowledge_scope': 'OFFICIAL'})['knowledge_scope'],
            'official',
        )
        with self.assertRaisesMessage(ValueError, 'knowledge_scope'):
            services._export_params({'knowledge_scope': 'private'})
        with self.assertRaisesMessage(ValueError, 'status'):
            services._export_params({'status': 'archived'})
        with self.assertRaisesMessage(ValueError, 'search'):
            services._export_params({'search': 'x' * 201})

    def test_export_documents_passes_tenant_scope_to_engine(self):
        fake = mock.Mock()
        fake.build_export.return_value = {
            'content': b'zip-bytes',
            'filename': 'knowledge.zip',
            'document_count': 2,
            'content_bytes': 9,
        }
        with mock.patch.object(services, '_export_service', return_value=fake):
            result = services.export_documents({'vendor': 'Acme', 'status': 'all'})
        fake.build_export.assert_called_once()
        kwargs = fake.build_export.call_args.kwargs
        self.assertIsNone(kwargs['tenant_id'])
        self.assertEqual(kwargs['vendor'], 'Acme')
        self.assertEqual(kwargs['status'], 'all')
        self.assertEqual(result['document_count'], 2)

    def test_import_bundle_validates_file_and_passes_tenant(self):
        called = {}

        def fake_import(payload, **kwargs):
            called['payload'] = payload
            called.update(kwargs)
            return {'success': True, 'document_count': 1}

        class Upload:
            size = 4

            def read(self):
                return b'PK\x03\x04'

        with mock.patch.object(services, '_bundle_importer', return_value=fake_import):
            result = services.import_bundle(
                Upload(), {'username': 'tester'}, ' kb-1 '
            )
        self.assertEqual(result['document_count'], 1)
        self.assertEqual(called['payload'], b'PK\x03\x04')
        self.assertEqual(called['knowledge_base_id'], 'kb-1')
        self.assertTrue(called['tenant_id'])

        with self.assertRaisesMessage(ValueError, '请选择'):
            services.import_bundle(None, {'username': 'tester'})
        with self.assertRaisesMessage(ValueError, '不能超过'):
            services.import_bundle(
                type('Big', (), {'size': services.MAX_IMPORT_BYTES + 1})(),
                {'username': 'tester'},
            )

    def test_reindex_job_validates_operation_and_scope(self):
        fake = mock.Mock()
        fake.create_job.return_value = {'id': 'job-1', 'status': 'queued'}
        with mock.patch.object(services, '_reindex_service', return_value=fake):
            job = services.create_reindex_job(
                'd-1', {'operation': 'reparse', 'dry_run': True}, {'username': 't'}
            )
        self.assertEqual(job['id'], 'job-1')
        kwargs = fake.create_job.call_args.kwargs
        self.assertEqual(kwargs['scope'], {'document_id': 'd-1'})
        self.assertEqual(kwargs['operation'], 'reparse')
        self.assertTrue(kwargs['dry_run'])
        self.assertTrue(kwargs['run_async'])

        with self.assertRaisesMessage(ValueError, 'operation'):
            services.create_reindex_job(
                'd-1', {'operation': 'drop'}, {'username': 't'}
            )

    def test_reindex_job_status_missing_is_not_found(self):
        fake = mock.Mock()
        fake.get_status.return_value = None
        with mock.patch.object(services, '_reindex_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, '重建任务不存在'):
                services.get_reindex_job('job-x')

    def test_source_disable_passes_reason(self):
        fake = mock.Mock()
        fake.disable_source.return_value = {'id': 's-1', 'status': 'disabled'}
        with mock.patch.object(sources, '_engine', return_value=fake):
            result = sources.disable_source('s-1', {'reason': '过时'}, {'username': 't'})
        self.assertEqual(result['status'], 'disabled')
        fake.disable_source.assert_called_once_with(
            's-1', {'username': 't'}, reason='过时'
        )

    def test_catalog_resolve_requires_query_and_bounded_limit(self):
        with self.assertRaisesMessage(ValueError, 'query 不能为空'):
            catalog.resolve_alias({}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'limit'):
            catalog.resolve_alias(
                {'query': 'S5735', 'limit': 100}, {'username': 't'}
            )

    def test_conversation_page_size_is_bounded(self):
        with self.assertRaisesMessage(ValueError, 'page_size'):
            assistant.list_conversations({'page_size': '500'}, {'username': 't'})

    def test_chat_requires_message(self):
        with self.assertRaisesMessage(ValueError, 'message 不能为空'):
            assistant.chat({}, {'username': 't'})

    def test_catalog_custom_model_requires_hierarchy_fields(self):
        with self.assertRaisesMessage(ValueError, 'vendor_code 必填'):
            catalog.create_custom_model({}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'model_code 必填'):
            catalog.create_custom_model(
                {
                    'vendor_code': 'demo',
                    'vendor_name': 'Demo',
                    'family_code': 'fam',
                    'family_name': 'Family',
                    'series_code': 'ser',
                    'series_name': 'Series',
                    'display_name': 'Demo Model',
                },
                {'username': 't'},
            )

    def test_catalog_custom_model_passes_whitelisted_payload(self):
        fake = mock.Mock()
        fake.create_custom_product_model.return_value = {'product_model_id': 'm-1'}
        payload = {
            'vendor_code': 'demo',
            'vendor_name': 'Demo',
            'family_code': 'fam',
            'family_name': 'Family',
            'series_code': 'ser',
            'series_name': 'Series',
            'model_code': 'm1',
            'display_name': 'Demo Model',
            'status': 'active',
            'software_scope': {'os_family': 'demo-os'},
            'ignored': 'drop-me',
        }
        with mock.patch.object(catalog, '_engine', return_value=fake):
            result = catalog.create_custom_model(payload, {'username': 't'})
        self.assertEqual(result['product_model_id'], 'm-1')
        passed = fake.create_custom_product_model.call_args.args[1]
        self.assertEqual(passed['model_code'], 'm1')
        self.assertEqual(passed['software_scope'], {'os_family': 'demo-os'})
        self.assertNotIn('ignored', passed)

    def test_catalog_custom_model_update_requires_a_field(self):
        with self.assertRaisesMessage(ValueError, '没有可更新的字段'):
            catalog.update_custom_model('m-1', {}, {'username': 't'})

    def test_catalog_custom_model_delete_passes_reason(self):
        fake = mock.Mock()
        fake.delete_custom_product_model.return_value = {'product_model_id': 'm-1'}
        with mock.patch.object(catalog, '_engine', return_value=fake):
            catalog.delete_custom_model('m-1', {'reason': '停售'}, {'username': 't'})
        fake.delete_custom_product_model.assert_called_once_with(
            {'username': 't'}, 'm-1', reason='停售'
        )

    def test_catalog_custom_model_actions_need_manage_permission(self):
        self.assertEqual(
            KnowledgeCatalogViewSet.rbac_permissions['create'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeCatalogViewSet.rbac_permissions['update'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeCatalogViewSet.rbac_permissions['destroy'],
            'netops.knowledge.manage',
        )
        self.assertEqual(
            KnowledgeCatalogViewSet.rbac_permissions['list'],
            'netops.knowledge.view',
        )

    def test_flag_accepts_common_truthy_values(self):
        for value in ('1', 'true', 'yes', 'on', True):
            self.assertTrue(services._flag(value))
        for value in ('0', 'false', '', None, False):
            self.assertFalse(services._flag(value))

class _Cursor:
    def __init__(self, row=None, rows=None):
        self._row = row
        self._rows = rows or []

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, table=None):
        self.table = table or {}
        self.executed = []
        self.commits = 0

    def execute(self, sql, params=()):
        self.executed.append((sql, params))
        for needle, result in self.table.items():
            if needle in sql:
                return result
        return _Cursor()

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


def _conn_context(conn):
    @contextmanager
    def _context():
        yield conn

    return _context


class AiConfigPayloadTests(SimpleTestCase):
    def test_provider_type_must_be_registered(self):
        self.assertEqual(ai_config._provider_type('OpenAI-Compatible'), 'openai_compatible')
        with self.assertRaisesMessage(ValueError, '不支持的 Provider 类型'):
            ai_config._provider_type('not-a-provider')

    def test_provider_url_and_tags_are_validated(self):
        with self.assertRaisesMessage(ValueError, '仅支持 http'):
            ai_config._url('ftp://example.invalid', 'base_url')
        with self.assertRaisesMessage(ValueError, 'tags 必须是 JSON 对象'):
            ai_config._tags(['x'])
        self.assertEqual(ai_config._tags({'env': ' test '}), {'env': 'test'})

    def test_security_snapshot_lists_missing_external_fields(self):
        snapshot = ai_config.security_snapshot({
            'id': 'p-1', 'provider_type': 'openai', 'data_region': 'unknown',
            'allowed_data_classification': 'PUBLIC',
        })
        self.assertFalse(snapshot['complete'])
        self.assertIn('data_region', snapshot['missing'])
        self.assertIn('no_training_confirmed', snapshot['missing'])
        self.assertIn('data_processing_agreement_ref', snapshot['missing'])
        self.assertIn('approved_endpoint_patterns', snapshot['missing'])

    def test_local_provider_security_can_complete_without_agreement(self):
        snapshot = ai_config.security_snapshot({
            'id': 'p-1', 'provider_type': 'local', 'data_region': 'on_premise',
            'allowed_data_classification': 'INTERNAL',
            'agreement_reviewed_at': '2026-12-01T00:00:00+00:00',
        })
        self.assertTrue(snapshot['complete'])
        self.assertFalse(snapshot['external'])

    def test_kill_switch_blocks_activation(self):
        provider = {
            'id': 'p-1', 'provider_type': 'local', 'data_region': 'on_premise',
            'allowed_data_classification': 'INTERNAL',
            'agreement_reviewed_at': '2026-12-01T00:00:00+00:00',
            'has_api_key': False,
        }
        self.assertEqual(ai_config._activation_missing(provider, {'kill_switch': 1}), ['kill_switch'])

    def test_create_provider_defaults_to_disabled(self):
        conn = _Conn({'SELECT COUNT(*)': _Cursor(row={'total': 0})})
        created = {
            'id': 'prov_1', 'name': 'Smoke', 'provider_type': 'local', 'base_url': None,
            'enabled': 0, 'has_api_key': False, 'data_region': 'unknown',
            'allowed_data_classification': 'PUBLIC', 'no_training_confirmed': 0,
        }
        with mock.patch.object(ai_config, 'engine_connection', _conn_context(conn)), \
                mock.patch.object(ai_config, '_require_provider', return_value=created):
            result = ai_config.create_provider({'name': 'Smoke', 'provider_type': 'local'}, {'username': 't'})
        self.assertFalse(result['enabled'])
        self.assertIn('默认关闭', result['notice'])
        insert_sql = next(sql for sql, _ in conn.executed if 'INSERT INTO ai_provider' in sql)
        self.assertIn(', 0, ', insert_sql)

    def test_create_model_defaults_to_disabled(self):
        conn = _Conn({
            'SELECT id FROM ai_model WHERE provider_id': _Cursor(row=None),
            'SELECT COUNT(*)': _Cursor(row={'total': 0}),
        })
        row = {
            'id': 'model_1', 'provider_id': 'p-1', 'name': 'Smoke Chat',
            'model_code': 'smoke', 'model_type': 'chat', 'enabled': 0,
            'is_default': 0, 'priority': 10,
        }
        with mock.patch.object(ai_config, 'engine_connection', _conn_context(conn)), \
                mock.patch.object(ai_config, '_require_provider', return_value={'id': 'p-1'}), \
                mock.patch.object(ai_config, '_require_model', return_value=row):
            result = ai_config.create_model({
                'provider_id': 'p-1', 'model_code': 'smoke', 'display_name': 'Smoke Chat',
            }, {'username': 't'})
        self.assertFalse(result['enabled'])
        self.assertIn('默认关闭', result['notice'])

    def test_create_model_rejects_duplicate_code(self):
        conn = _Conn({
            'SELECT id FROM ai_model WHERE provider_id': _Cursor(row={'id': 'existing'}),
        })
        with mock.patch.object(ai_config, 'engine_connection', _conn_context(conn)), \
                mock.patch.object(ai_config, '_require_provider', return_value={'id': 'p-1'}):
            with self.assertRaisesMessage(ValueError, '已存在相同 model_code'):
                ai_config.create_model({'provider_id': 'p-1', 'model_code': 'dup'}, {'username': 't'})

    def test_status_reports_disabled_ai_and_missing_models(self):
        conn = _Conn({
            'SELECT COUNT(*) AS total,': _Cursor(row={'total': 0, 'enabled_count': 0, 'keyed_count': 0}),
            'SELECT m.model_type, COUNT(*)': _Cursor(rows=[]),
            'agreement_reviewed_at': _Cursor(row={'total': 0}),
            'SELECT COUNT(*) AS total FROM ai_provider_security_controls': _Cursor(row={'total': 0}),
        })
        with mock.patch.object(ai_config, 'engine_connection', _conn_context(conn)):
            status = ai_config.get_ai_status()
        self.assertFalse(status['enabled'])
        self.assertFalse(status['chat_ready'])
        self.assertIn('AI 默认关闭', status['message'])
        self.assertIn('对话模型', status['message'])

    def test_status_prompts_for_missing_key(self):
        conn = _Conn({
            'SELECT COUNT(*) AS total,': _Cursor(row={'total': 1, 'enabled_count': 1, 'keyed_count': 0}),
            'SELECT m.model_type, COUNT(*)': _Cursor(rows=[{'model_type': 'chat', 'total': 1, 'ready_count': 1}]),
            'agreement_reviewed_at': _Cursor(row={'total': 1}),
            'SELECT COUNT(*) AS total FROM ai_provider_security_controls': _Cursor(row={'total': 0}),
        })
        with mock.patch.object(ai_config, 'engine_connection', _conn_context(conn)):
            with mock.patch('netops.engine.core.config.settings', mock.Mock(AI_ENABLED=True, EXTERNAL_AI_ENABLED=False)):
                status = ai_config.get_ai_status()
        self.assertTrue(status['chat_ready'])
        self.assertIn('外部模型出口未开启', status['message'])
        self.assertIn('没有可用 API Key', status['message'])


class AssistantStreamTests(SimpleTestCase):
    def test_clarification_response_validates_shape(self):
        self.assertIsNone(assistant._clarification_response(None))
        self.assertEqual(
            assistant._clarification_response({'values': {'vendor': ' Huawei '}})['values'],
            {'vendor': 'Huawei'},
        )
        self.assertEqual(assistant._clarification_response({'action': 'cancel'})['action'], 'cancel')
        with self.assertRaisesMessage(ValueError, 'values 或 action=cancel'):
            assistant._clarification_response({'values': {}})
        with self.assertRaisesMessage(ValueError, '必须是对象'):
            assistant._clarification_response('cancel')

    def test_parse_sse_collects_tokens_citations_and_done(self):
        state = {
            'parts': [], 'citations': [], 'citation_keys': set(),
            'meta': {}, 'done': {}, 'error': None, 'finalized': False,
        }
        chunk = (
            'event: meta\ndata: {"citations": [{"name": "doc"}], "execution_mode": "provider_generated"}\n\n'
            'event: citation\ndata: {"index": 1, "citation": {"name": "doc2"}}\n\n'
            'event: token\ndata: {"content": "hello"}\n\n'
            'event: token\ndata: {"content": " world"}\n\n'
            'event: done\ndata: {"latency_ms": 12}\n\n'
        )
        assistant._parse_sse(chunk, state)
        self.assertEqual(''.join(state['parts']), 'hello world')
        self.assertEqual(state['meta']['execution_mode'], 'provider_generated')
        self.assertEqual([item['name'] for item in state['citations']], ['doc', 'doc2'])
        self.assertEqual(state['done']['latency_ms'], 12)

    def test_parse_sse_keeps_error(self):
        state = {
            'parts': [], 'citations': [], 'citation_keys': set(),
            'meta': {}, 'done': {}, 'error': None, 'finalized': False,
        }
        assistant._parse_sse('event: error\ndata: {"code": "X", "message": "bad"}\n\n', state)
        self.assertEqual(state['error']['code'], 'X')

    def test_unavailable_answer_explains_disabled_and_no_model(self):
        disabled = assistant._unavailable_answer({'enabled': False})
        self.assertIn('默认关闭', disabled)
        no_model = assistant._unavailable_answer({'enabled': True, 'chat_ready': False})
        self.assertIn('没有已启用的对话模型', no_model)
        not_ready = assistant._unavailable_answer({'enabled': True, 'chat_ready': True, 'ready': False, 'message': '没有可用 API Key'})
        self.assertIn('AI 尚未就绪', not_ready)
        self.assertEqual(assistant._unavailable_answer({'enabled': True, 'chat_ready': True, 'ready': True}), '')

    def test_local_stream_is_valid_sse(self):
        chunks = list(assistant._local_stream('提示', {'message': '未配置'}))
        state = {
            'parts': [], 'citations': [], 'citation_keys': set(),
            'meta': {}, 'done': {}, 'error': None, 'finalized': False,
        }
        for chunk in chunks:
            assistant._parse_sse(chunk, state)
        self.assertIn('event: meta', chunks[0])
        self.assertEqual(''.join(state['parts']), '提示')
        self.assertEqual(state['meta']['execution_mode'], 'local_disabled')
        self.assertEqual(state['done']['status'], 'completed')

    def test_chat_returns_local_hint_when_ai_disabled(self):
        status = {'enabled': False, 'chat_ready': False, 'message': 'AI 默认关闭'}
        with mock.patch.object(assistant, 'get_status', return_value=status):
            result = assistant.chat({'message': '你好'}, {'username': 't'})
        self.assertIn('默认关闭', result['answer'])
        self.assertEqual(result['execution_mode'], 'local_disabled')
        self.assertFalse(result['external_egress'])

    def test_stream_chat_emits_hint_without_conversation_when_ai_disabled(self):
        status = {'enabled': False, 'chat_ready': False, 'message': 'AI 默认关闭'}
        with mock.patch.object(assistant, 'get_status', return_value=status):
            payload = assistant.stream_chat({'message': '你好'}, {'username': 't'})
        text = ''.join(payload['events'])
        self.assertIn('event: token', text)
        self.assertIn('默认关闭', text)

    def test_feedback_validation(self):
        with self.assertRaisesMessage(ValueError, 'message_id 不能为空'):
            assistant.submit_feedback('c-1', {}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'rating'):
            assistant.submit_feedback('c-1', {'message_id': 'm-1', 'rating': 'neutral'}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'reasons 包含不支持的取值'):
            assistant.submit_feedback('c-1', {
                'message_id': 'm-1', 'rating': 'positive', 'reasons': ['secret'],
            }, {'username': 't'})
        with self.assertRaisesMessage(ValueError, '负反馈'):
            assistant.submit_feedback('c-1', {
                'message_id': 'm-1', 'rating': 'negative',
            }, {'username': 't'})

    def test_feedback_persists_reasons_and_comment(self):
        row = {
            'id': 'fb_1', 'conversation_id': 'c-1', 'message_id': 'm-1',
            'rating': 'negative', 'reasons_json': '["outdated"]',
            'comment_safe': '过时', 'created_at': '2026-12-01T00:00:00+00:00',
        }
        conn = _Conn({
            'SELECT role FROM ai_messages': _Cursor(row={'role': 'assistant'}),
            'SELECT id, conversation_id, message_id': _Cursor(row=row),
        })
        context = {'conversation': {'id': 'c-1'}, 'messages': [{'id': 'm-1', 'role': 'assistant'}]}
        with mock.patch.object(assistant, 'get_conversation', return_value=context), \
                mock.patch.object(assistant, '_conversation_owner', return_value='owner'), \
                mock.patch.object(assistant, 'engine_connection', _conn_context(conn)):
            result = assistant.submit_feedback('c-1', {
                'message_id': 'm-1', 'rating': 'negative', 'reasons': ['outdated'], 'comment': '过时',
            }, {'username': 't'})
        self.assertEqual(result['reasons'], ['outdated'])
        insert_sql, params = next(
            (sql, params) for sql, params in conn.executed if 'INSERT INTO ai_conversation_feedback' in sql
        )
        self.assertIn('ON CONFLICT', insert_sql)
        self.assertIn('["outdated"]', params)


class DiagnosticCaseTests(SimpleTestCase):
    def test_status_transition_rules(self):
        self.assertEqual(diagnostics.validate_transition('open', 'investigating'), 'investigating')
        self.assertEqual(diagnostics.validate_transition('resolved', 'archived'), 'archived')
        self.assertEqual(diagnostics.validate_transition('archived', 'open'), 'open')
        with self.assertRaisesMessage(ValueError, '不能从 archived 流转到 investigating'):
            diagnostics.validate_transition('archived', 'investigating')
        with self.assertRaisesMessage(ValueError, 'status 仅支持'):
            diagnostics.validate_transition('open', 'deleted')

    def test_create_validates_title_and_json_before_database(self):
        with self.assertRaisesMessage(ValueError, 'title 不能为空'):
            diagnostics.create_case({}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'scope 必须是合法 JSON'):
            diagnostics.create_case({'title': 'T', 'scope': '{bad'}, {'username': 't'})
        with self.assertRaisesMessage(ValueError, 'plan 类型不正确'):
            diagnostics.create_case({'title': 'T', 'plan': {'a': 1}}, {'username': 't'})

    def test_case_payload_decodes_json_fields(self):
        item = diagnostics._case({
            'id': 'd-1', 'title': 'T', 'status': 'open', 'symptom_safe': 'S',
            'scope_json': '{"site": "A"}', 'plan_json': '[{"step": 1}]',
            'evidence_json': '[]', 'conclusion_json': '{}', 'handoff_json': '{}',
        })
        self.assertEqual(item['scope'], {'site': 'A'})
        self.assertEqual(item['plan'], [{'step': 1}])
        self.assertNotIn('scope_json', item)

    def test_case_view_permissions(self):
        self.assertEqual(KnowledgeDiagnosticCaseViewSet.rbac_permissions['list'], 'netops.knowledge.view')
        self.assertEqual(KnowledgeDiagnosticCaseViewSet.rbac_permissions['create'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeDiagnosticCaseViewSet.rbac_permissions['update'], 'netops.knowledge.manage')


class _Upload:
    def __init__(self, name, content, size=None):
        self.name = name
        self._content = content
        self.size = len(content) if size is None else size

    def read(self):
        return self._content


class KnowledgeUploadTests(SimpleTestCase):
    def _fake_service(self, bases=None, default_base='kb-default'):
        fake = mock.Mock()
        fake.list_knowledge_bases.return_value = bases or []
        fake.get_or_create_default_knowledge_base.return_value = {'id': default_base}
        fake.add_document_and_chunk.return_value = {
            'document_id': 'doc-1',
            'name': 'guide.md',
            'chunk_count': 3,
            'tenant_id': 'tenant-1',
        }
        return fake

    def _call(self, fake, upload, data=None):
        with mock.patch.object(services, '_service', return_value=fake), \
                mock.patch.object(services, '_tenant_for', return_value='tenant-1'):
            return services.upload_document(upload, data or {}, {'username': 'tester'})

    def test_upload_uses_default_base_and_utf8_content(self):
        fake = self._fake_service()
        result = self._call(fake, _Upload('../../guide.md', '\ufeff# 标题\n正文'.encode('utf-8')))
        self.assertEqual(result['knowledge_base_id'], 'kb-default')
        self.assertEqual(result['chunk_count'], 3)
        kwargs = fake.add_document_and_chunk.call_args.kwargs
        self.assertEqual(kwargs['name'], 'guide.md')
        self.assertEqual(kwargs['content'], '# 标题\n正文')
        self.assertEqual(kwargs['vendor'], 'all')
        self.assertIsNone(kwargs['platform'])
        self.assertEqual(kwargs['knowledge_source_type'], 'user_document')
        self.assertEqual(kwargs['source_trust_level'], 'internal')
        self.assertEqual(kwargs['source'], 'upload:guide.md')
        self.assertEqual(kwargs['tenant_id'], 'tenant-1')
        self.assertEqual(kwargs['metadata'], {})

    def test_upload_accepts_selected_base_and_metadata(self):
        fake = self._fake_service(bases=[{'id': 'kb-1', 'name': '网络文档'}])
        result = self._call(
            fake,
            _Upload('run.log', 'line1\nline2'.encode('utf-8')),
            {
                'knowledge_base_id': 'kb-1',
                'vendor': 'Huawei',
                'platform': 'VRP',
                'directory_path': '官方文档/Huawei',
            },
        )
        self.assertEqual(result['knowledge_base_id'], 'kb-1')
        fake.get_or_create_default_knowledge_base.assert_not_called()
        kwargs = fake.add_document_and_chunk.call_args.kwargs
        self.assertEqual(kwargs['vendor'], 'Huawei')
        self.assertEqual(kwargs['platform'], 'VRP')
        self.assertEqual(kwargs['metadata'], {'source_relative_path': '官方文档/Huawei'})

    def test_upload_rejects_invalid_inputs(self):
        fake = self._fake_service()
        cases = (
            (None, '请选择要上传的文档'),
            (_Upload('', b'x'), '上传文件缺少文件名'),
            (_Upload('guide.pdf', b'x'), '仅支持'),
            (_Upload('guide.md', b''), '上传文件不能为空'),
            (_Upload('guide.md', b'x', size=services.MAX_UPLOAD_BYTES + 1), '不能超过'),
            (_Upload('guide.md', '中文'.encode('gbk')), 'UTF-8'),
            (_Upload('guide.md', b'   \n'), '文档内容不能为空'),
        )
        for upload, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesMessage(ValueError, message):
                    self._call(fake, upload)
        fake.add_document_and_chunk.assert_not_called()

    def test_upload_rejects_unknown_knowledge_base(self):
        fake = self._fake_service(bases=[{'id': 'kb-other'}])
        with self.assertRaisesMessage(ValueError, '知识库不存在'):
            self._call(
                fake,
                _Upload('guide.md', b'content'),
                {'knowledge_base_id': 'kb-missing'},
            )
        fake.add_document_and_chunk.assert_not_called()


class AiCenterViewTests(SimpleTestCase):
    def test_ai_center_permissions(self):
        self.assertEqual(KnowledgeAssistantViewSet.rbac_permissions['status'], 'netops.knowledge.view')
        self.assertEqual(KnowledgeAssistantViewSet.rbac_permissions['models'], 'netops.knowledge.view')
        self.assertEqual(KnowledgeAssistantViewSet.rbac_permissions['stream'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeProviderViewSet.rbac_permissions['list'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeProviderViewSet.rbac_permissions['security'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeModelViewSet.rbac_permissions['create'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeUatViewSet.rbac_permissions['list'], 'netops.knowledge.view')
        self.assertEqual(KnowledgeUatViewSet.rbac_permissions['sign'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeConversationViewSet.rbac_permissions['feedback'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeConversationViewSet.rbac_permissions['model'], 'netops.knowledge.manage')
        self.assertEqual(KnowledgeDocumentViewSet.rbac_permissions['upload'], 'netops.knowledge.manage')

    def test_uat_list_passes_tenant_and_filters(self):
        fake = mock.Mock()
        fake.CAMPAIGN_ID = 'campaign'
        fake.list_uat_cases.return_value = {'items': [], 'total': 0}
        with mock.patch.object(uat, '_service', return_value=fake):
            uat.list_cases({'suite': 'UAT-01', 'status': 'pending'}, {'username': 't'})
        kwargs = fake.list_uat_cases.call_args.kwargs
        self.assertEqual(kwargs['suite'], 'UAT-01')
        self.assertEqual(kwargs['status'], 'pending')
        self.assertTrue(kwargs['tenant_id'])

    def test_uat_sign_requires_decision(self):
        fake = mock.Mock()
        fake.CAMPAIGN_ID = 'campaign'
        with mock.patch.object(uat, '_service', return_value=fake):
            with self.assertRaisesMessage(ValueError, 'decision 不能为空'):
                uat.sign_case('UAT-HUA-01', {}, {'username': 't'})
            uat.sign_case('UAT-HUA-01', {'decision': 'approved'}, {'username': 't'})
        kwargs = fake.sign_uat_case.call_args.kwargs
        self.assertEqual(kwargs['decision'], 'approved')
        self.assertEqual(fake.sign_uat_case.call_args.args[0], 'UAT-HUA-01')

    def test_uat_case_detail_missing(self):
        fake = mock.Mock()
        fake.CAMPAIGN_ID = 'campaign'
        fake.list_uat_cases.return_value = {'items': []}
        with mock.patch.object(uat, '_service', return_value=fake):
            with self.assertRaisesMessage(LookupError, 'UAT 用例不存在'):
                uat.case_detail('missing', {'username': 't'})
