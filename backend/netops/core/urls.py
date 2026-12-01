from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views
from .access_scope_views import AccessScopeViewSet
from .audit_views import NetopsAuditEventViewSet
from .notification_views import NetopsNotificationViewSet

router = DefaultRouter()
router.register('notifications', NetopsNotificationViewSet, basename='netops-notification')
router.register('access-scopes', AccessScopeViewSet, basename='netops-access-scope')
router.register('audit/events', NetopsAuditEventViewSet, basename='netops-audit-event')

urlpatterns = [
    path('status/', views.NetopsStatusView.as_view(), name='netops-status'),
    path('security/mfa/', views.NetopsMfaStatusView.as_view(), name='netops-mfa-status'),
    path('security/mfa/enroll/', views.NetopsMfaEnrollView.as_view(), name='netops-mfa-enroll'),
    path('security/mfa/enable/', views.NetopsMfaEnableView.as_view(), name='netops-mfa-enable'),
    path('security/mfa/verify/', views.NetopsMfaVerifyView.as_view(), name='netops-mfa-verify'),
    path('security/mfa/disable/', views.NetopsMfaDisableView.as_view(), name='netops-mfa-disable'),
    *router.urls,
]
