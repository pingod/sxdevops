"""对象存储状态与浏览的单元测试（不连接 S3）。"""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.storage import migrations as storage_migrations
from netops.storage import services
from netops.storage.urls import router
from netops.storage.views import (
    StorageMigrationViewSet,
    StorageProviderViewSet,
    StorageUsageViewSet,
    StorageViewSet,
)


class StorageRouteTests(SimpleTestCase):
    def test_wave8_storage_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(
            prefixes,
            {'storage', 'storage/providers', 'storage/usages', 'storage/migrations'},
        )

    def test_app_is_installed(self):
        config = django_apps.get_app_config('netops_storage')
        self.assertEqual(config.name, 'netops.storage')

    def test_storage_routes_are_reversible(self):
        self.assertEqual(
            reverse('netops-storage-status'), '/api/netops/storage/status/'
        )
        self.assertEqual(
            reverse('netops-storage-objects'), '/api/netops/storage/objects/'
        )
        self.assertEqual(
            reverse('netops-storage-content'),
            '/api/netops/storage/objects/content/',
        )
        self.assertEqual(
            reverse('netops-storage-upload'), '/api/netops/storage/upload/'
        )
        self.assertEqual(
            reverse('netops-storage-delete-object'),
            '/api/netops/storage/objects/delete/',
        )
        self.assertEqual(
            reverse('netops-storage-provider-list'),
            '/api/netops/storage/providers/',
        )
        self.assertEqual(
            reverse('netops-storage-provider-test'),
            '/api/netops/storage/providers/test/',
        )
        self.assertEqual(
            reverse('netops-storage-usage-list'),
            '/api/netops/storage/usages/',
        )
        self.assertEqual(
            reverse('netops-storage-usage-test', kwargs={'pk': 'config_backup'}),
            '/api/netops/storage/usages/config_backup/test/',
        )
        self.assertEqual(
            reverse(
                'netops-storage-provider-test-saved',
                kwargs={'pk': 'provider-1'},
            ),
            '/api/netops/storage/providers/provider-1/test/',
        )
        self.assertEqual(
            reverse('netops-storage-migration-list'),
            '/api/netops/storage/migrations/',
        )
        self.assertEqual(
            reverse('netops-storage-migration-detail', kwargs={'pk': 'smig_1'}),
            '/api/netops/storage/migrations/smig_1/',
        )


class StorageFeatureTests(SimpleTestCase):
    @override_settings(NETOPS_MODULES=['core', 'storage'])
    def test_wave8_storage_permissions_follow_module_switch(self):
        self.assertTrue(features.permission_enabled('netops.storage.view'))
        self.assertTrue(features.permission_enabled('netops.storage.manage'))

    @override_settings(NETOPS_MODULES=['core'])
    def test_wave8_storage_permissions_hidden_without_module(self):
        self.assertFalse(features.permission_enabled('netops.storage.view'))

    def test_view_is_gated_by_storage_module(self):
        self.assertEqual(StorageViewSet.netops_module, 'storage')
        self.assertEqual(
            StorageViewSet.rbac_permissions['status'], 'netops.storage.view'
        )
        self.assertEqual(
            StorageViewSet.rbac_permissions['objects'], 'netops.storage.manage'
        )
        self.assertEqual(
            StorageViewSet.rbac_permissions['content'], 'netops.storage.manage'
        )
        self.assertEqual(
            StorageViewSet.rbac_permissions['upload'], 'netops.storage.manage'
        )
        self.assertEqual(
            StorageViewSet.rbac_permissions['delete_object'], 'netops.storage.manage'
        )

    def test_provider_view_is_gated_by_storage_module(self):
        self.assertEqual(StorageProviderViewSet.netops_module, 'storage')
        self.assertEqual(
            StorageProviderViewSet.rbac_permissions['list'], 'netops.storage.view'
        )
        self.assertEqual(
            StorageProviderViewSet.rbac_permissions['retrieve'],
            'netops.storage.view',
        )
        for action in (
            'create', 'update', 'partial_update', 'destroy', 'test', 'test_saved'
        ):
            self.assertEqual(
                StorageProviderViewSet.rbac_permissions[action],
                'netops.storage.manage',
            )


