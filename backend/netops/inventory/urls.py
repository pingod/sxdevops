"""Wave 1：凭据、设备、接口、标签与服务器资产路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .asset_views import (
    AssetSummaryView,
    AssetTreeView,
    InventorySummaryView,
    ServerAssetDetailView,
    ServerAssetListView,
    ServerAssetOptionsView,
    ServerAssetVerifyView,
)
from .views import (
    CredentialViewSet,
    DeviceViewSet,
    StackMemberViewSet,
    TagViewSet,
)
from .web_profile_views import (
    ServerWebProfileDetailView,
    ServerWebProfileListView,
)

router = DefaultRouter()
router.register('credentials', CredentialViewSet, basename='netops-credential')
router.register('devices', DeviceViewSet, basename='netops-device')
router.register('stack-members', StackMemberViewSet, basename='netops-stack-member')
router.register('tags', TagViewSet, basename='netops-tag')

urlpatterns = [
    path(
        'assets/summary/',
        AssetSummaryView.as_view(),
        name='netops-asset-summary',
    ),
    path(
        'assets/tree/',
        AssetTreeView.as_view(),
        name='netops-asset-tree',
    ),
    path(
        'inventory/summary/',
        InventorySummaryView.as_view(),
        name='netops-inventory-summary',
    ),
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
        'assets/servers/<str:asset_id>/verify/',
        ServerAssetVerifyView.as_view(),
        name='netops-server-asset-verify',
    ),
    path(
        'assets/servers/<str:asset_id>/web-profiles/',
        ServerWebProfileListView.as_view(),
        name='netops-server-web-profile-list',
    ),
    path(
        'assets/servers/<str:asset_id>/web-profiles/<str:profile_id>/',
        ServerWebProfileDetailView.as_view(),
        name='netops-server-web-profile-detail',
    ),
    path(
        'assets/servers/<str:asset_id>/',
        ServerAssetDetailView.as_view(),
        name='netops-server-asset-detail',
    ),
    *router.urls,
]
