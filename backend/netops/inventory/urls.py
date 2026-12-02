"""Wave 1：凭据、设备、接口、标签与服务器资产路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .asset_views import (
    ServerAssetDetailView,
    ServerAssetListView,
    ServerAssetOptionsView,
)
from .views import (
    CredentialViewSet,
    DeviceViewSet,
    StackMemberViewSet,
    TagViewSet,
)

router = DefaultRouter()
router.register('credentials', CredentialViewSet, basename='netops-credential')
router.register('devices', DeviceViewSet, basename='netops-device')
router.register('stack-members', StackMemberViewSet, basename='netops-stack-member')
router.register('tags', TagViewSet, basename='netops-tag')

urlpatterns = [
    path(
        'assets/servers/',
        ServerAssetListView.as_view(),
        name='netops-server-asset-list',
    ),
    path(
        'assets/servers/options/',
        ServerAssetOptionsView.as_view(),
        name='netops-server-asset-options',
    ),
    path(
        'assets/servers/<str:asset_id>/',
        ServerAssetDetailView.as_view(),
        name='netops-server-asset-detail',
    ),
    *router.urls,
]
