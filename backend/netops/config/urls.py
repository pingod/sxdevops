"""Wave 1：配置快照、备份运行与备份策略路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ConfigBackupPolicyViewSet,
    ConfigBackupRunViewSet,
    ConfigRunNowView,
    ConfigSnapshotViewSet,
)

router = DefaultRouter()
router.register('snapshots', ConfigSnapshotViewSet, basename='netops-config-snapshot')
router.register('backup-runs', ConfigBackupRunViewSet, basename='netops-config-run')
router.register('backup-policies', ConfigBackupPolicyViewSet, basename='netops-config-policy')

urlpatterns = [
    path('run-now/', ConfigRunNowView.as_view(), name='netops-config-run-now'),
    *router.urls,
]