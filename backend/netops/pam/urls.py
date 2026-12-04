"""PAM 会话审计、访问申请与 JIT 授权路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .approval_views import PamApprovalViewSet
from .behavior_risk_views import (
    PamBehaviorFlagListView,
    PamBehaviorFlagReviewView,
    PamBehaviorRiskView,
)
from .deferred_action_views import PamDeferredActionViewSet
from .external_event_views import PamExternalEventView
from .views import (
    PamAccessRequestViewSet,
    PamAssetViewSet,
    PamBatchOperationViewSet,
    PamChangeTransactionViewSet,
    PamCommandEventRiskExplanationView,
    PamJitGrantViewSet,
    PamRemoteDesktopProfileBatchView,
    PamRemoteDesktopViewSet,
    PamSessionViewSet,
    PamTacacsViewSet,
)
from .windows_views import PamWindowsViewSet

router = DefaultRouter()
router.register('pam/sessions', PamSessionViewSet, basename='netops-pam-session')
router.register('pam/approvals', PamApprovalViewSet, basename='netops-pam-approval')
router.register(
    'pam/deferred-actions',
    PamDeferredActionViewSet,
    basename='netops-pam-deferred-action',
)
router.register(
    'pam/remote-desktop',
    PamRemoteDesktopViewSet,
    basename='netops-pam-remote-desktop',
)
router.register(
    'pam/access-requests', PamAccessRequestViewSet, basename='netops-pam-access-request'
)
router.register('pam/assets', PamAssetViewSet, basename='netops-pam-asset')
router.register('pam/jit-grants', PamJitGrantViewSet, basename='netops-pam-jit-grant')
router.register(
    'pam/batch-operations',
    PamBatchOperationViewSet,
    basename='netops-pam-batch-operation',
)
router.register('pam/tacacs', PamTacacsViewSet, basename='netops-pam-tacacs')
router.register(
    'pam/change-transactions',
    PamChangeTransactionViewSet,
    basename='netops-pam-change-transaction',
)
router.register('pam/windows', PamWindowsViewSet, basename='netops-pam-windows')

urlpatterns = [
    path(
        'pam/command-events/<str:command_event_id>/risk-explanation/',
        PamCommandEventRiskExplanationView.as_view(),
        name='netops-pam-command-risk-explanation',
    ),
    path(
        'pam/remote-desktop-profiles/', PamRemoteDesktopProfileBatchView.as_view(),
        name='netops-pam-remote-desktop-profiles-batch',
    ),
    path(
        'pam/external-events/', PamExternalEventView.as_view(),
        name='netops-pam-external-event',
    ),
    path(
        'pam/behavior-risk/', PamBehaviorRiskView.as_view(),
        name='netops-pam-behavior-risk',
    ),
    path(
        'pam/behavior-flags/', PamBehaviorFlagListView.as_view(),
        name='netops-pam-behavior-flag-list',
    ),
    path(
        'pam/behavior-flags/<str:flag_id>/review/',
        PamBehaviorFlagReviewView.as_view(),
        name='netops-pam-behavior-flag-review',
    ),
    *router.urls,
]
