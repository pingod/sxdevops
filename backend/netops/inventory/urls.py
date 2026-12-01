"""Wave 1：凭据、设备、接口与标签路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    CredentialViewSet,
    DeviceViewSet,
    StackMemberViewSet,
    TagViewSet,
)

router = DefaultRouter()
router.register('credentials', CredentialViewSet, basename='netops-credential')
router.register('devices', DeviceViewSet, basename='netops-device')
router.register('stack-members', StackMemberViewSet, basename='netops-stack-member')
router.register('tags', TagViewSet, basename='netops-tag')

urlpatterns = router.urls