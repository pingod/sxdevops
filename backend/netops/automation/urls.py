"""作业中心、巡检、脚本库、Playbook 版本与定时作业路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    InspectionViewSet,
    JobViewSet,
    PlaybookExecutionViewSet,
    PlaybookVersionViewSet,
    PlaybookViewSet,
    ScheduledJobViewSet,
    ScriptViewSet,
)

router = DefaultRouter()
router.register('automation/jobs', JobViewSet, basename='netops-job')
router.register('automation/inspection', InspectionViewSet, basename='netops-inspection')
router.register('automation/scripts', ScriptViewSet, basename='netops-script')
router.register('automation/playbook-executions', PlaybookExecutionViewSet, basename='netops-playbook-execution')
router.register('automation/playbook-versions', PlaybookVersionViewSet, basename='netops-playbook-version')
router.register('automation/playbooks', PlaybookViewSet, basename='netops-playbook')
router.register('automation/schedules', ScheduledJobViewSet, basename='netops-schedule')

urlpatterns = [*router.urls]