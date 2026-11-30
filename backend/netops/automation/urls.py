"""作业中心、巡检、脚本库与 Playbook 版本治理路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    InspectionViewSet,
    JobViewSet,
    PlaybookVersionViewSet,
    PlaybookViewSet,
    ScriptViewSet,
)

router = DefaultRouter()
router.register('automation/jobs', JobViewSet, basename='netops-job')
router.register('automation/inspection', InspectionViewSet, basename='netops-inspection')
router.register('automation/scripts', ScriptViewSet, basename='netops-script')
router.register('automation/playbook-versions', PlaybookVersionViewSet, basename='netops-playbook-version')
router.register('automation/playbooks', PlaybookViewSet, basename='netops-playbook')

urlpatterns = [*router.urls]