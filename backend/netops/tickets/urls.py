"""工单中心、服务申请与 SLA 路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    AssignmentGroupViewSet,
    IncidentTicketViewSet,
    ServiceCatalogViewSet,
    ServiceRequestViewSet,
    SlaConfigViewSet,
    TicketOverviewViewSet,
)

router = DefaultRouter()
router.register('tickets', TicketOverviewViewSet, basename='netops-ticket')
router.register('ticket-incidents', IncidentTicketViewSet, basename='netops-ticket-incident')
router.register(
    'ticket-assignment-groups', AssignmentGroupViewSet, basename='netops-ticket-group'
)
router.register('service-catalog', ServiceCatalogViewSet, basename='netops-service-catalog')
router.register('service-requests', ServiceRequestViewSet, basename='netops-service-request')
router.register('ticket-sla', SlaConfigViewSet, basename='netops-ticket-sla')

urlpatterns = [*router.urls]