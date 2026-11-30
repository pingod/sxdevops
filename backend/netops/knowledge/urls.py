"""知识库路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    KnowledgeBaseViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeOverviewViewSet,
    KnowledgeReindexJobViewSet,
)

router = DefaultRouter()
router.register('knowledge', KnowledgeOverviewViewSet, basename='netops-knowledge')
router.register(
    'knowledge/bases', KnowledgeBaseViewSet, basename='netops-knowledge-base'
)
router.register(
    'knowledge/directories',
    KnowledgeDirectoryViewSet,
    basename='netops-knowledge-directory',
)
router.register(
    'knowledge/documents',
    KnowledgeDocumentViewSet,
    basename='netops-knowledge-document',
)
router.register(
    'knowledge/reindex-jobs',
    KnowledgeReindexJobViewSet,
    basename='netops-knowledge-reindex-job',
)

urlpatterns = [*router.urls]