class StoragePayloadTests(SimpleTestCase):
    def test_only_config_objects_can_be_read(self):
        with self.assertRaisesMessage(ValueError, '只能读取配置文件对象'):
            services._config_object_key('configs/router.txt')

    def test_object_key_traversal_is_rejected(self):
        with self.assertRaises(ValueError):
            services._config_object_key('../../etc/passwd.cfg')

    def test_delimiter_is_validated_before_storage_call(self):
        with self.assertRaisesMessage(ValueError, 'delimiter'):
            services.list_objects(delimiter='|')

    def test_page_size_is_bounded(self):
        with self.assertRaisesMessage(ValueError, 'page_size'):
            services.list_objects(page_size=5000)

    def test_download_filename_is_sanitized(self):
        self.assertEqual(
            services._download_filename('configs/r1/Router A.cfg.gz'),
            'Router_A.cfg',
        )
        self.assertEqual(services._download_filename('x'), 'x.cfg')


class StorageProviderPayloadTests(SimpleTestCase):
    def _payload(self, **overrides):
        payload = {
            'name': 'prod-s3',
            'backend': 's3',
            'endpoint_url': 'https://s3.example.com',
            'bucket': 'netops-backup',
            'region': 'us-east-1',
        }
        payload.update(overrides)
        return payload

    def test_valid_payload_gets_safe_defaults(self):
        values = services._validate_provider(self._payload())
        self.assertEqual(values['backend'], 's3')
        self.assertTrue(values['force_path_style'])
        self.assertTrue(values['verify_tls'])
        self.assertFalse(values['is_default'])

    def test_endpoint_with_credentials_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'endpoint_url'):
            services._validate_provider(
                self._payload(endpoint_url='https://demo:demo@shost.example.com')
            )

    def test_non_http_endpoint_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'endpoint_url'):
            services._validate_provider(self._payload(endpoint_url='ftp://s3.example.com'))

    def test_invalid_bucket_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 'bucket'):
            services._validate_provider(self._payload(bucket='a'))

    def test_unknown_backend_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 's3 或 local'):
            services._validate_provider(self._payload(backend='ftp'))

    def test_local_backend_uses_absolute_root_and_default_bucket(self):
        values = services._validate_provider(self._payload(
            backend='local', endpoint_url='/var/lib/netops-blob', bucket='',
        ))
        self.assertEqual(values['backend'], 'local')
        self.assertEqual(values['endpoint_url'], '/var/lib/netops-blob')
        self.assertEqual(values['bucket'], 'local')
        self.assertEqual(values['region'], 'local')

    def test_local_backend_rejects_relative_root(self):
        with self.assertRaisesMessage(ValueError, '绝对路径'):
            services._validate_provider(self._payload(
                backend='local', endpoint_url='relative/path',
            ))
        with self.assertRaisesMessage(ValueError, '文件系统根'):
            services._validate_provider(self._payload(
                backend='local', endpoint_url='/',
            ))

    def test_boolean_fields_accept_string_forms(self):
        values = services._validate_provider(
            self._payload(force_path_style='false', verify_tls='true')
        )
        self.assertFalse(values['force_path_style'])
        self.assertTrue(values['verify_tls'])
        with self.assertRaisesMessage(ValueError, 'force_path_style'):
            services._validate_provider(self._payload(force_path_style='maybe'))

    def test_unsaved_provider_test_requires_credentials(self):
        with self.assertRaisesMessage(ValueError, 'Access Key'):
            services.test_provider(self._payload())

    def test_upload_requires_a_file(self):
        with self.assertRaisesMessage(ValueError, '请选择要上传的文件'):
            services.upload_object(None, None)

    def test_upload_rejects_empty_and_oversized_files(self):
        class FakeUpload:
            name = 'x.bin'

            def __init__(self, size):
                self.size = size

        with self.assertRaisesMessage(ValueError, '文件为空'):
            services.upload_object(None, FakeUpload(0))
        with self.assertRaisesMessage(ValueError, '100 MB'):
            services.upload_object(None, FakeUpload(services.UPLOAD_MAX_BYTES + 1))

    def test_delete_object_requires_a_key(self):
        with self.assertRaisesMessage(ValueError, 'object_key'):
            services.delete_object(None, '')

    def test_builtin_provider_cannot_be_mutated(self):
        with self.assertRaisesMessage(ValueError, '内置'):
            services.update_provider('environment', {})
        with self.assertRaisesMessage(ValueError, '内置'):
            services.delete_provider('environment')

    def test_access_key_is_masked(self):
        self.assertEqual(services._mask_access_key(''), '')
        self.assertEqual(services._mask_access_key('short'), '••••••••')
        masked = services._mask_access_key('AKIAABCDEF0123456789')
        self.assertTrue(masked.startswith('AKIA'))
        self.assertNotIn('12345678', masked)



