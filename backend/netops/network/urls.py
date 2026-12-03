"""Wave 4：网络 CMDB、IPAM、对账与 IP 定位路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .ipam_endpoint_views import IpamEndpointDetailView, IpamEndpointListView
from .ipam_event_views import IpamEventIngestView, IpamEventListView
from .routing_context_views import IpamRoutingContextViewSet
from .views import (
    AddressSpaceViewSet,
    AddressViewSet,
    AggregateViewSet,
    AsnViewSet,
    CmdbInterfaceListView,
    CmdbInterfaceMonitoringProfileView,
    CmdbInterfaceSyncStatusView,
    CmdbInterfaceSyncView,
    CmdbMappingViewSet,
    CmdbResourceViewSet,
    DevicePanoramaView,
    DeviceTypeViewSet,
    FhrpGroupViewSet,
    InterfacePrefixViewSet,
    IpInventoryViewSet,
    IpLocatorViewSet,
    LeaseViewSet,
    OdfViewSet,
    PoolViewSet,
    RackAssetCatalogView,
    RackAssetResolveView,
    RackDeviceViewSet,
    RackQualityViewSet,
    RackTypeViewSet,
    RackViewSet,
    ReconciliationViewSet,
    RirViewSet,
    RouteTargetViewSet,
    SiteViewSet,
    SubnetViewSet,
    VipViewSet,
    VlanBusinessBindingViewSet,
    VlanGroupViewSet,
    VlanViewSet,
    VrfViewSet,
)

router = DefaultRouter()
router.register('cmdb-sites', SiteViewSet, basename='netops-cmdb-site')
router.register('cmdb-racks', RackViewSet, basename='netops-cmdb-rack')
router.register('cmdb-vrfs', VrfViewSet, basename='netops-cmdb-vrf')
router.register('cmdb-vlans', VlanViewSet, basename='netops-cmdb-vlan')
router.register(
    'cmdb-vlan-business-bindings', VlanBusinessBindingViewSet,
    basename='netops-cmdb-vlan-binding',
)
router.register('cmdb-device-types', DeviceTypeViewSet, basename='netops-cmdb-device-type')
router.register('cmdb-rack-types', RackTypeViewSet, basename='netops-cmdb-rack-type')
router.register('cmdb-rack-devices', RackDeviceViewSet, basename='netops-cmdb-rack-device')
router.register(
    'rack-data-quality', RackQualityViewSet,
    basename='netops-rack-data-quality',
)
router.register('cmdb-odf', OdfViewSet, basename='netops-cmdb-odf')
router.register('cmdb-mappings', CmdbMappingViewSet, basename='netops-cmdb-mapping')
router.register(
    'cmdb-resources', CmdbResourceViewSet, basename='netops-cmdb-resource',
)
router.register('ipam-address-spaces', AddressSpaceViewSet, basename='netops-ipam-space')
router.register(
    'ipam-fhrp-groups', FhrpGroupViewSet, basename='netops-ipam-fhrp-group',
)
router.register('ipam-vips', VipViewSet, basename='netops-ipam-vip')
router.register('ipam-pools', PoolViewSet, basename='netops-ipam-pool')
router.register('ipam-leases', LeaseViewSet, basename='netops-ipam-lease')
router.register('ipam-vlan-groups', VlanGroupViewSet, basename='netops-ipam-vlan-group')
router.register('ipam-route-targets', RouteTargetViewSet, basename='netops-ipam-route-target')
router.register('ipam-rirs', RirViewSet, basename='netops-ipam-rir')
router.register('ipam-aggregates', AggregateViewSet, basename='netops-ipam-aggregate')
router.register('ipam-asns', AsnViewSet, basename='netops-ipam-asn')
router.register('ipam-subnets', SubnetViewSet, basename='netops-ipam-subnet')
router.register('ipam-addresses', AddressViewSet, basename='netops-ipam-address')
router.register(
    'ipam-interface-prefixes', InterfacePrefixViewSet,
    basename='netops-ipam-interface-prefix',
)
router.register('ipam-inventory', IpInventoryViewSet, basename='netops-ipam-inventory')
router.register(
    'ipam-routing-contexts', IpamRoutingContextViewSet,
    basename='netops-ipam-routing-context',
)
router.register('reconciliation', ReconciliationViewSet, basename='netops-reconciliation')
router.register('ip-locator', IpLocatorViewSet, basename='netops-ip-locator')

urlpatterns = [
    *router.urls,
    path(
        'cmdb/interfaces/',
        CmdbInterfaceListView.as_view(),
        name='netops-cmdb-interface-list',
    ),
    path(
        'rack-assets/catalog/',
        RackAssetCatalogView.as_view(),
        name='netops-rack-asset-catalog',
    ),
    path(
        'rack-assets/resolve/',
        RackAssetResolveView.as_view(),
        name='netops-rack-asset-resolve',
    ),
    path(
        'cmdb/interfaces/sync/',
        CmdbInterfaceSyncView.as_view(),
        name='netops-cmdb-interface-sync',
    ),
    path(
        'cmdb/interfaces/sync/<str:job_id>/',
        CmdbInterfaceSyncStatusView.as_view(),
        name='netops-cmdb-interface-sync-status',
    ),
    path(
        'cmdb/interfaces/<path:interface_id>/monitoring-profile/',
        CmdbInterfaceMonitoringProfileView.as_view(),
        name='netops-cmdb-interface-monitoring-profile',
    ),
    path(
        'ipam/device-panorama/<str:device_id>/',
        DevicePanoramaView.as_view(),
        name='netops-ipam-device-panorama',
    ),
    path(
        'ipam/endpoints/',
        IpamEndpointListView.as_view(),
        name='netops-ipam-endpoint-list',
    ),
    path(
        'ipam/endpoints/<str:observation_id>/',
        IpamEndpointDetailView.as_view(),
        name='netops-ipam-endpoint-detail',
    ),
    path(
        'ipam/events/ingest/',
        IpamEventIngestView.as_view(),
        name='netops-ipam-event-ingest',
    ),
    path(
        'ipam/events/',
        IpamEventListView.as_view(),
        name='netops-ipam-event-list',
    ),
]