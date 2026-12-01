"""运行报表路由。"""
from rest_framework.routers import DefaultRouter

from .views import ReportSubscriptionViewSet, ReportsViewSet

router = DefaultRouter()
router.register('reports', ReportsViewSet, basename='netops-report')
router.register(
    'report-subscriptions', ReportSubscriptionViewSet,
    basename='netops-report-subscription',
)

urlpatterns = [*router.urls]
