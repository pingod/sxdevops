"""知识库与文档治理的单元测试（不访问 nexora 数据库）。"""
import os
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.knowledge import assistant, catalog, services, sources
from netops.knowledge.urls import router
from netops.knowledge.views import (
    KnowledgeBaseViewSet,
    KnowledgeCatalogViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeOverviewViewSet,
    KnowledgeReindexJobViewSet,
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
                'knowledge/conversations',
                'knowledge/assistant',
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