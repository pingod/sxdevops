"""平台注册与版本路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    PlatformProfileViewSet,
    PlatformRegistryViewSet,
    PlatformReleaseViewSet,
)

router = DefaultRouter()
router.register('platforms', PlatformRegistryViewSet, basename='netops-platform')
router.register(
    'platforms/profiles', PlatformProfileViewSet, basename='netops-platform-profile'
)
router.register(
    'platforms/releases', PlatformReleaseViewSet, basename='netops-platform-release'
)

urlpatterns = [*router.urls]