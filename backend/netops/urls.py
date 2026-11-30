"""``/api/netops/`` 路由入口。"""
from django.urls import include, path

urlpatterns = [
    path('', include('netops.core.urls')),
    path('', include('netops.inventory.urls')),
    path('', include('netops.config.urls')),
    path('', include('netops.monitoring.urls')),
    path('', include('netops.network.urls')),
    path('', include('netops.automation.urls')),
    path('', include('netops.tickets.urls')),
    path('', include('netops.pam.urls')),
    path('', include('netops.reporting.urls')),
    path('', include('netops.platforms.urls')),
    path('', include('netops.storage.urls')),
    path('', include('netops.knowledge.urls')),
    path('', include('netops.changeorders.urls')),
]