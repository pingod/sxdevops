"""知识库路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .ai_analysis_views import (
    AIAuditView,
    AIStatusView,
    AIUsageView,
    AlarmAnalysisView,
    CommandAnalysisView,
    ConfigAnalysisView,
    DiffAnalysisView,
)
from .agent_views import (
    AiAgentCancelView,
    AiAgentListView,
    AiAgentRunView,
    AiAgentToolListView,
    AiAgentTraceView,
)
from .evaluation_views import AiExperimentObservabilityView, KnowledgeEvaluationRunView
from .governance_views import AiConfigDraftView, AiConfigGenerateView
from .metrics_views import AiRuntimeMetricsView
from .model_health_views import (
    AiModelHealthCheckAllView,
    AiModelHealthCheckView,
    AiModelHealthSummaryView,
)
from .model_route_views import (
    AiModelRouteDetailView,
    AiModelRouteListView,
    AiModelRouteOptionsView,
)
from .memory_views import (
    AiMemoryDetailView,
    AiMemoryListView,
    AiMemoryReinforceView,
)
from .model_views import (
    AiModelAccessView,
    AiModelDeletePreviewView,
    AiModelExportView,
    AiModelListView,
    AiModelPreferenceView,
    AiModelUpdateView,
    AiSemanticEmbeddingStatusView,
)
from .provider_views import (
    AiProviderDeletePreviewView,
    AiProviderHealthView,
    AiProviderKeyHistoryView,
    AiProviderListView,
    AiProviderUpdateView,
)
from .prompt_views import PromptViewSet
from .usage_overview_views import AIUsageSummaryView
from .security_views import (
    AiSecurityAdapterAuditView,
    AiSecurityAttachmentCheckView,
    AiSecurityEventExportView,
    AiSecurityEventView,
    AiSecurityIncidentExportView,
    AiSecurityIncidentResolveView,
    AiSecurityIncidentView,
    AiSecurityPolicyView,
    AiSecurityStatusView,
    AiSecurityTestPayloadView,
)
from .views import (
    KnowledgeAssistantViewSet,
    KnowledgeBaseViewSet,
    KnowledgeCatalogViewSet,
    KnowledgeCollectionViewSet,
    KnowledgeConversationViewSet,
    KnowledgeDiagnosticCaseViewSet,
    KnowledgeDirectoryViewSet,
    KnowledgeDocumentViewSet,
    KnowledgeIngestionImportViewSet,
    KnowledgeIngestionJobViewSet,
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
    'knowledge/ingestion/jobs',
    KnowledgeIngestionJobViewSet,
    basename='netops-knowledge-ingestion-job',
)
router.register(
    'knowledge/ingestion',
    KnowledgeIngestionImportViewSet,
    basename='netops-knowledge-ingestion',
)
router.register(
    'knowledge/sources', KnowledgeSourceViewSet, basename='netops-knowledge-source'
)
router.register(
    'knowledge/catalog', KnowledgeCatalogViewSet, basename='netops-knowledge-catalog'
)
router.register(
    'knowledge/collections',
    KnowledgeCollectionViewSet,
    basename='netops-knowledge-collection',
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

urlpatterns = [
    path('ai/analysis/command/', CommandAnalysisView.as_view(), name='netops-ai-analysis-command'),
    path('ai/analysis/config/', ConfigAnalysisView.as_view(), name='netops-ai-analysis-config'),
    path('ai/analysis/diff/', DiffAnalysisView.as_view(), name='netops-ai-analysis-diff'),
    path('ai/analysis/alarm/', AlarmAnalysisView.as_view(), name='netops-ai-analysis-alarm'),
    path('ai/usage/', AIUsageView.as_view(), name='netops-ai-usage'),
    path(
        'ai/usage/summary/',
        AIUsageSummaryView.as_view(),
        name='netops-ai-usage-summary',
    ),
    path('ai/metrics/', AiRuntimeMetricsView.as_view(), name='netops-ai-metrics'),
    path(
        'ai/evaluation/observability/',
        AiExperimentObservabilityView.as_view(),
        name='netops-ai-evaluation-observability',
    ),
    path(
        'knowledge/evaluation/run/',
        KnowledgeEvaluationRunView.as_view(),
        name='netops-knowledge-evaluation-run',
    ),
    path('ai/providers/', AiProviderListView.as_view(), name='netops-ai-providers'),
    path(
        'ai/providers/<str:provider_id>/key-history/',
        AiProviderKeyHistoryView.as_view(),
        name='netops-ai-provider-key-history',
    ),
    path(
        'ai/providers/<str:provider_id>/health/',
        AiProviderHealthView.as_view(),
        name='netops-ai-provider-health',
    ),
    path(
        'ai/providers/<str:provider_id>/delete-preview/',
        AiProviderDeletePreviewView.as_view(),
        name='netops-ai-provider-delete-preview',
    ),
    path(
        'ai/providers/<str:provider_id>/',
        AiProviderUpdateView.as_view(),
        name='netops-ai-provider-detail',
    ),
    path('ai/models/', AiModelListView.as_view(), name='netops-ai-models'),
    path(
        'ai/models/export/',
        AiModelExportView.as_view(),
        name='netops-ai-models-export',
    ),
    path(
        'ai/models/semantic-embedding/status/',
        AiSemanticEmbeddingStatusView.as_view(),
        name='netops-ai-semantic-embedding-status',
    ),
    path(
        'ai/models/preferences/default/',
        AiModelPreferenceView.as_view(),
        name='netops-ai-model-preference',
    ),
    path(
        'ai/models/<str:model_id>/delete-preview/',
        AiModelDeletePreviewView.as_view(),
        name='netops-ai-model-delete-preview',
    ),
    path(
        'ai/models/<str:model_id>/access/',
        AiModelAccessView.as_view(),
        name='netops-ai-model-access',
    ),
    path(
        'ai/models/<str:model_id>/',
        AiModelUpdateView.as_view(),
        name='netops-ai-model-detail',
    ),
    path('ai/audit/', AIAuditView.as_view(), name='netops-ai-audit'),
    path('ai/status/', AIStatusView.as_view(), name='netops-ai-status'),
    path(
        'ai/governance/generate-config/',
        AiConfigGenerateView.as_view(),
        name='netops-ai-governance-generate',
    ),
    path(
        'ai/governance/create-draft/',
        AiConfigDraftView.as_view(),
        name='netops-ai-governance-draft',
    ),
    path(
        'ai/model-routes/',
        AiModelRouteListView.as_view(),
        name='netops-ai-model-route-list',
    ),
    path(
        'ai/model-routes/options/',
        AiModelRouteOptionsView.as_view(),
        name='netops-ai-model-route-options',
    ),
    path(
        'ai/model-routes/<str:scene>/',
        AiModelRouteDetailView.as_view(),
        name='netops-ai-model-route-detail',
    ),
    path(
        'ai/model-health/summary/',
        AiModelHealthSummaryView.as_view(),
        name='netops-ai-model-health-summary',
    ),
    path(
        'ai/model-health/check-all/',
        AiModelHealthCheckAllView.as_view(),
        name='netops-ai-model-health-check-all',
    ),
    path(
        'ai/model-health/<str:model_id>/check/',
        AiModelHealthCheckView.as_view(),
        name='netops-ai-model-health-check',
    ),
    path('ai/memories/', AiMemoryListView.as_view(), name='netops-ai-memory-list'),
    path(
        'ai/memories/<str:memory_id>/reinforce/',
        AiMemoryReinforceView.as_view(),
        name='netops-ai-memory-reinforce',
    ),
    path(
        'ai/memories/<str:memory_id>/',
        AiMemoryDetailView.as_view(),
        name='netops-ai-memory-detail',
    ),
    path('ai/agents/', AiAgentListView.as_view(), name='netops-ai-agent-list'),
    path('ai/agents/tools/', AiAgentToolListView.as_view(), name='netops-ai-agent-tools'),
    path('ai/agents/run/', AiAgentRunView.as_view(), name='netops-ai-agent-run'),
    path(
        'ai/agents/runs/<str:run_id>/trace/',
        AiAgentTraceView.as_view(),
        name='netops-ai-agent-trace',
    ),
    path(
        'ai/agents/runs/<str:run_id>/cancel/',
        AiAgentCancelView.as_view(),
        name='netops-ai-agent-cancel',
    ),
    path('ai/security/status/', AiSecurityStatusView.as_view(), name='netops-ai-security-status'),
    path('ai/security/policy/', AiSecurityPolicyView.as_view(), name='netops-ai-security-policy'),
    path(
        'ai/security/test-payload/',
        AiSecurityTestPayloadView.as_view(),
        name='netops-ai-security-test-payload',
    ),
    path(
        'ai/security/attachment-check/',
        AiSecurityAttachmentCheckView.as_view(),
        name='netops-ai-security-attachment-check',
    ),
    path(
        'ai/security/adapter-audit/',
        AiSecurityAdapterAuditView.as_view(),
        name='netops-ai-security-adapter-audit',
    ),
    path('ai/security/events/', AiSecurityEventView.as_view(), name='netops-ai-security-events'),
    path(
        'ai/security/events/export/',
        AiSecurityEventExportView.as_view(),
        name='netops-ai-security-events-export',
    ),
    path('ai/security/incidents/', AiSecurityIncidentView.as_view(), name='netops-ai-security-incidents'),
    path(
        'ai/security/incidents/export/',
        AiSecurityIncidentExportView.as_view(),
        name='netops-ai-security-incidents-export',
    ),
    path(
        'ai/security/incidents/<str:incident_id>/resolve/',
        AiSecurityIncidentResolveView.as_view(),
        name='netops-ai-security-incident-resolve',
    ),
    *router.urls,
]
