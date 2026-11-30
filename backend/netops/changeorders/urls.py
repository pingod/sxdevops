"""变更工单路由。"""
from rest_framework.routers import DefaultRouter

from .views import ChangeOrderTemplateViewSet, ChangeOrderViewSet

router = DefaultRouter()
router.register('change-orders', ChangeOrderViewSet, basename='netops-change-order')
router.register(
    'change-order-templates',
    ChangeOrderTemplateViewSet,
    basename='netops-change-order-template',
)

urlpatterns = [*router.urls]