"""Wave 4：网络 CMDB、IPAM、对账与 IP 定位路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    AddressSpaceViewSet,
    AddressViewSet,
    IpInventoryViewSet,
    IpLocatorViewSet,
    RackViewSet,
    ReconciliationViewSet,
    SiteViewSet,
    SubnetViewSet,
    VlanViewSet,
    VrfViewSet,
)

router = DefaultRouter()
router.register('cmdb-sites', SiteViewSet, basename='netops-cmdb-site')
router.register('cmdb-racks', RackViewSet, basename='netops-cmdb-rack')
router.register('cmdb-vrfs', VrfViewSet, basename='netops-cmdb-vrf')
router.register('cmdb-vlans', VlanViewSet, basename='netops-cmdb-vlan')
router.register('ipam-address-spaces', AddressSpaceViewSet, basename='netops-ipam-space')
router.register('ipam-subnets', SubnetViewSet, basename='netops-ipam-subnet')
router.register('ipam-addresses', AddressViewSet, basename='netops-ipam-address')
router.register('ipam-inventory', IpInventoryViewSet, basename='netops-ipam-inventory')
router.register('reconciliation', ReconciliationViewSet, basename='netops-reconciliation')
router.register('ip-locator', IpLocatorViewSet, basename='netops-ip-locator')

urlpatterns = router.urls