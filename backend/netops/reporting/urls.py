"""运行报表路由。"""
from rest_framework.routers import DefaultRouter

from .views import ReportsViewSet

router = DefaultRouter()
router.register('reports', ReportsViewSet, basename='netops-report')

urlpatterns = [*router.urls]