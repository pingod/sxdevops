"""作业中心、巡检与脚本库路由。"""
from rest_framework.routers import DefaultRouter

from .views import InspectionViewSet, JobViewSet, ScriptViewSet

router = DefaultRouter()
router.register('automation/jobs', JobViewSet, basename='netops-job')
router.register('automation/inspection', InspectionViewSet, basename='netops-inspection')
router.register('automation/scripts', ScriptViewSet, basename='netops-script')

urlpatterns = [*router.urls]