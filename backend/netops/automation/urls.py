"""作业中心与巡检路由。"""
from rest_framework.routers import DefaultRouter

from .views import InspectionViewSet, JobViewSet

router = DefaultRouter()
router.register('automation/jobs', JobViewSet, basename='netops-job')
router.register('automation/inspection', InspectionViewSet, basename='netops-inspection')

urlpatterns = [*router.urls]