class StorageUsageTests(SimpleTestCase):
    def test_usage_rejects_unknown_purpose(self):
        with self.assertRaisesMessage(LookupError, '不支持的存储用途'):
            services.save_usage('unknown', {'provider_mode': 'default'})

    def test_usage_rejects_unknown_mode(self):
        with self.assertRaisesMessage(ValueError, 'provider_mode'):
            services.save_usage('config_backup', {'provider_mode': 'somewhere'})

    def test_usage_profile_mode_requires_provider(self):
        with self.assertRaisesMessage(ValueError, 'profile'):
            services.save_usage('config_backup', {'provider_mode': 'profile'})
        with self.assertRaisesMessage(ValueError, 'profile'):
            services.save_usage(
                'config_backup',
                {'provider_mode': 'profile', 'provider_id': 'environment'},
            )

    def test_usage_rejects_invalid_bucket_and_prefix(self):
        with self.assertRaisesMessage(ValueError, 'bucket_override'):
            services.save_usage(
                'config_backup',
                {'provider_mode': 'default', 'bucket_override': 'a'},
            )
        with self.assertRaisesMessage(ValueError, 'key_prefix'):
            services.save_usage(
                'config_backup',
                {'provider_mode': 'default', 'key_prefix': '../etc'},
            )

    def test_usage_permissions(self):
        self.assertEqual(StorageUsageViewSet.netops_module, 'storage')
        self.assertEqual(
            StorageUsageViewSet.rbac_permissions['list'], 'netops.storage.view'
        )
        self.assertEqual(
            StorageUsageViewSet.rbac_permissions['update'],
            'netops.storage.manage',
        )
        self.assertEqual(
            StorageUsageViewSet.rbac_permissions['test'],
            'netops.storage.manage',
        )


