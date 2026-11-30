"""``/api/netops/`` 路由入口。"""
from django.urls import include, path

urlpatterns = [
    path('', include('netops.core.urls')),
    path('inventory/', include('netops.inventory.urls')),
    path('config/', include('netops.config.urls')),
]