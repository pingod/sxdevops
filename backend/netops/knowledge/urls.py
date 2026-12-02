"""知识库路由。"""
from rest_framework.routers import DefaultRouter

from .prompt_views import PromptViewSet
from .views import (
    KnowledgeAssistantViewSet,
    KnowledgeBaseViewSet,
    KnowledgeCatalogViewSet,
    KnowledgeConversationViewSet,
    KnowledgeDiagnosticCaseViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeModelViewSet,
    KnowledgeOverviewViewSet,
    KnowledgeProviderViewSet,
    KnowledgeReindexJobViewSet,
    KnowledgeRetrievalTraceViewSet,
    KnowledgeSourceViewSet,
    KnowledgeUatViewSet,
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
    'knowledge/retrieval-traces',
    KnowledgeRetrievalTraceViewSet,
    basename='netops-knowledge-retrieval-trace',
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
router.register(
    'knowledge/diagnostic-cases',
    KnowledgeDiagnosticCaseViewSet,
    basename='netops-knowledge-diagnostic-case',
)
router.register(
    'knowledge/providers',
    KnowledgeProviderViewSet,
    basename='netops-knowledge-provider',
)
router.register(
    'knowledge/models',
    KnowledgeModelViewSet,
    basename='netops-knowledge-model',
)
router.register(
    'knowledge/uat', KnowledgeUatViewSet, basename='netops-knowledge-uat'
)
router.register('ai/prompts', PromptViewSet, basename='netops-ai-prompt')

urlpatterns = [*router.urls]