class StorageUsageBulkTests(SimpleTestCase):
    class Profile:
        def __init__(self, profile_id, source='database', bucket='default-bucket'):
            self.id = profile_id
            self.source = source
            self.bucket = bucket
            self.name = profile_id
            self.endpoint_url = ''

    class Binding:
        def __init__(self, purpose, mode='profile', provider_id='sp-old',
                     bucket_override='', key_prefix='configs'):
            self.purpose = purpose
            self.provider_mode = mode
            self.provider_id = provider_id
            self.bucket_override = bucket_override
            self.key_prefix = key_prefix

    class Module:
        USAGE_PURPOSES = ('config_backup', 'pam_recording')

        def __init__(self):
            self.profiles = {
                'sp-old': StorageUsageBulkTests.Profile('sp-old', bucket='old-bucket'),
                'sp-new': StorageUsageBulkTests.Profile('sp-new', bucket='new-default'),
            }
            self.bindings = {
                'config_backup': StorageUsageBulkTests.Binding('config_backup'),
                'pam_recording': StorageUsageBulkTests.Binding(
                    'pam_recording', key_prefix='pam',
                ),
            }

        def get_storage_provider_config(self, provider_id):
            return self.profiles[provider_id]

        def resolve_storage_usage(self, purpose):
            binding = self.bindings[purpose]
            return binding, self.profiles[binding.provider_id]

        def normalize_relative_prefix(self, value):
            text = str(value or '').strip().strip('/')
            if '..' in text:
                raise ValueError('不安全前缀')
            return text

    class Connection:
        def __init__(self, module):
            self.module = module
            self.committed = False
            self.rolled_back = False

        def execute(self, sql, params):
            mode, provider_id, bucket, prefix, _now, purpose = params
            binding = self.module.bindings[purpose]
            binding.provider_mode = mode
            binding.provider_id = provider_id
            binding.bucket_override = bucket
            binding.key_prefix = prefix
            return SimpleNamespace(rowcount=1)

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

    def _run_bulk(self, payload):
        module = self.Module()
        connection = self.Connection(module)
        context = mock.MagicMock()
        context.__enter__.return_value = connection
        context.__exit__.return_value = False
        with mock.patch.object(services, '_storage', return_value=module), \
                mock.patch.object(services, 'engine_connection', return_value=context), \
                mock.patch.object(
                    storage_migrations, 'create_migration',
                    return_value={'id': 'smig-1'},
                ) as create:
            payload = services.bulk_save_usages(payload, SimpleNamespace(username='tester'))
        return module, connection, create, payload

    def test_bulk_payload_is_validated_before_writing(self):
        with self.assertRaisesMessage(ValueError, 'purposes 必须是非空数组'):
            services.bulk_save_usages({})
        with self.assertRaisesMessage(ValueError, '用途重复'):
            services.bulk_save_usages(
                {'purposes': ['config_backup', 'config_backup'],
                 'provider_mode': 'default'},
            )
        with self.assertRaisesMessage(ValueError, 'provider_mode'):
            services.bulk_save_usages(
                {'purposes': ['config_backup'], 'provider_mode': 'somewhere'},
            )

    def test_bulk_switch_creates_migration_with_buckets_and_prefixes(self):
        module, connection, create, payload = self._run_bulk({
            'purposes': ['config_backup'],
            'provider_mode': 'profile',
            'provider_id': 'sp-new',
            'bucket_override': 'new-bucket',
            'key_prefix': 'new/configs',
            'migrate': True,
            'overwrite': True,
        })
        self.assertTrue(connection.committed)
        self.assertEqual(payload['updated'], 1)
        self.assertEqual(payload['migrations_created'], 1)
        self.assertEqual(payload['items'][0]['migration']['id'], 'smig-1')
        binding = module.bindings['config_backup']
        self.assertEqual(binding.provider_id, 'sp-new')
        self.assertEqual(binding.key_prefix, 'new/configs')
        create.assert_called_once()
        args = create.call_args.args[1]
        self.assertEqual(args['source_provider_id'], 'sp-old')
        self.assertEqual(args['target_provider_id'], 'sp-new')
        self.assertEqual(args['source_bucket'], 'old-bucket')
        self.assertEqual(args['target_bucket'], 'new-bucket')
        self.assertEqual(args['prefix'], 'configs')
        self.assertEqual(args['target_prefix'], 'new/configs')
        self.assertTrue(args['overwrite'])

    def test_bulk_switch_skips_migration_for_same_provider(self):
        _module, _connection, create, payload = self._run_bulk({
            'purposes': ['config_backup'],
            'provider_mode': 'profile',
            'provider_id': 'sp-old',
            'migrate': True,
        })
        self.assertEqual(payload['migrations_created'], 0)
        self.assertIn('相同', payload['items'][0]['skipped_reason'])
        create.assert_not_called()

    def test_bulk_permission_mapping(self):
        self.assertEqual(
            StorageUsageViewSet.rbac_permissions['bulk'],
            'netops.storage.manage',
        )

    def test_migration_bucket_is_validated(self):
        self.assertEqual(storage_migrations._bucket(''), '')
        self.assertEqual(storage_migrations._bucket('backup-01'), 'backup-01')
        with self.assertRaisesMessage(ValueError, 'Bucket 名称不合法'):
            storage_migrations._bucket('a')


