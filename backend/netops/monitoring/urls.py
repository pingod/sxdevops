"""监控、告警、拓扑、WAN 与容量路由。"""
from django.urls import path
from rest_framework.routers import DefaultRouter

from .alert_config_views import AlertConfigViewSet, NotificationChannelViewSet
from .collection_plan_views import CollectionPlanViewSet
from .device_health_views import (
    DeviceHealthDetailView,
    DeviceHealthHistoryView,
    DeviceHealthOverviewView,
    DeviceHealthTrendView,
    DeviceRealtimeView,
    DeviceTrendView,
    HealthDevicesView,
)
from .email_profile_views import AlertEmailProfileViewSet
from .incident_views import IncidentViewSet
from .metric_views import MetricViewSet
from .network_device_views import (
    NetworkDevicesView,
    NetworkDeviceSearchView,
    SearchDevicesView,
)
from .outbound_views import OutboundEgressEventsView, OutboundProbeViewSet
from .telemetry_views import TelemetryViewSet
from .webhook_views import GrafanaAlertWebhookView
from .views import (
    AlertViewSet,
    CapacityViewSet,
    CollectionDiagnosticsView,
    CollectionHealthView,
    CollectionStatusSummaryView,
    CollectionStatusView,
    DeviceMonitoringExportView,
    HealthSampleView,
    HostResourceRecordView,
    HostResourceView,
    InterfaceMonitoringExportView,
    KnowledgeGraphPathView,
    MibBuiltinResetView,
    MibDetailView,
    MibNodeCatalogView,
    MibNodeSearchView,
    MibRepositoryView,
    MonitoringReportDataView,
    OutboundMonitoringExportView,
    KnowledgeGraphSearchView,
    KnowledgeGraphView,
    MonitoringViewSet,
    TopologyViewSet,
    WanCorrelationViewSet,
    WanLinkGroupViewSet,
    WanLinkViewSet,
    WanReportViewSet,
)

router = DefaultRouter()
router.register('monitoring', MonitoringViewSet, basename='netops-monitoring')
router.register('alerts', AlertViewSet, basename='netops-alert')
router.register('incidents', IncidentViewSet, basename='netops-incident')
router.register('topology', TopologyViewSet, basename='netops-topology')
router.register('wan-links', WanLinkViewSet, basename='netops-wan-link')
router.register(
    'wan-correlations', WanCorrelationViewSet,
    basename='netops-wan-correlation',
)
router.register(
    'wan-link-groups', WanLinkGroupViewSet,
    basename='netops-wan-link-group',
)
router.register('wan-reports', WanReportViewSet, basename='netops-wan-report')
router.register(
    'outbound-probes', OutboundProbeViewSet, basename='netops-outbound-probe',
)
router.register('metrics', MetricViewSet, basename='netops-metric')
router.register(
    'collection-plans', CollectionPlanViewSet, basename='netops-collection-plan',
)
router.register('capacity', CapacityViewSet, basename='netops-capacity')
router.register('telemetry', TelemetryViewSet, basename='netops-telemetry')
router.register('alert-config', AlertConfigViewSet, basename='netops-alert-config')
router.register(
    'notification-channels', NotificationChannelViewSet,
    basename='netops-notification-channel',
)
router.register(
    'alert-email-profiles', AlertEmailProfileViewSet,
    basename='netops-alert-email-profile',
)

