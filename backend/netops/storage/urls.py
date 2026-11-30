"""对象存储路由。"""
from rest_framework.routers import DefaultRouter

from .views import StorageViewSet

router = DefaultRouter()
router.register('storage', StorageViewSet, basename='netops-storage')

urlpatterns = [*router.urls]