class StorageLocalListingTests(SimpleTestCase):
    def _profile(self, root):
        return type('Profile', (), {
            'source': 'database',
            'backend': 'local',
            'endpoint_url': root,
            'bucket': 'local',
        })()

    def test_local_listing_splits_folders_and_pages(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, 'a.cfg').write_text('a', encoding='utf-8')
            Path(root, 'sub').mkdir()
            Path(root, 'sub', 'b.cfg').write_text('bb', encoding='utf-8')
            Path(root, 'sub', 'deep').mkdir()
            Path(root, 'sub', 'deep', 'c.txt').write_text('ccc', encoding='utf-8')
            profile = self._profile(root)
            items, folders, token, truncated = services._local_listing(
                profile, '', '/', None, 10,
            )
            self.assertEqual([item['object_key'] for item in items], ['a.cfg'])
            self.assertEqual(folders, ['sub/'])
            self.assertFalse(truncated)
            self.assertIsNone(token)

            items, folders, token, truncated = services._local_listing(
                profile, '', '', None, 2,
            )
            self.assertEqual(
                [item['object_key'] for item in items],
                ['a.cfg', 'sub/b.cfg'],
            )
            self.assertEqual(folders, [])
            self.assertTrue(truncated)
            self.assertEqual(token, '2')
            items, _folders, token, truncated = services._local_listing(
                profile, '', '', token, 2,
            )
            self.assertEqual(
                [item['object_key'] for item in items],
                ['sub/deep/c.txt'],
            )
            self.assertFalse(truncated)
            self.assertIsNone(token)

    def test_local_listing_rejects_invalid_token(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesMessage(ValueError, 'continuation_token'):
                services._local_listing(
                    self._profile(root), '', '', 'abc', 10,
                )


class StorageMigrationCopyTests(SimpleTestCase):
    def _services(self, source_root, target_root):
        from netops.engine.services import storage_service

        return (
            storage_service.StorageService(
                storage_service.LocalStorageBackend(source_root, bucket='local')
            ),
            storage_service.StorageService(
                storage_service.LocalStorageBackend(target_root, bucket='local')
            ),
        )

    def test_copy_verifies_sha256_and_skips_existing(self):
        with tempfile.TemporaryDirectory() as source_root, \
                tempfile.TemporaryDirectory() as target_root:
            Path(source_root, 'configs').mkdir()
            Path(source_root, 'configs', 'r1.cfg').write_text('hostname r1', encoding='utf-8')
            source, target = self._services(source_root, target_root)
            result = storage_migrations.copy_object(
                source, target, 'configs/r1.cfg', 'copy/r1.cfg', verify=True,
            )
            self.assertEqual(result['status'], 'copied')
            self.assertTrue(result['verified'])
            self.assertEqual(
                Path(target_root, 'copy', 'r1.cfg').read_text(encoding='utf-8'),
                'hostname r1',
            )
            skipped = storage_migrations.copy_object(
                source, target, 'configs/r1.cfg', 'copy/r1.cfg', verify=True,
            )
            self.assertEqual(skipped['status'], 'skipped')

    def test_target_key_keeps_relative_paths(self):
        self.assertEqual(
            storage_migrations._target_key('configs/r1.cfg', 'configs', 'backup'),
            'backup/r1.cfg',
        )
        self.assertEqual(
            storage_migrations._target_key('configs/r1.cfg', 'configs/', ''),
            'r1.cfg',
        )
        self.assertEqual(
            storage_migrations._target_key('r1.cfg', '', ''),
            'r1.cfg',
        )

    def test_migration_view_permissions(self):
        self.assertEqual(StorageMigrationViewSet.netops_module, 'storage')
        self.assertEqual(
            StorageMigrationViewSet.rbac_permissions['list'], 'netops.storage.view'
        )
        self.assertEqual(
            StorageMigrationViewSet.rbac_permissions['create'],
            'netops.storage.manage',
        )


class StorageUsageAuditTests(SimpleTestCase):
    class Binding:
        def __init__(self, purpose, key_prefix='configs'):
            self.purpose = purpose
            self.provider_mode = 'profile'
            self.provider_id = 'sp-local'
            self.bucket_override = None
            self.key_prefix = key_prefix

    class Module:
        USAGE_PURPOSES = ('config_backup', 'pam_recording')
        BUILTIN_PROVIDER_ID = 'environment'

        def __init__(self, root):
            from netops.engine.services import storage_service

            self.StorageError = storage_service.StorageError
            self.LocalStorageBackend = storage_service.LocalStorageBackend
            self.StorageService = storage_service.StorageService
            self.profile = SimpleNamespace(
                id='sp-local', source='database', backend='local',
                endpoint_url=root, bucket='local', name='local-store',
            )
            self.bindings = {
                'config_backup': StorageUsageAuditTests.Binding('config_backup'),
                'pam_recording': StorageUsageAuditTests.Binding(
                    'pam_recording', key_prefix='pam',
                ),
            }

        def normalize_relative_prefix(self, value):
            from netops.engine.services import storage_service

            return storage_service.normalize_relative_prefix(value)

        def get_storage_provider_config(self, provider_id):
            return self.profile

        def effective_storage_provider(self):
            return self.profile

        def resolve_storage_usage(self, purpose):
            return self.bindings[purpose], self.profile

    class Connection:
        def __init__(self, rows):
            self.rows = rows
            self.sql = ''

        def execute(self, sql, params):
            self.sql = sql
            return SimpleNamespace(fetchall=lambda: self.rows)

    def _rows(self, sha256):
        return [
            {'id': 'snap-a', 'object_key': 'configs/a.cfg', 'object_size': 5,
             'object_sha256': sha256, 'storage_bucket': 'local',
             'storage_config_id': 'sp-local'},
            {'id': 'snap-c', 'object_key': 'configs/c.cfg', 'object_size': 10,
             'object_sha256': '', 'storage_bucket': 'local',
             'storage_config_id': 'sp-local'},
            {'id': 'snap-gone', 'object_key': 'configs/gone.cfg', 'object_size': 5,
             'object_sha256': '', 'storage_bucket': 'local',
             'storage_config_id': 'sp-local'},
            {'id': 'snap-old', 'object_key': 'old/d.cfg', 'object_size': 5,
             'object_sha256': '', 'storage_bucket': 'local',
             'storage_config_id': 'sp-old'},
        ]

    def _prepare(self, root):
        Path(root, 'configs').mkdir()
        Path(root, 'configs', 'a.cfg').write_text('alpha', encoding='utf-8')
        Path(root, 'configs', 'b.cfg').write_text('beta', encoding='utf-8')
        Path(root, 'configs', 'c.cfg').write_text('gama', encoding='utf-8')
        Path(root, 'configs', 'readme.txt').write_text('note', encoding='utf-8')

    def _audit(self, root, rows, payload=None):
        from netops.storage import audit

        module = self.Module(root)
        connection = self.Connection(rows)
        context = mock.MagicMock()
        context.__enter__.return_value = connection
        context.__exit__.return_value = False
        with mock.patch.object(services, '_storage', return_value=module), \
                mock.patch.object(audit, 'engine_connection', return_value=context):
            result = audit.audit_usage('config_backup', {
                'provider_mode': 'profile',
                'provider_id': 'sp-local',
                **(payload or {}),
            })
        return result, connection

    def test_audit_classifies_objects_and_references(self):
        import hashlib

        with tempfile.TemporaryDirectory() as root:
            self._prepare(root)
            sha_a = hashlib.sha256(b'alpha').hexdigest()
            result, connection = self._audit(root, self._rows(sha_a))
        summary = result['summary']
        self.assertEqual(result['purpose'], 'config_backup')
        self.assertEqual(result['route']['bucket'], 'local')
        self.assertEqual(result['route']['key_prefix'], 'configs')
        self.assertEqual(summary['objects'], 4)
        self.assertEqual(summary['references'], 4)
        self.assertEqual(summary['matched'], 2)
        self.assertEqual(summary['orphan'], 1)
        self.assertEqual(summary['ignored'], 1)
        self.assertEqual(summary['size_mismatch'], 1)
        self.assertEqual(summary['missing'], 1)
        self.assertEqual(summary['stale_route'], 1)
        self.assertEqual(summary['issue_count'], 4)
        kinds = sorted(issue['kind'] for issue in result['issues'])
        self.assertEqual(
            kinds, ['missing', 'orphan', 'size_mismatch', 'stale_route'],
        )
        self.assertIn('config_snapshots', connection.sql)
        self.assertFalse(result['objects_truncated'])
        self.assertFalse(result['references_truncated'])
        self.assertFalse(result['verify_sha256'])

    def test_audit_verifies_sha256_when_requested(self):
        import hashlib

        with tempfile.TemporaryDirectory() as root:
            self._prepare(root)
            result, _connection = self._audit(
                root,
                self._rows(hashlib.sha256(b'not-alpha').hexdigest()),
                {'verify_sha256': True},
            )
        self.assertTrue(result['verify_sha256'])
        self.assertEqual(result['summary']['sha256_mismatch'], 1)
        kinds = [issue['kind'] for issue in result['issues']]
        self.assertIn('sha256_mismatch', kinds)

        with tempfile.TemporaryDirectory() as root:
            self._prepare(root)
            result, _connection = self._audit(
                root,
                self._rows(hashlib.sha256(b'alpha').hexdigest()),
                {'verify_sha256': True},
            )
        self.assertEqual(result['summary']['sha256_mismatch'], 0)

    def test_audit_truncates_listing_and_references(self):
        from netops.storage import audit

        rows = self._rows('')
        with tempfile.TemporaryDirectory() as root:
            self._prepare(root)
            with mock.patch.object(audit, 'MAX_AUDIT_OBJECTS', 2), \
                    mock.patch.object(audit, 'MAX_AUDIT_REFERENCES', 2):
                result, _connection = self._audit(root, rows)
        self.assertTrue(result['objects_truncated'])
        self.assertTrue(result['references_truncated'])
        self.assertEqual(result['summary']['objects'], 2)
        self.assertEqual(result['summary']['references'], 2)

    def test_audit_rejects_unknown_purpose(self):
        from netops.storage import audit

        module = self.Module('/tmp')
        with mock.patch.object(services, '_storage', return_value=module):
            with self.assertRaisesMessage(LookupError, '不支持的存储用途'):
                audit.audit_usage('unknown', {})

    def test_audit_permission_mapping(self):
        self.assertEqual(
            StorageUsageViewSet.rbac_permissions['audit'],
            'netops.storage.manage',
        )
