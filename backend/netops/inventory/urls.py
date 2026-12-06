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
    ServerAssetRotationStatusView,
    ServerAssetVerifyView,
)
from .diagnostic_views import (
    DiagnosticOptionsView,
    DiagnosticPasteView,
    DiagnosticPlanView,
    DiagnosticRunView,
)
from .interface_history import InterfaceStatusHistoryView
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
        'assets/servers/<str:asset_id>/rotation-status/',
        ServerAssetRotationStatusView.as_view(),
        name='netops-server-asset-rotation-status',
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
    path(
        'devices/diagnostic-options/',
        DiagnosticOptionsView.as_view(),
        name='netops-device-diagnostic-options',
    ),
    path(
        'devices/<str:device_id>/diagnostic-plan/',
        DiagnosticPlanView.as_view(),
        name='netops-device-diagnostic-plan',
    ),
    path(
        'devices/<str:device_id>/diagnostic-run/',
        DiagnosticRunView.as_view(),
        name='netops-device-diagnostic-run',
    ),
    path(
        'devices/<str:device_id>/diagnostic-paste/',
        DiagnosticPasteView.as_view(),
        name='netops-device-diagnostic-paste',
    ),
    path(
        'interfaces/<path:interface_id>/status-history/',
        InterfaceStatusHistoryView.as_view(),
        name='netops-interface-status-history',
    ),
    *router.urls,
]
