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
from netops.storage.views import StorageViewSet


class StorageRouteTests(SimpleTestCase):
    def test_wave8_storage_routes_are_registered(self):
        prefixes = {prefix for prefix, _viewset, _basename in router.registry}
        self.assertEqual(prefixes, {'storage'})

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