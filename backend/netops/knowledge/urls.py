"""知识库路由。"""
from rest_framework.routers import DefaultRouter

from .views import (
    KnowledgeAssistantViewSet,
    KnowledgeBaseViewSet,
    KnowledgeCatalogViewSet,
    KnowledgeConversationViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeOverviewViewSet,
    KnowledgeReindexJobViewSet,
    KnowledgeSourceViewSet,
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
router.register(
    'knowledge/sources', KnowledgeSourceViewSet, basename='netops-knowledge-source'
)
router.register(
    'knowledge/catalog', KnowledgeCatalogViewSet, basename='netops-knowledge-catalog'
)
router.register(
    'knowledge/conversations',
    KnowledgeConversationViewSet,
    basename='netops-knowledge-conversation',
)
router.register(
    'knowledge/assistant', KnowledgeAssistantViewSet, basename='netops-knowledge-assistant'
)

urlpatterns = [*router.urls]