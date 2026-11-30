from django.urls import path

from . import views

urlpatterns = [
    path('status/', views.NetopsStatusView.as_view(), name='netops-status'),
]