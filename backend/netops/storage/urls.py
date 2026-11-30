"""对象存储路由。"""
from rest_framework.routers import DefaultRouter

from .views import StorageProviderViewSet, StorageViewSet

router = DefaultRouter()
router.register('storage/providers', StorageProviderViewSet, basename='netops-storage-provider')
router.register('storage', StorageViewSet, basename='netops-storage')

urlpatterns = [*router.urls]