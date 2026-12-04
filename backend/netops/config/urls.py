"""配置管理路由：Wave 1 备份与 Wave 2 Diff/漂移/模板/搜索/TextFSM。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .compliance_views import ComplianceViewSet
from .views import (
    ConfigBackupCoverageView,
    ConfigBackupPolicyViewSet,
    ConfigBackupRunViewSet,
    ConfigBackupStatsView,
    ConfigRetentionView,
    ConfigRunNowView,
    ConfigSchedulePreviewView,
    ConfigScheduleView,
    ConfigSnapshotViewSet,
    GlobalVarViewSet,
)
from .wave2_views import (
    ConfigDiffViewSet,
    ConfigDriftViewSet,
    ConfigGoldenBaselineViewSet,
    ConfigSearchViewSet,
    ConfigTemplateViewSet,
    TextfsmTemplateViewSet,
)

router = DefaultRouter()
router.register('snapshots', ConfigSnapshotViewSet, basename='netops-config-snapshot')
router.register('backup-runs', ConfigBackupRunViewSet, basename='netops-config-run')
router.register('backup-policies', ConfigBackupPolicyViewSet, basename='netops-config-policy')
router.register('config-diff', ConfigDiffViewSet, basename='netops-config-diff')
router.register(
    'config-baselines', ConfigGoldenBaselineViewSet,
    basename='netops-config-golden-baseline',
)
router.register('config-drift', ConfigDriftViewSet, basename='netops-config-drift')
router.register('config-templates', ConfigTemplateViewSet, basename='netops-config-template')
router.register('config-search', ConfigSearchViewSet, basename='netops-config-search')
router.register('textfsm-templates', TextfsmTemplateViewSet, basename='netops-textfsm-template')
router.register('compliance', ComplianceViewSet, basename='netops-compliance')
router.register('global-vars', GlobalVarViewSet, basename='netops-global-var')

urlpatterns = [
    path('schedule/', ConfigScheduleView.as_view(), name='netops-config-schedule'),
    path(
        'schedule/preview/', ConfigSchedulePreviewView.as_view(),
        name='netops-config-schedule-preview',
    ),
    path('retention/', ConfigRetentionView.as_view(), name='netops-config-retention'),
    path('run-now/', ConfigRunNowView.as_view(), name='netops-config-run-now'),
    path(
        'backup-stats/', ConfigBackupStatsView.as_view(),
        name='netops-config-backup-stats',
    ),
    path(
        'backup-coverage/', ConfigBackupCoverageView.as_view(),
        name='netops-config-backup-coverage',
    ),
    *router.urls,
]
