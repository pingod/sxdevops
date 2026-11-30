from django.urls import path

from . import views

urlpatterns = [
    path('status/', views.NetopsStatusView.as_view(), name='netops-status'),
    path('security/mfa/', views.NetopsMfaStatusView.as_view(), name='netops-mfa-status'),
    path('security/mfa/enroll/', views.NetopsMfaEnrollView.as_view(), name='netops-mfa-enroll'),
    path('security/mfa/enable/', views.NetopsMfaEnableView.as_view(), name='netops-mfa-enable'),
    path('security/mfa/verify/', views.NetopsMfaVerifyView.as_view(), name='netops-mfa-verify'),
    path('security/mfa/disable/', views.NetopsMfaDisableView.as_view(), name='netops-mfa-disable'),
]