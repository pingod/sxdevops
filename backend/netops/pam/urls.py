"""PAM 会话审计与访问申请路由。"""
from rest_framework.routers import DefaultRouter

from .views import PamAccessRequestViewSet, PamAssetViewSet, PamSessionViewSet

router = DefaultRouter()
router.register('pam/sessions', PamSessionViewSet, basename='netops-pam-session')
router.register(
    'pam/access-requests', PamAccessRequestViewSet, basename='netops-pam-access-request'
)
router.register('pam/assets', PamAssetViewSet, basename='netops-pam-asset')

urlpatterns = [*router.urls]