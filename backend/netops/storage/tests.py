"""对象存储状态与浏览的单元测试（不连接 S3）。"""
import os

from django.apps import apps as django_apps
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

# 引擎模块在导入期读取 DATABASE_URL；设置占位值不会建立连接。
os.environ.setdefault('DATABASE_URL', 'postgresql://localhost:5432/nexora')

from netops import features
from netops.storage import services
from netops.storage.urls import router
from netops.storage.views import (
    StorageProviderViewSet,
    StorageUsageViewSet,
    StorageViewSet,
)


class StorageRouteTests(SimpleTestCase):
    def test_wave8_storage_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'storage', 'storage/providers', 'storage/usages'})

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

    def test_non_s3_backend_is_rejected(self):
        with self.assertRaisesMessage(ValueError, 's3'):
            services._validate_provider(self._payload(backend='local'))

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