urlpatterns = [
    path(
        'monitoring/collection-health/',
        CollectionHealthView.as_view(),
        name='netops-monitoring-collection-health',
    ),
    path(
        'monitoring/collection-status/',
        CollectionStatusView.as_view(),
        name='netops-monitoring-collection-status',
    ),
    path(
        'monitoring/collection-status/summary/',
        CollectionStatusSummaryView.as_view(),
        name='netops-monitoring-collection-status-summary',
    ),
    path(
        'monitoring/host-resources/',
        HostResourceView.as_view(),
        name='netops-monitoring-host-resource',
    ),
    path(
        'monitoring/host-resources/record/',
        HostResourceRecordView.as_view(),
        name='netops-monitoring-host-resource-record',
    ),
    path(
        'monitoring/health-samples/',
        HealthSampleView.as_view(),
        name='netops-monitoring-health-samples',
    ),
    path(
        'device-health/overview/',
        DeviceHealthOverviewView.as_view(),
        name='netops-device-health-overview',
    ),
    path(
        'device-health/history/',
        DeviceHealthHistoryView.as_view(),
        name='netops-device-health-history',
    ),
    path(
        'device-health/devices/<str:device_id>/',
        DeviceHealthDetailView.as_view(),
        name='netops-device-health-detail',
    ),
    path(
        'device-health/devices/<str:device_id>/trend/',
        DeviceHealthTrendView.as_view(),
        name='netops-device-health-trend',
    ),
    path(
        'monitoring/health-devices/',
        HealthDevicesView.as_view(),
        name='netops-monitoring-health-devices',
    ),
    path(
        'monitoring/network-devices/',
        NetworkDevicesView.as_view(),
        name='netops-monitoring-network-devices',
    ),
    path(
        'monitoring/network-device-search/',
        NetworkDeviceSearchView.as_view(),
        name='netops-monitoring-network-device-search',
    ),
    path(
        'monitoring/search-devices/',
        SearchDevicesView.as_view(),
        name='netops-monitoring-search-devices',
    ),
    path(
        'monitoring/outbound-egress-events/',
        OutboundEgressEventsView.as_view(),
        name='netops-monitoring-outbound-egress-events',
    ),
    path(
        'monitoring/device/<str:device_id>/realtime/',
        DeviceRealtimeView.as_view(),
        name='netops-monitoring-device-realtime',
    ),
    path(
        'monitoring/device/<str:device_id>/trend/',
        DeviceTrendView.as_view(),
        name='netops-monitoring-device-trend',
    ),
    path(
        'monitoring/collection-diagnostics/',
        CollectionDiagnosticsView.as_view(),
        name='netops-monitoring-collection-diagnostics',
    ),
    path(
        'monitoring/mibs/',
        MibRepositoryView.as_view(),
        name='netops-monitoring-mibs',
    ),
    path(
        'monitoring/mibs/nodes/',
        MibNodeCatalogView.as_view(),
        name='netops-monitoring-mib-nodes',
    ),
    path(
        'monitoring/mibs/nodes/search/',
        MibNodeSearchView.as_view(),
        name='netops-monitoring-mib-node-search',
    ),
    path(
        'monitoring/mibs/reset-builtin/',
        MibBuiltinResetView.as_view(),
        name='netops-monitoring-mib-reset-builtin',
    ),
    path(
        'monitoring/mibs/<str:mib_id>/',
        MibDetailView.as_view(),
        name='netops-monitoring-mib-detail',
    ),
    path(
        'monitoring/report-data/',
        MonitoringReportDataView.as_view(),
        name='netops-monitoring-report-data',
    ),
    path(
        'monitoring/export/devices/',
        DeviceMonitoringExportView.as_view(),
        name='netops-monitoring-export-devices',
    ),
    path(
        'monitoring/export/interfaces/',
        InterfaceMonitoringExportView.as_view(),
        name='netops-monitoring-export-interfaces',
    ),
    path(
        'monitoring/export/outbound/',
        OutboundMonitoringExportView.as_view(),
        name='netops-monitoring-export-outbound',
    ),
    path(
        'knowledge-graph/',
        KnowledgeGraphView.as_view(),
        name='netops-knowledge-graph',
    ),
    path(
        'knowledge-graph/search/',
        KnowledgeGraphSearchView.as_view(),
        name='netops-knowledge-graph-search',
    ),
    path(
        'knowledge-graph/path/',
        KnowledgeGraphPathView.as_view(),
        name='netops-knowledge-graph-path',
    ),
    path(
        'alerts/webhook/grafana/',
        GrafanaAlertWebhookView.as_view(),
        name='netops-alert-grafana-webhook',
    ),
    *router.urls,
]