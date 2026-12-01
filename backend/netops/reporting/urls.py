"""运行报表路由。"""
from rest_framework.routers import DefaultRouter

from .views import CustomReportViewSet, ReportSubscriptionViewSet, ReportsViewSet

router = DefaultRouter()
router.register('reports', ReportsViewSet, basename='netops-report')
router.register('custom-reports', CustomReportViewSet, basename='netops-custom-report')
router.register(
    'report-subscriptions', ReportSubscriptionViewSet,
    basename='netops-report-subscription',
)

urlpatterns = [*router.urls]
