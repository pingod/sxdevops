"""对象存储路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    StorageMigrationViewSet,
    StorageProviderViewSet,
    StorageUsageViewSet,
    StorageViewSet,
)

router = DefaultRouter()
router.register('storage/usages', StorageUsageViewSet, basename='netops-storage-usage')
router.register('storage/providers', StorageProviderViewSet, basename='netops-storage-provider')
router.register('storage/migrations', StorageMigrationViewSet, basename='netops-storage-migration')
router.register('storage', StorageViewSet, basename='netops-storage')

urlpatterns = [*router.urls]