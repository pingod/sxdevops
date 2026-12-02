import request from '../request'
import { TOKEN_KEY, USER_KEY } from '@/utils/session'

export const getNetopsStatus = () => request.get('/netops/status/')

export const getMfaStatus = () => request.get('/netops/security/mfa/')
export const enrollMfa = () => request.post('/netops/security/mfa/enroll/')
export const enableMfa = (data) => request.post('/netops/security/mfa/enable/', data)
export const verifyMfa = (data) => request.post('/netops/security/mfa/verify/', data)
export const disableMfa = (data) => request.post('/netops/security/mfa/disable/', data)

export const listNetopsAccessScopes = (params = {}) => request.get('/netops/access-scopes/', { params })
export const getNetopsAccessScope = (username) => request.get(`/netops/access-scopes/${encodeURIComponent(username)}/`)
export const updateNetopsAccessScope = (username, data) => request.put(`/netops/access-scopes/${encodeURIComponent(username)}/`, data)

export const listNetopsAuditEvents = (params = {}) => request.get('/netops/audit/events/', { params })
export const getNetopsAuditEvent = (id) => request.get(`/netops/audit/events/${encodeURIComponent(id)}/`)
export const getNetopsAuditSummary = () => request.get('/netops/audit/events/summary/')
export const getNetopsAuditOptions = () => request.get('/netops/audit/events/options/')
export const exportNetopsAuditEvents = (params = {}) => request.get('/netops/audit/events/export/', { params, responseType: 'blob' })

export const listCredentials = (params = {}) => request.get('/netops/credentials/', { params })
export const getCredential = (id) => request.get(`/netops/credentials/${id}/`)
export const createCredential = (data) => request.post('/netops/credentials/', data)
export const updateCredential = (id, data) => request.put(`/netops/credentials/${id}/`, data)
export const deleteCredential = (id) => request.delete(`/netops/credentials/${id}/`)
export const listCredentialDevices = (id) => request.get(`/netops/credentials/${id}/devices/`)
export const rotateCredential = (id, data) => request.post(`/netops/credentials/${id}/rotate/`, data)
export const listCredentialRotations = (id, params = {}) => request.get(`/netops/credentials/${id}/rotations/`, { params })
export const getCredentialRotation = (id, jobId) => request.get(`/netops/credentials/${id}/rotations/${jobId}/`)
export const retryCredentialRotation = (id, jobId, data) => request.post(`/netops/credentials/${id}/rotations/${jobId}/retry/`, data)
export const getCredentialRotationPolicy = () => request.get('/netops/credentials/rotation-policy/')
export const updateCredentialRotationPolicy = (data) => request.put('/netops/credentials/rotation-policy/', data)
export const getCredentialRotationPolicyImpact = (params = {}) => request.get('/netops/credentials/rotation-policy/impact/', { params })
export const getCredentialRotationStatus = () => request.get('/netops/credentials/rotation-status/')
export const getCredentialRotationExpiring = (params = {}) => request.get('/netops/credentials/rotation-expiring/', { params })

export const listDevices = (params = {}, config = {}) => request.get('/netops/devices/', { params, ...config })
export const getDevice = (id) => request.get(`/netops/devices/${id}/`)
export const createDevice = (data) => request.post('/netops/devices/', data)
export const updateDevice = (id, data) => request.put(`/netops/devices/${id}/`, data)
export const deleteDevice = (id) => request.delete(`/netops/devices/${id}/`)
export const getDeviceSummary = (params = {}) => request.get('/netops/devices/summary/', { params })
export const downloadDeviceImportTemplate = (format = 'csv') => request.get('/netops/devices/import/template/', { params: { format }, responseType: 'blob' })
export const importDevices = (file, options = {}) => {
  const data = new FormData()
  data.append('file', file)
  Object.entries(options).forEach(([key, value]) => data.append(key, String(value)))
  return request.post('/netops/devices/import/', data, { timeout: 120000 })
}
export const listDeviceImportJobs = (params = {}) => request.get('/netops/devices/import-jobs/', { params })
export const getDeviceImportJob = (id) => request.get(`/netops/devices/import-jobs/${id}/`)
export const testDeviceConnectivity = (id, mode = 'quick') => request.post(
  `/netops/devices/${id}/connectivity/`,
  { mode },
  { timeout: 60000 },
)
export const runDeviceSnmpDiagnostics = (id) => request.post(
  `/netops/devices/${id}/snmp-diagnostics/`,
  {},
  { timeout: 60000 },
)
export const collectDeviceOperationalData = (id, data = {}) => request.post(
  `/netops/devices/${id}/operational-data/`,
  data,
  { timeout: 300000 },
)
export const discoverDevice = (id) => request.post(
  `/netops/devices/${id}/discover/`,
  {},
  { timeout: 180000 },
)
export const discoverDevices = (data) => request.post('/netops/devices/discover-batch/', data)
export const listDeviceInterfaces = (id, params = {}) => request.get(`/netops/devices/${id}/interfaces/`, { params })
export const listDeviceStackMembers = (id, params = {}) => request.get(`/netops/devices/${id}/stack-members/`, { params })
export const reconcileDeviceStackMembers = (id) => request.post(`/netops/devices/${id}/stack-members/reconcile/`, {})
export const previewStackMemberImport = (rows) => request.post('/netops/stack-members/import/preview/', { rows })
export const commitStackMemberImport = (rows) => request.post('/netops/stack-members/import/', { rows })
export const replaceStackMember = (id, data) => request.post(`/netops/stack-members/${id}/replace/`, data)
export const getDeviceTags = (id) => request.get(`/netops/devices/${id}/tags/`)
export const setDeviceTags = (id, tagIds) => request.put(`/netops/devices/${id}/tags/`, { tag_ids: tagIds })

export const listTagDefinitions = (params = {}) => request.get('/netops/tags/', { params })
export const listTagCategories = () => request.get('/netops/tags/categories/')
export const getTagDefinition = (id) => request.get(`/netops/tags/${id}/`)
export const createTagDefinition = (data) => request.post('/netops/tags/', data)
export const updateTagDefinition = (id, data) => request.put(`/netops/tags/${id}/`, data)
export const deleteTagDefinition = (id) => request.delete(`/netops/tags/${id}/`)
export const getTagStatistics = () => request.get('/netops/tags/statistics/')
export const seedBuiltinTags = () => request.post('/netops/tags/seed/')

export const listSnapshots = (params = {}) => request.get('/netops/snapshots/', { params })
export const getSnapshot = (id) => request.get(`/netops/snapshots/${id}/`)
export const getSnapshotContent = (id) => request.get(`/netops/snapshots/${id}/content/`)
export const deleteSnapshot = (id) => request.delete(`/netops/snapshots/${id}/`)
export const downloadSnapshot = (id) => request.get(`/netops/snapshots/${id}/download/`, { responseType: 'blob' })

export const listBackupRuns = (params = {}) => request.get('/netops/backup-runs/', { params })
export const getBackupRun = (id) => request.get(`/netops/backup-runs/${id}/`)
export const cancelBackupRun = (id) => request.post(`/netops/backup-runs/${id}/cancel/`)
export const runBackupNow = (policyId = '') => request.post('/netops/run-now/', policyId ? { policy_id: policyId } : {})

export const listBackupPolicies = (params = {}) => request.get('/netops/backup-policies/', { params })
export const getBackupPolicy = (id) => request.get(`/netops/backup-policies/${id}/`)
export const createBackupPolicy = (data) => request.post('/netops/backup-policies/', data)
export const updateBackupPolicy = (id, data) => request.put(`/netops/backup-policies/${id}/`, data)
export const deleteBackupPolicy = (id) => request.delete(`/netops/backup-policies/${id}/`)
export const previewBackupPolicy = (id, params = {}) => request.get(`/netops/backup-policies/${id}/preview/`, { params })
export const previewBackupDraft = (data, params = {}) => request.post('/netops/backup-policies/preview-draft/', data, { params })
export const runBackupPolicy = (id) => request.post(`/netops/backup-policies/${id}/run/`)

export const analyzeConfigDiff = (data) => request.post('/netops/config-diff/analysis/', data)
export const analyzeInlineConfigDiff = (data) => request.post('/netops/config-diff/inline-analysis/', data)
export const exportConfigDiff = (params = {}) => request.get('/netops/config-diff/export/', { params, responseType: 'blob' })
export const listConfigDiffReports = (params = {}) => request.get('/netops/config-diff/reports/', { params })
export const generateConfigDiffReport = (data) => request.post('/netops/config-diff/reports/', data)
export const getConfigDiffReport = (id) => request.get(`/netops/config-diff/reports/${id}/`)
export const approveConfigDiffReport = (id, data = {}) => request.post(`/netops/config-diff/reports/${id}/approve/`, data)
export const rejectConfigDiffReport = (id, data = {}) => request.post(`/netops/config-diff/reports/${id}/reject/`, data)
export const exportConfigDiffReport = (id, params = {}) => request.get(`/netops/config-diff/reports/${id}/export/`, { params, responseType: 'blob' })
export const listGoldenBaselines = () => request.get('/netops/config-baselines/')
export const createGoldenBaseline = (data) => request.post('/netops/config-baselines/', data)
export const deleteGoldenBaseline = (id) => request.delete(`/netops/config-baselines/${id}/`)

export const getConfigDrift = () => request.get('/netops/config-drift/')
export const scanConfigDrift = (data = {}) => request.post('/netops/config-drift/scan/', data)
export const getConfigDriftHistory = (params = {}) => request.get('/netops/config-drift/history/', { params })
export const getConfigDriftNotificationPolicy = () => request.get('/netops/config-drift/notification-policy/')
export const updateConfigDriftNotificationPolicy = (data) => request.put('/netops/config-drift/notification-policy/', data)
export const listConfigDriftNotifications = (params = {}) => request.get('/netops/config-drift/notification-log/', { params })
export const listDriftDeviceSnapshots = (deviceId) => request.get(`/netops/config-drift/devices/${deviceId}/snapshots/`)
export const getDriftDeviceDiff = (deviceId, params = {}) => request.get(`/netops/config-drift/devices/${deviceId}/diff/`, { params })
export const setDriftDeviceBaseline = (deviceId, data) => request.put(`/netops/config-drift/devices/${deviceId}/baseline/`, data)
export const clearDriftDeviceBaseline = (deviceId) => request.delete(`/netops/config-drift/devices/${deviceId}/baseline/`)

export const getComplianceOverview = () => request.get('/netops/compliance/overview/')
export const listComplianceRules = () => request.get('/netops/compliance/rules/')
export const listComplianceFindings = (params = {}) => request.get('/netops/compliance/findings/', { params })
export const getComplianceFinding = (id) => request.get(`/netops/compliance/findings/${id}/`)
export const updateComplianceFinding = (id, data) => request.put(`/netops/compliance/findings/${id}/`, data)
export const runComplianceAudit = (data = {}) => request.post('/netops/compliance/run/', data)

export const listConfigTemplates = (params = {}) => request.get('/netops/config-templates/', { params })
export const getConfigTemplate = (id) => request.get(`/netops/config-templates/${id}/`)
export const createConfigTemplate = (data) => request.post('/netops/config-templates/', data)
export const updateConfigTemplate = (id, data) => request.put(`/netops/config-templates/${id}/`, data)
export const deleteConfigTemplate = (id) => request.delete(`/netops/config-templates/${id}/`)
export const validateConfigTemplate = (data) => request.post('/netops/config-templates/validate/', data)
export const validateConfigTemplateParameters = (id, data) => request.post(`/netops/config-templates/${id}/validate-parameters/`, data)
export const renderConfigTemplate = (id, data) => request.post(`/netops/config-templates/${id}/render/`, data)
export const pushConfigTemplate = (id, data) => request.post(`/netops/config-templates/${id}/push/`, data)
export const listConfigTemplatePushRuns = (id, params = {}) => request.get(`/netops/config-templates/${id}/push-runs/`, { params })
export const listConfigTemplateVersions = (id) => request.get(`/netops/config-templates/${id}/versions/`)
export const createConfigTemplateVersion = (id, data = {}) => request.post(`/netops/config-templates/${id}/versions/`, data)
export const getConfigTemplateVersion = (id, version) => request.get(`/netops/config-templates/${id}/versions/${encodeURIComponent(version)}/`)
export const submitConfigTemplate = (id) => request.post(`/netops/config-templates/${id}/submit/`)
export const reviewConfigTemplate = (id, data) => request.post(`/netops/config-templates/${id}/review/`, data)
export const publishConfigTemplate = (id) => request.post(`/netops/config-templates/${id}/publish/`)

export const queryConfigSearch = (data) => request.post('/netops/config-search/query/', data)
export const getConfigSearchSuggestions = (params = {}) => request.get('/netops/config-search/suggestions/', { params })
export const getConfigSearchIndexStatus = () => request.get('/netops/config-search/index/status/')
export const rebuildConfigSearchIndex = (data = {}) => request.post('/netops/config-search/index/rebuild/', data)
export const getRecentConfigSearches = (params = {}) => request.get('/netops/config-search/recent/', { params })
export const clearRecentConfigSearches = () => request.delete('/netops/config-search/recent/')
export const listSavedConfigSearches = () => request.get('/netops/config-search/saved/')
export const createSavedConfigSearch = (data) => request.post('/netops/config-search/saved/', data)
export const updateSavedConfigSearch = (id, data) => request.put(`/netops/config-search/saved/${id}/`, data)
export const deleteSavedConfigSearch = (id) => request.delete(`/netops/config-search/saved/${id}/`)

export const listTextfsmTemplates = (params = {}) => request.get('/netops/textfsm-templates/', { params })
export const getTextfsmTemplate = (filename) => request.get(`/netops/textfsm-templates/${encodeURIComponent(filename)}/`)
export const createTextfsmTemplate = (data) => request.post('/netops/textfsm-templates/', data)
export const updateTextfsmTemplate = (filename, data) => request.put(`/netops/textfsm-templates/${encodeURIComponent(filename)}/`, data)
export const deleteTextfsmTemplate = (filename, data = {}) => request.delete(`/netops/textfsm-templates/${encodeURIComponent(filename)}/`, { data })
export const testTextfsmTemplate = (data) => request.post('/netops/textfsm-templates/test/', data)
export const listTextfsmPlatforms = () => request.get('/netops/textfsm-templates/platforms/')
export const getTextfsmCommandSuggestions = (params = {}) => request.get('/netops/textfsm-templates/command-suggestions/', { params })
export const autoGenerateTextfsmTemplate = (data) => request.post('/netops/textfsm-templates/auto-generate/', data)
export const getMonitoringOverview = () => request.get('/netops/monitoring/')
export const getMonitoringDevice = (id, params = {}) => request.get(`/netops/monitoring/${id}/`, { params })
export const getMonitoringHistory = (params = {}) => request.get('/netops/monitoring/history/', { params })
export const getMonitoringCollectionHealth = (params = {}) => request.get('/netops/monitoring/collection-health/', { params })
export const getHostResources = (params = {}) => request.get('/netops/monitoring/host-resources/', { params })
export const recordHostResource = () => request.post('/netops/monitoring/host-resources/record/')
export const getHealthSampleCoverage = () => request.get('/netops/monitoring/health-samples/')
export const recordHealthSample = () => request.post('/netops/monitoring/health-samples/')
export const runCollectionDiagnostics = (data) => request.post(
  '/netops/monitoring/collection-diagnostics/',
  data,
  { timeout: 30000 },
)
export const exportMonitoringReport = (reportType, params = {}) => request.get(
  `/netops/monitoring/export/${reportType}/`,
  { params, responseType: 'blob', timeout: 120000 },
)
export const getMonitoringReportData = (params = {}) => request.get(
  '/netops/monitoring/report-data/',
  { params, timeout: 120000 },
)
export const listNetopsMibs = (params = {}) => request.get('/netops/monitoring/mibs/', { params })
export const getNetopsMib = (id) => request.get(`/netops/monitoring/mibs/${id}/`)
export const searchNetopsMibNodes = (params = {}) => request.get(
  '/netops/monitoring/mibs/nodes/search/',
  { params },
)
export const resetNetopsBuiltinMibs = () => request.post(
  '/netops/monitoring/mibs/reset-builtin/',
  {},
  { timeout: 120000 },
)

export const listAlerts = (params = {}) => request.get('/netops/alerts/', { params })
export const getAlertSummary = () => request.get('/netops/alerts/summary/')
export const getAlert = (id) => request.get(`/netops/alerts/${id}/`)
export const getAlertActivity = (id, params = {}) => request.get(`/netops/alerts/${id}/activity/`, { params })
export const acknowledgeAlert = (id, data = {}) => request.post(`/netops/alerts/${id}/acknowledge/`, data)
export const assignAlert = (id, data = {}) => request.post(`/netops/alerts/${id}/assign/`, data)
export const resolveAlert = (id, data = {}) => request.post(`/netops/alerts/${id}/resolve/`, data)
export const batchAcknowledgeAlerts = (data = {}) => request.post('/netops/alerts/batch-acknowledge/', data)
export const batchAssignAlerts = (data = {}) => request.post('/netops/alerts/batch-assign/', data)

export const listIncidents = (params = {}) => request.get('/netops/incidents/', { params })
export const getIncident = (id) => request.get(`/netops/incidents/${id}/`)
export const getIncidentSummary = () => request.get('/netops/incidents/summary/')
export const syncIncidents = () => request.post('/netops/incidents/sync/')
export const getIncidentAggregationRules = () => request.get('/netops/incidents/aggregation-rules/')
export const saveIncidentAggregationRules = (data) => request.put('/netops/incidents/aggregation-rules/', data)
export const acknowledgeIncident = (id) => request.post(`/netops/incidents/${id}/acknowledge/`)
export const investigateIncident = (id) => request.post(`/netops/incidents/${id}/investigate/`)
export const resolveIncident = (id) => request.post(`/netops/incidents/${id}/resolve/`)
export const assignIncident = (id, data = {}) => request.post(`/netops/incidents/${id}/assign/`, data)
export const createIncidentTicket = (id) => request.post(`/netops/incidents/${id}/ticket/`)

// Wave 3：告警规则、静默与维护窗口
export const listAlertRules = (params = {}) => request.get('/netops/alert-config/rules/', { params })
export const getAlertRule = (id) => request.get(`/netops/alert-config/rules/${id}/`)
export const createAlertRule = (data) => request.post('/netops/alert-config/rules/', data)
export const updateAlertRule = (id, data) => request.put(`/netops/alert-config/rules/${id}/`, data)
export const deleteAlertRule = (id) => request.delete(`/netops/alert-config/rules/${id}/`)
export const listAlertRuleCatalog = () => request.get('/netops/alert-config/rule-catalog/')
export const listAlertSilences = (params = {}) => request.get('/netops/alert-config/silences/', { params })
export const createAlertSilence = (data) => request.post('/netops/alert-config/silences/', data)
export const expireAlertSilence = (id) => request.post(`/netops/alert-config/silences/${id}/expire/`)
export const evaluateAlertSilence = (alert) => request.post('/netops/alert-config/silences/evaluate/', { alert })
export const listAlertMaintenanceWindows = (params = {}) => request.get('/netops/alert-config/maintenance-windows/', { params })
export const createAlertMaintenanceWindow = (data) => request.post('/netops/alert-config/maintenance-windows/', data)
export const cancelAlertMaintenanceWindow = (id) => request.post(`/netops/alert-config/maintenance-windows/${id}/cancel/`)
export const deleteAlertMaintenanceWindow = (id) => request.delete(`/netops/alert-config/maintenance-windows/${id}/`)
export const getAlertNotificationSettings = () => request.get('/netops/alert-config/notification-settings/')
export const saveAlertNotificationSettings = (data) => request.put('/netops/alert-config/notification-settings/', data)
export const listNotificationChannels = () => request.get('/netops/notification-channels/')
export const getNotificationChannel = (platform) => request.get(`/netops/notification-channels/${platform}/`)
export const saveNotificationChannel = (platform, data) => request.put(`/netops/notification-channels/${platform}/`, data)
export const deleteNotificationChannel = (platform) => request.delete(`/netops/notification-channels/${platform}/`)

export const getTopologyGraph = (params = {}) => request.get('/netops/topology/', { params })
export const searchTopologyGraph = (params = {}) => request.get('/netops/topology/search/', { params })
export const findTopologyPath = (data) => request.post('/netops/topology/path/', data)
export const getKnowledgeGraph = (params = {}) => request.get('/netops/knowledge-graph/', { params })
export const searchKnowledgeGraph = (params = {}) => request.get('/netops/knowledge-graph/search/', { params })
export const findKnowledgeGraphPath = (data = {}) => request.post('/netops/knowledge-graph/path/', data)
export const getTopologyLayout = () => request.get('/netops/topology/layout/')
export const saveTopologyLayout = (layout) => request.put('/netops/topology/layout/', { layout })
export const getTopologyNodeLayouts = () => request.get('/netops/topology/node-layouts/')
export const saveTopologyNodeLayouts = (positions) => request.put('/netops/topology/node-layouts/', { positions })
export const overrideTopologyEdgeRelation = (id, relationType) => request.put(
  `/netops/topology/graph/edges/${encodeURIComponent(id)}/relation/`,
  { relation_type: relationType },
)
export const triggerTopologyDiscovery = (data) => request.post('/netops/topology/discover/', data)
export const listTopologyDiscoveryRuns = (params = {}) => request.get('/netops/topology/discovery-runs/', { params })
export const getTopologyDiscoveryRun = (id, params = {}) => request.get(`/netops/topology/discovery-runs/${id}/`, { params })
export const getTopologyDiscoveryEvidence = (id, params = {}) => request.get(`/netops/topology/discovery-runs/${id}/evidence/`, { params })
export const cancelTopologyDiscoveryRun = (id) => request.post(`/netops/topology/discovery-runs/${id}/cancel/`)
export const getTopologyGenerationStatus = () => request.get('/netops/topology/generation-status/')
export const rebuildTopologyGraph = () => request.post('/netops/topology/graph/rebuild/')
export const getTopologyHistory = (params = {}) => request.get('/netops/topology/graph/history/', { params })
export const getTopologyEdgeEvidence = (id) => request.get(`/netops/topology/graph/edges/${id}/evidence/`)
export const listTopologyIcons = () => request.get('/netops/topology/icons/')
export const uploadTopologyIcon = (formData) => request.post('/netops/topology/icons/', formData)
export const setTopologyIconDefault = (deviceType, iconId) => request.put(`/netops/topology/icons/defaults/${deviceType}/`, { icon_id: iconId })
export const setTopologyDeviceIcon = (deviceId, data) => request.put(`/netops/topology/icons/devices/${deviceId}/`, data)

export const listWanLinks = (params = {}) => request.get('/netops/wan-links/', { params })
export const getWanLink = (id) => request.get(`/netops/wan-links/${id}/`)
export const getWanLinkHistory = (id, params = {}) => request.get(`/netops/wan-links/${id}/history/`, { params })
export const listWanMaintenanceWindows = () => request.get('/netops/wan-links/maintenance-windows/')
export const saveWanMaintenanceWindow = (data, id = null) => (id
  ? request.put(`/netops/wan-links/maintenance-windows/${id}/`, data)
  : request.post('/netops/wan-links/maintenance-windows/', data))
export const deleteWanMaintenanceWindow = (id) => request.delete(`/netops/wan-links/maintenance-windows/${id}/`)
export const listWanCapacityRecommendations = (params = {}) => request.get('/netops/wan-links/capacity-recommendations/', { params })
export const refreshWanCapacityRecommendations = () => request.post('/netops/wan-links/capacity-recommendations/refresh/')
export const updateWanCapacityRecommendation = (id, data) => request.patch(`/netops/wan-links/capacity-recommendations/${id}/`, data)
export const listWanProbeTargets = (params = {}) => request.get('/netops/wan-links/probe-targets/', { params })
export const listWanProbeBindings = (params = {}) => request.get('/netops/wan-links/probe-bindings/', { params })
export const saveWanProbeBinding = (data) => request.post('/netops/wan-links/probe-bindings/', data)
export const updateWanProbeBinding = (id, data) => request.put(`/netops/wan-links/probe-bindings/${id}/`, data)
export const deleteWanProbeBinding = (id) => request.delete(`/netops/wan-links/probe-bindings/${id}/`)
export const listWanAlertEvents = (params = {}) => request.get('/netops/wan-links/alerts/', { params })
export const updateWanAlertWorkflow = (id, data) => request.post(`/netops/wan-links/alerts/${id}/workflow/`, data)

export const getCapacityOverview = () => request.get('/netops/capacity/')
export const getCapacityForecast = () => request.get('/netops/capacity/forecast/')
export const getCapacityDeviceTrend = (id, params = {}) => request.get(`/netops/capacity/devices/${id}/trend/`, { params })
export const listCapacitySnapshots = (params = {}) => request.get('/netops/capacity/snapshots/', { params })
export const createCapacitySnapshot = () => request.post('/netops/capacity/snapshots/')
export const getCapacitySnapshot = (id) => request.get(`/netops/capacity/snapshots/${id}/`)
export const getCapacitySnapshotTrend = (params = {}) => request.get('/netops/capacity/snapshot-trend/', { params })

export const listTelemetrySubscriptions = (params = {}) => request.get('/netops/telemetry/', { params })
export const getTelemetrySubscription = (id) => request.get(`/netops/telemetry/${id}/`)
export const listTelemetryProfiles = () => request.get('/netops/telemetry/profiles/')
export const listTelemetryCollectors = () => request.get('/netops/telemetry/collectors/')
export const listTelemetryPublishJobs = (params = {}) => request.get('/netops/telemetry/publish-jobs/', { params })
export const drainTelemetryPublishJobs = (data = {}) => request.post('/netops/telemetry/publish-jobs/drain/', data)
export const getTelemetryReceiverStatus = () => request.get('/netops/telemetry/receiver-status/')
export const publishTelemetryCollector = (id, data = {}) => request.post(`/netops/telemetry/collectors/${id}/publish/`, data)
export const getTelemetryReceiverConfig = (id) => request.get(`/netops/telemetry/collectors/${id}/receiver-config/`)
export const listTelemetryTemplates = (params = {}) => request.get('/netops/telemetry/templates/', { params })
export const getTelemetryTemplate = (id) => request.get(`/netops/telemetry/templates/${id}/`)
export const listTelemetryTlsProfiles = () => request.get('/netops/telemetry/tls-profiles/')
export const getTelemetryDeviceConfig = (id) => request.get(`/netops/telemetry/devices/${id}/config/`)
export const getTelemetryCollectorCapacity = (id) => request.get(`/netops/telemetry/collectors/${id}/capacity/`)
export const listSnmpCollectors = () => request.get('/netops/telemetry/snmp-collectors/')
export const createSnmpCollector = (data) => request.post('/netops/telemetry/snmp-collectors/', data)
export const updateSnmpCollector = (id, data) => request.patch(`/netops/telemetry/snmp-collectors/${id}/`, data)
export const deleteSnmpCollector = (id) => request.delete(`/netops/telemetry/snmp-collectors/${id}/`)
export const compileSnmpCollector = (id, data = {}) => request.post(`/netops/telemetry/snmp-collectors/${id}/compile/`, data)
export const publishSnmpCollector = (id) => request.post(`/netops/telemetry/snmp-collectors/${id}/publish/`)
export const rollbackSnmpCollector = (id) => request.post(`/netops/telemetry/snmp-collectors/${id}/rollback/`)
export const listSnmpCollectorConfigs = (id, params = {}) => request.get(`/netops/telemetry/snmp-collectors/${id}/configs/`, { params })
export const getSnmpCollectorSnapshot = (id) => request.get(`/netops/telemetry/snmp-collectors/${id}/snapshot/`)
export const createTelemetryTemplate = (data) => request.post('/netops/telemetry/templates/', data)
export const updateTelemetryTemplate = (id, data) => request.patch(`/netops/telemetry/templates/${id}/`, data)
export const publishTelemetryTemplate = (id) => request.post(`/netops/telemetry/templates/${id}/publish/`)
export const createTelemetrySubscription = (data) => request.post('/netops/telemetry/subscriptions/', data)
export const enableTelemetrySubscription = (id) => request.post(`/netops/telemetry/${id}/enable/`)
export const disableTelemetrySubscription = (id) => request.post(`/netops/telemetry/${id}/disable/`)
export const retryTelemetrySubscription = (id) => request.post(`/netops/telemetry/${id}/retry/`)
export const deleteTelemetrySubscription = (id) => request.delete(`/netops/telemetry/${id}/`)
export const createTelemetryCollector = (data) => request.post('/netops/telemetry/collectors/', data)
export const updateTelemetryCollector = (id, data) => request.patch(`/netops/telemetry/collectors/${id}/`, data)
export const deleteTelemetryCollector = (id) => request.delete(`/netops/telemetry/collectors/${id}/`)
export const createTelemetryTlsProfile = (data) => request.post('/netops/telemetry/tls-profiles/', data)

// Wave 3：SNMP 采集模块与计划
export const listSnmpModules = (params = {}) => request.get('/netops/telemetry/modules/', { params })
export const createSnmpModule = (data) => request.post('/netops/telemetry/modules/', data)
export const updateSnmpModule = (id, data) => request.patch(`/netops/telemetry/modules/${id}/`, data)
export const deleteSnmpModule = (id) => request.delete(`/netops/telemetry/modules/${id}/`)
export const listSnmpModuleVariants = (params = {}) => request.get('/netops/telemetry/module-variants/', { params })
export const createSnmpModuleVariant = (data) => request.post('/netops/telemetry/module-variants/', data)
export const updateSnmpModuleVariant = (id, data) => request.patch(`/netops/telemetry/module-variants/${id}/`, data)
export const deleteSnmpModuleVariant = (id) => request.delete(`/netops/telemetry/module-variants/${id}/`)
export const listSnmpPlans = (params = {}) => request.get('/netops/telemetry/collection-plans/', { params })
export const getSnmpPlan = (id) => request.get(`/netops/telemetry/collection-plans/${id}/`)
export const createSnmpPlan = (data) => request.post('/netops/telemetry/collection-plans/', data)
export const updateSnmpPlan = (id, data) => request.patch(`/netops/telemetry/collection-plans/${id}/`, data)
export const deleteSnmpPlan = (id) => request.delete(`/netops/telemetry/collection-plans/${id}/`)
export const previewSnmpPlan = (id) => request.get(`/netops/telemetry/collection-plans/${id}/preview/`)

// Wave 4：网络 CMDB
export const listCmdbSites = (params = {}) => request.get('/netops/cmdb-sites/', { params })
export const exportCmdbSites = (params = {}) => request.get('/netops/cmdb-sites/export/', { params, responseType: 'blob' })
export const downloadCmdbSiteImportTemplate = () => request.get('/netops/cmdb-sites/import-template/', { responseType: 'blob' })
export const importCmdbSites = (file, options = {}) => {
  const data = new FormData()
  data.append('file', file)
  Object.entries(options).forEach(([key, value]) => data.append(key, String(value)))
  return request.post('/netops/cmdb-sites/import/', data, { timeout: 120000 })
}
export const getCmdbSite = (id) => request.get(`/netops/cmdb-sites/${id}/`)
export const createCmdbSite = (data) => request.post('/netops/cmdb-sites/', data)
export const updateCmdbSite = (id, data) => request.put(`/netops/cmdb-sites/${id}/`, data)
export const deleteCmdbSite = (id, params = {}) => request.delete(`/netops/cmdb-sites/${id}/`, { params })

export const listCmdbRacks = (params = {}) => request.get('/netops/cmdb-racks/', { params })
export const getCmdbRack = (id) => request.get(`/netops/cmdb-racks/${id}/`)
export const getCmdbRackLayout = (id) => request.get(`/netops/cmdb-racks/${id}/layout/`)
export const getCmdbRacksHall = (params = {}) => request.get('/netops/cmdb-racks/hall/', { params })
export const getCmdbRackStats = () => request.get('/netops/cmdb-racks/stats/')
export const createCmdbRack = (data) => request.post('/netops/cmdb-racks/', data)
export const batchCreateCmdbRacks = (data) => request.post('/netops/cmdb-racks/batch/', data)
export const updateCmdbRack = (id, data) => request.put(`/netops/cmdb-racks/${id}/`, data)
export const deleteCmdbRack = (id) => request.delete(`/netops/cmdb-racks/${id}/`)
export const listCmdbRackTypes = (params = {}) => request.get('/netops/cmdb-rack-types/', { params })
export const createCmdbRackType = (data) => request.post('/netops/cmdb-rack-types/', data)
export const updateCmdbRackType = (id, data) => request.put(`/netops/cmdb-rack-types/${id}/`, data)
export const deleteCmdbRackType = (id) => request.delete(`/netops/cmdb-rack-types/${id}/`)
export const listRackQualityIssues = (params = {}) => request.get('/netops/rack-data-quality/', { params })
export const auditRackQuality = (data = {}) => request.post('/netops/rack-data-quality/audit/', data)
export const resolveRackQualityIssue = (id, data) => request.put(`/netops/rack-data-quality/issues/${id}/resolve/`, data)
export const listRackQualityIssuesByRack = (id, params = {}) => request.get(`/netops/cmdb-racks/${id}/quality-issues/`, { params })
export const auditRackQualityByRack = (id) => request.post(`/netops/cmdb-racks/${id}/quality-issues/audit/`)

export const listCmdbVrfs = (params = {}) => request.get('/netops/cmdb-vrfs/', { params })
export const createCmdbVrf = (data) => request.post('/netops/cmdb-vrfs/', data)
export const updateCmdbVrf = (id, data) => request.put(`/netops/cmdb-vrfs/${id}/`, data)
export const deleteCmdbVrf = (id) => request.delete(`/netops/cmdb-vrfs/${id}/`)

export const listCmdbVlans = (params = {}) => request.get('/netops/cmdb-vlans/', { params })
export const createCmdbVlan = (data) => request.post('/netops/cmdb-vlans/', data)
export const updateCmdbVlan = (id, data) => request.put(`/netops/cmdb-vlans/${id}/`, data)
export const deleteCmdbVlan = (id) => request.delete(`/netops/cmdb-vlans/${id}/`)
export const listVlanBusinessBindings = (params = {}) => request.get('/netops/cmdb-vlan-business-bindings/', { params })
export const createVlanBusinessBinding = (data) => request.post('/netops/cmdb-vlan-business-bindings/', data)
export const updateVlanBusinessBinding = (id, data) => request.put(`/netops/cmdb-vlan-business-bindings/${id}/`, data)
export const deleteVlanBusinessBinding = (id) => request.delete(`/netops/cmdb-vlan-business-bindings/${id}/`)

// Wave 4：IPAM
export const listIpamAddressSpaces = (params = {}) => request.get('/netops/ipam-address-spaces/', { params })
export const createIpamAddressSpace = (data) => request.post('/netops/ipam-address-spaces/', data)
export const listFhrpGroups = (params = {}) => request.get('/netops/ipam-fhrp-groups/', { params })
export const getFhrpGroup = (id) => request.get(`/netops/ipam-fhrp-groups/${id}/`)
export const createFhrpGroup = (data) => request.post('/netops/ipam-fhrp-groups/', data)
export const updateFhrpGroup = (id, data) => request.put(`/netops/ipam-fhrp-groups/${id}/`, data)
export const deleteFhrpGroup = (id, expectedRevision) => request.delete(
  `/netops/ipam-fhrp-groups/${id}/`,
  { params: { expected_revision: expectedRevision } },
)
export const addFhrpGroupMember = (id, data) => request.post(`/netops/ipam-fhrp-groups/${id}/members/`, data)
export const removeFhrpGroupMember = (id, memberId, expectedRevision) => request.delete(
  `/netops/ipam-fhrp-groups/${id}/members/${memberId}/`,
  { params: { expected_revision: expectedRevision } },
)
export const listFhrpVipCandidates = (id, params = {}) => request.get(
  `/netops/ipam-fhrp-groups/${id}/vip-candidates/`,
  { params },
)
export const attachFhrpGroupVip = (id, data) => request.post(`/netops/ipam-fhrp-groups/${id}/vips/`, data)
export const detachFhrpGroupVip = (id, vipId, expectedRevision) => request.delete(
  `/netops/ipam-fhrp-groups/${id}/vips/${vipId}/`,
  { params: { expected_revision: expectedRevision } },
)
export const listIpamVips = (params = {}) => request.get('/netops/ipam-vips/', { params })
export const createIpamVip = (data) => request.post('/netops/ipam-vips/', data)
export const updateIpamVip = (id, data) => request.put(`/netops/ipam-vips/${id}/`, data)
export const deleteIpamVip = (id, expectedRevision) => request.delete(
  `/netops/ipam-vips/${id}/`,
  { params: { expected_revision: expectedRevision } },
)
export const listIpamSubnets = (params = {}) => request.get('/netops/ipam-subnets/', { params })
export const getIpamSubnet = (id) => request.get(`/netops/ipam-subnets/${id}/`)
export const getIpamSubnetTree = () => request.get('/netops/ipam-subnets/tree/')
export const createIpamSubnet = (data) => request.post('/netops/ipam-subnets/', data)
export const updateIpamSubnet = (id, data) => request.put(`/netops/ipam-subnets/${id}/`, data)
export const deleteIpamSubnet = (id, params = {}) => request.delete(`/netops/ipam-subnets/${id}/`, { params })
export const listSubnetAddresses = (id, params = {}) => request.get(`/netops/ipam-subnets/${id}/addresses/`, { params })
export const createSubnetAddress = (id, data) => request.post(`/netops/ipam-subnets/${id}/addresses/`, data)
export const allocateSubnetAddress = (id, data = {}) => request.post(`/netops/ipam-subnets/${id}/allocate/`, data)
export const getIpamAddress = (id) => request.get(`/netops/ipam-addresses/${id}/`)
export const updateIpamAddress = (id, data) => request.put(`/netops/ipam-addresses/${id}/`, data)
export const deleteIpamAddress = (id) => request.delete(`/netops/ipam-addresses/${id}/`)
export const releaseIpamAddress = (id) => request.post(`/netops/ipam-addresses/${id}/release/`)
export const listIpamInventory = (params = {}) => request.get('/netops/ipam-inventory/', { params })
export const previewSubnetAddressSpace = (id, data) => request.post(`/netops/ipam-subnets/${id}/address-space/preview/`, data)
export const applySubnetAddressSpace = (id, data) => request.post(`/netops/ipam-subnets/${id}/address-space/`, data)
export const previewSubnetAddressSpaceBatch = (data) => request.post('/netops/ipam-subnets/address-space/batch/preview/', data)
export const applySubnetAddressSpaceBatch = (data) => request.post('/netops/ipam-subnets/address-space/batch/', data)
export const getSubnetGatewayCandidates = (id, params = {}) => request.get(`/netops/ipam-subnets/${id}/gateway-candidates/`, { params })
export const listInterfacePrefixCandidates = (params = {}) => request.get('/netops/ipam-interface-prefixes/', { params })
export const previewInterfacePrefixImport = (data) => request.post('/netops/ipam-interface-prefixes/preview/', data)
export const generateInterfacePrefixes = (data) => request.post('/netops/ipam-interface-prefixes/generate/', data)

// Wave 4：IPAM 对账与 IP 定位
export const listReconciliationRuns = (params = {}) => request.get('/netops/reconciliation/', { params })
export const listReconciliationFindings = (params = {}) => request.get('/netops/reconciliation/findings/', { params })
export const materializeReconciliation = () => request.post('/netops/reconciliation/materialize/')
export const requestReconciliationAction = (findingId, data) => request.post(`/netops/reconciliation/findings/${findingId}/actions/`, data)
export const approveReconciliationAction = (actionId) => request.post(`/netops/reconciliation/actions/${actionId}/approve/`)
export const rejectReconciliationAction = (actionId, data = {}) => request.post(`/netops/reconciliation/actions/${actionId}/reject/`, data)
export const listReconciliationActions = (params = {}) => request.get('/netops/reconciliation/actions/', { params })
export const listReconciliationIgnoreRules = (params = {}) => request.get('/netops/reconciliation/ignore-rules/', { params })
export const createReconciliationIgnoreRule = (data) => request.post('/netops/reconciliation/ignore-rules/', data)
export const updateReconciliationIgnoreRule = (ruleId, data) => request.patch(`/netops/reconciliation/ignore-rules/${ruleId}/`, data)
export const deleteReconciliationIgnoreRule = (ruleId) => request.delete(`/netops/reconciliation/ignore-rules/${ruleId}/`)

export const locateIp = (data) => request.post('/netops/ip-locator/locate/', data)
export const listNetworkEndpoints = () => request.get('/netops/ip-locator/endpoints/')
export const getArpTable = () => request.get('/netops/ip-locator/arp-table/')
export const getMacChanges = (params = {}) => request.get('/netops/ip-locator/mac-changes/', { params })
export const getRouteCache = (params = {}) => request.get('/netops/ip-locator/route-cache/', { params })
export const getBgpRoutes = (params = {}) => request.get('/netops/ip-locator/bgp-routes/', { params })
export const getRoutingNeighbors = (params = {}) => request.get('/netops/ip-locator/routing-neighbors/', { params })
export const getDevicePanorama = (deviceId, params = {}) => request.get(
  `/netops/ipam/device-panorama/${deviceId}/`,
  { params },
)

// Wave 4：CMDB 台账与网络设备映射
export const listCmdbDeviceMappings = (params = {}) => request.get('/netops/cmdb-mappings/', { params })
export const previewCmdbDeviceMappings = (data) => request.post('/netops/cmdb-mappings/preview/', data)
export const getCmdbMappingReport = (params = {}) => request.get('/netops/cmdb-mappings/report/', { params })
export const importCmdbDeviceMappings = (data) => request.post('/netops/cmdb-mappings/import/', data)
export const deleteCmdbDeviceMapping = (id) => request.delete(`/netops/cmdb-mappings/${id}/`)

export const listCmdbDeviceTypes = (params = {}) => request.get('/netops/cmdb-device-types/', { params })
export const createCmdbDeviceType = (data) => request.post('/netops/cmdb-device-types/', data)
export const updateCmdbDeviceType = (id, data) => request.put(`/netops/cmdb-device-types/${id}/`, data)
export const deleteCmdbDeviceType = (id) => request.delete(`/netops/cmdb-device-types/${id}/`)

export const listRackDevices = (params = {}) => request.get('/netops/cmdb-rack-devices/', { params })
export const createRackDevice = (data) => request.post('/netops/cmdb-rack-devices/', data)
export const updateRackDevice = (id, data) => request.put(`/netops/cmdb-rack-devices/${id}/`, data)
export const deleteRackDevice = (id) => request.delete(`/netops/cmdb-rack-devices/${id}/`)
export const getRackDevicePorts = (id) => request.get(`/netops/cmdb-rack-devices/${id}/ports/`)
export const validateRackPlacement = (data) => request.post('/netops/cmdb-rack-devices/validate/', data)
export const batchRackDevices = (data) => request.post('/netops/cmdb-rack-devices/batch/', data)

export const listOdfFrames = (params = {}) => request.get('/netops/cmdb-odf/', { params })
export const getOdfFrame = (id) => request.get(`/netops/cmdb-odf/${id}/`)
export const getOdfStats = () => request.get('/netops/cmdb-odf/stats/')
export const createOdfFrame = (data) => request.post('/netops/cmdb-odf/', data)
export const updateOdfFrame = (id, data) => request.put(`/netops/cmdb-odf/${id}/`, data)
export const deleteOdfFrame = (id, params = {}) => request.delete(`/netops/cmdb-odf/${id}/`, { params })
export const traceOdfLinks = (params = {}) => request.get('/netops/cmdb-odf/trace/', { params })
export const listOdfBindableDevices = (params = {}) => request.get('/netops/cmdb-odf/bindable-devices/', { params })
export const listOdfDeviceInterfaces = (params = {}) => request.get('/netops/cmdb-odf/device-interfaces/', { params })
export const upsertOdfPort = (id, data) => request.post(`/netops/cmdb-odf/${id}/ports/`, data)
export const updateOdfTray = (frameId, trayId, data) => request.put(`/netops/cmdb-odf/${frameId}/trays/${trayId}/`, data)

// Wave 5：作业中心
export const listAutomationJobs = (params = {}) => request.get('/netops/automation/jobs/', { params })
export const listAutomationSchedules = (params = {}) => request.get('/netops/automation/schedules/', { params })
export const getAutomationScheduleSummary = () => request.get('/netops/automation/schedules/summary/')
export const getAutomationSchedule = (id) => request.get(`/netops/automation/schedules/${id}/`)
export const previewAutomationCron = (params = {}) => request.get('/netops/automation/schedules/cron-preview/', { params })
export const listAutomationScheduleFuture = (params = {}) => request.get('/netops/automation/schedules/future/', { params })
export const listAutomationScheduleApprovers = () => request.get('/netops/automation/schedules/approvers/')
export const requestAutomationScheduleApproval = (data) => request.post('/netops/automation/schedules/approval-request/', data)
export const verifyAutomationScheduleApproval = (data) => request.post('/netops/automation/schedules/approval-verify/', data)
export const createAutomationSchedule = (data) => request.post('/netops/automation/schedules/', data)
export const updateAutomationSchedule = (id, data) => request.put(`/netops/automation/schedules/${id}/`, data)
export const deleteAutomationSchedule = (id, data) => request.delete(`/netops/automation/schedules/${id}/`, { data })
export const toggleAutomationSchedule = (id, data) => request.post(`/netops/automation/schedules/${id}/toggle/`, data)
export const listAutomationScheduleRuns = (id, params = {}) => request.get(`/netops/automation/schedules/${id}/runs/`, { params })
export const resolveAutomationScheduleRun = (id, runId, data) => request.post(`/netops/automation/schedules/${id}/runs/${runId}/resolve/`, data)
export const getAutomationJob = (id) => request.get(`/netops/automation/jobs/${id}/`)
export const getAutomationJobQueue = (id) => request.get(`/netops/automation/jobs/${id}/queue/`)
export const listAutomationJobLogs = (id, params = {}) => request.get(`/netops/automation/jobs/${id}/logs/`, { params })
export const createAutomationJob = (data) => request.post('/netops/automation/jobs/', data)
export const cancelAutomationJob = (id) => request.post(`/netops/automation/jobs/${id}/cancel/`)
export const retryAutomationJob = (id) => request.post(`/netops/automation/jobs/${id}/retry/`)

// Wave 5：巡检
export const listInspectionRuns = (params = {}) => request.get('/netops/automation/inspection/', { params })
export const getInspectionRun = (id) => request.get(`/netops/automation/inspection/${id}/`)
export const getInspectionTrends = (params = {}) => request.get('/netops/automation/inspection/trends/', { params })
export const exportInspectionReport = (id, format, params = {}) => request.get(
  `/netops/automation/inspection/${id}/export/`,
  { params: { format, ...params }, responseType: 'blob' },
)
export const compareInspectionRuns = (id, otherRunId) => request.get(`/netops/automation/inspection/${id}/compare/`, { params: { other_run_id: otherRunId } })
export const getInspectionDeviceHistory = (deviceId, params = {}) => request.get(`/netops/automation/inspection/devices/${deviceId}/history/`, { params })
export const runInspection = (data) => request.post('/netops/automation/inspection/run/', data)
export const listInspectionSchedules = (params = {}) => request.get('/netops/automation/inspection/schedules/', { params })
export const createInspectionSchedule = (data) => request.post('/netops/automation/inspection/schedules/', data)
export const updateInspectionSchedule = (id, data) => request.put(`/netops/automation/inspection/schedules/${id}/`, data)
export const deleteInspectionSchedule = (id) => request.delete(`/netops/automation/inspection/schedules/${id}/`)
export const listInspectionItems = (params = {}) => request.get('/netops/automation/inspection/items/', { params })
export const createInspectionItem = (data) => request.post('/netops/automation/inspection/items/', data)
export const updateInspectionItem = (id, data) => request.put(`/netops/automation/inspection/items/${id}/`, data)
export const deleteInspectionItem = (id) => request.delete(`/netops/automation/inspection/items/${id}/`)
export const listInspectionRules = (params = {}) => request.get('/netops/automation/inspection/rules/', { params })
export const createInspectionRule = (data) => request.post('/netops/automation/inspection/rules/', data)
export const updateInspectionRule = (id, data) => request.put(`/netops/automation/inspection/rules/${id}/`, data)
export const deleteInspectionRule = (id) => request.delete(`/netops/automation/inspection/rules/${id}/`)

// Wave 5：脚本库
export const listAutomationScripts = (params = {}) => request.get('/netops/automation/scripts/', { params })
export const getAutomationScriptSummary = () => request.get('/netops/automation/scripts/summary/')
export const getAutomationScript = (id) => request.get(`/netops/automation/scripts/${id}/`)
export const createAutomationScript = (data) => request.post('/netops/automation/scripts/', data)
export const updateAutomationScript = (id, data) => request.put(`/netops/automation/scripts/${id}/`, data)
export const deleteAutomationScript = (id) => request.delete(`/netops/automation/scripts/${id}/`)
export const reviewAutomationScript = (id, data) => request.post(`/netops/automation/scripts/${id}/review/`, data)
export const validateAutomationScript = (data) => request.post('/netops/automation/scripts/validate/', data)
export const listAutomationScriptApprovers = () => request.get('/netops/automation/scripts/approvers/')

// Wave 5：Playbook 版本治理
export const listPlaybookFamilies = (params = {}) => request.get('/netops/automation/playbooks/', { params })
export const listPlaybookPlatforms = () => request.get('/netops/automation/playbooks/platforms/')
export const listPlaybookScenarios = () => request.get('/netops/automation/playbooks/scenarios/')
export const listPlaybookVersions = (playbookId, params = {}) => request.get(`/netops/automation/playbooks/${playbookId}/versions/`, { params })
export const createPlaybookVersion = (playbookId, data) => request.post(`/netops/automation/playbooks/${playbookId}/versions/`, data)
export const getPlaybookVersion = (versionId) => request.get(`/netops/automation/playbook-versions/${versionId}/`)
export const updatePlaybookVersion = (versionId, data) => request.put(`/netops/automation/playbook-versions/${versionId}/`, data)
export const validatePlaybookVersion = (versionId) => request.post(`/netops/automation/playbook-versions/${versionId}/validate/`)
export const submitPlaybookVersion = (versionId) => request.post(`/netops/automation/playbook-versions/${versionId}/submit/`)
export const approvePlaybookVersion = (versionId) => request.post(`/netops/automation/playbook-versions/${versionId}/approve/`)
export const publishPlaybookVersion = (versionId) => request.post(`/netops/automation/playbook-versions/${versionId}/publish/`)
export const rollbackPlaybookVersion = (playbookId, versionId) => request.post(`/netops/automation/playbooks/${playbookId}/rollback/`, { version_id: versionId })

// Wave 5：Playbook 实时执行
export const listPlaybookExecutions = (params = {}) => request.get('/netops/automation/playbook-executions/', { params })
export const getPlaybookExecution = (id) => request.get(`/netops/automation/playbook-executions/${id}/`)
export const createPlaybookExecution = (data) => request.post('/netops/automation/playbook-executions/', data)
export const cancelPlaybookExecution = (id) => request.post(`/netops/automation/playbook-executions/${id}/cancel/`)
export const listPlaybookExecutionApprovals = (id) => request.get(`/netops/automation/playbook-executions/${id}/approvals/`)
export const approvePlaybookExecutionApproval = (id, approvalId, data = {}) =>
  request.post(`/netops/automation/playbook-executions/${id}/approvals/${approvalId}/approve/`, data)
export const rejectPlaybookExecutionApproval = (id, approvalId, data = {}) =>
  request.post(`/netops/automation/playbook-executions/${id}/approvals/${approvalId}/reject/`, data)

// Wave 7：PAM JIT 临时授权
export const listPamJitGrants = (params = {}) => request.get('/netops/pam/jit-grants/', { params })
export const getPamJitGrant = (id) => request.get(`/netops/pam/jit-grants/${id}/`)
export const createPamJitGrant = (data) => request.post('/netops/pam/jit-grants/', data)
export const revokePamJitGrant = (id) => request.post(`/netops/pam/jit-grants/${id}/revoke/`)
export const checkPamJitGrant = (id, data) => request.post(`/netops/pam/jit-grants/${id}/check/`, data)
export const reviewPamBreakGlass = (id, data) => request.post(`/netops/pam/jit-grants/${id}/review/`, data)

// Wave 8：设备平台识别与绑定
export const identifyPlatform = (data) => request.post('/netops/platforms/identify/', data)
export const identifyDevicePlatform = (deviceId, data) => request.post(`/netops/platforms/devices/${deviceId}/identify/`, data)
export const bindDevicePlatform = (deviceId, data) => request.post(`/netops/platforms/devices/${deviceId}/bind/`, data)

// ── Wave 6 工单、服务申请与 SLA ──
export const listUnifiedTickets = (params = {}) => request.get('/netops/tickets/', { params })
export const getTicketSummary = (params = {}) => request.get('/netops/tickets/summary/', { params })

export const listIncidentTickets = (params = {}) => request.get('/netops/ticket-incidents/', { params })
export const getIncidentTicket = (id) => request.get(`/netops/ticket-incidents/${id}/`)
export const performIncidentTicketAction = (id, data) => request.post(`/netops/ticket-incidents/${id}/actions/`, data)
export const batchIncidentTicketActions = (data) => request.post('/netops/ticket-incidents/batch-actions/', data)
export const exportIncidentTickets = (params = {}) => request.get('/netops/ticket-incidents/export/', { params, responseType: 'blob' })
export const createTicketFromIncident = (incidentId) => request.post(`/netops/ticket-incidents/from-incident/${incidentId}/`)

export const listTicketAssignmentGroups = () => request.get('/netops/ticket-assignment-groups/')
export const createTicketAssignmentGroup = (data) => request.post('/netops/ticket-assignment-groups/', data)
export const updateTicketAssignmentGroup = (id, data) => request.put(`/netops/ticket-assignment-groups/${id}/`, data)
export const deleteTicketAssignmentGroup = (id) => request.delete(`/netops/ticket-assignment-groups/${id}/`)
export const listTicketGroupMembers = (id) => request.get(`/netops/ticket-assignment-groups/${id}/members/`)
export const addTicketGroupMember = (id, data) => request.post(`/netops/ticket-assignment-groups/${id}/members/`, data)
export const searchTicketUsers = (params = {}) => request.get('/netops/ticket-assignment-groups/users/', { params })
export const removeTicketGroupMember = (id, userId) => request.delete(`/netops/ticket-assignment-groups/${id}/members/${userId}/`)

export const listServiceCatalog = (params = {}) => request.get('/netops/service-catalog/', { params })
export const getServiceCatalogItem = (id) => request.get(`/netops/service-catalog/${id}/`)
export const createServiceCatalogItem = (data) => request.post('/netops/service-catalog/', data)
export const publishServiceCatalogVersion = (id, data) => request.post(`/netops/service-catalog/${id}/versions/`, data)
export const deactivateServiceCatalogItem = (id) => request.post(`/netops/service-catalog/${id}/deactivate/`)
export const activateServiceCatalogItem = (id) => request.post(`/netops/service-catalog/${id}/activate/`)
export const deleteServiceCatalogItem = (id) => request.delete(`/netops/service-catalog/${id}/`)

export const listServiceRequests = (params = {}) => request.get('/netops/service-requests/', { params })
export const getServiceRequest = (id) => request.get(`/netops/service-requests/${id}/`)
export const createServiceRequest = (data) => request.post('/netops/service-requests/', data)
export const performServiceRequestAction = (id, data) => request.post(`/netops/service-requests/${id}/actions/`, data)
export const batchServiceRequestActions = (data) => request.post('/netops/service-requests/batch-actions/', data)
export const exportServiceRequests = (params = {}) => request.get('/netops/service-requests/export/', { params, responseType: 'blob' })
export const linkServiceRequestChangeOrder = (id, data) => request.post(`/netops/service-requests/${id}/change-orders/`, data)

export const listTicketWorkCalendars = () => request.get('/netops/ticket-sla/work-calendars/')
export const saveTicketWorkCalendar = (data) => request.post('/netops/ticket-sla/work-calendars/', data)
export const listTicketSlaPolicies = () => request.get('/netops/ticket-sla/policies/')
export const saveTicketSlaPolicy = (data) => request.post('/netops/ticket-sla/policies/', data)
export const listTicketSlaBreaches = (params = {}) => request.get('/netops/ticket-sla/breaches/', { params })
export const exportTicketSlaBreaches = (params = {}) => request.get('/netops/ticket-sla/breaches/export/', { params, responseType: 'blob' })
export const getTicketSlaNotificationSettings = () => request.get('/netops/ticket-sla/notification-settings/')
export const saveTicketSlaNotificationSettings = (data) => request.post('/netops/ticket-sla/notification-settings/', data)

// ── Wave 7 PAM 会话审计与访问申请 ──
export const listPamSessions = (params = {}) => request.get('/netops/pam/sessions/', { params })
export const getPamSession = (id) => request.get(`/netops/pam/sessions/${id}/`)
export const getPamSessionCommands = (id) => request.get(`/netops/pam/sessions/${id}/commands/`)
export const getPamSessionRecording = (id) => request.get(`/netops/pam/sessions/${id}/recording/`, { responseType: 'blob' })
export const getPamSessionReplay = (id) => request.get(`/netops/pam/sessions/${id}/replay/`)
export const listPamSessionInterventions = (id) => request.get(`/netops/pam/sessions/${id}/interventions/`)
export const getPamSessionCommandRisk = (id) => request.get(`/netops/pam/sessions/${id}/command-risk/`)
export const intervenePamSession = (id, data) => request.post(`/netops/pam/sessions/${id}/interventions/`, data)
export const takeoverPamSession = (id) => request.post(`/netops/pam/sessions/${id}/takeover/`)
export const listPamSessionFiles = (id, params = {}) => request.get(`/netops/pam/sessions/${id}/files/`, { params })
export const downloadPamSessionFile = (id, params = {}) => request.get(`/netops/pam/sessions/${id}/files/download/`, { params, responseType: 'blob' })
export const uploadPamSessionFile = (id, formData) => request.post(`/netops/pam/sessions/${id}/files/upload/`, formData, { headers: { 'Content-Type': 'multipart/form-data' } })
export const initPamSessionUpload = (id, formData) => request.post(`/netops/pam/sessions/${id}/files/upload/init/`, formData, { headers: { 'Content-Type': 'multipart/form-data' } })
export const uploadPamSessionChunk = (id, formData) => request.post(`/netops/pam/sessions/${id}/files/upload/chunk/`, formData, { headers: { 'Content-Type': 'multipart/form-data' } })
export const getPamSessionUploadStatus = (id, params = {}) => request.get(`/netops/pam/sessions/${id}/files/upload/status/`, { params })
export const listPamSessionTransfers = (id, params = {}) => request.get(`/netops/pam/sessions/${id}/transfers/`, { params })
export const listPamBatchOperations = (params = {}) => request.get('/netops/pam/batch-operations/', { params })
export const createPamBatchOperation = (data) => request.post('/netops/pam/batch-operations/', data)
export const updatePamBatchOperationProgress = (id, data) => request.post(`/netops/pam/batch-operations/${id}/progress/`, data)
export const listPamTacacs = (params = {}) => request.get('/netops/pam/tacacs/', { params })
export const reconcilePamTacacs = (data) => request.post('/netops/pam/tacacs/reconcile/', data)
export const getPamTacacsCollector = () => request.get('/netops/pam/tacacs/collector/')
export const collectPamTacacs = (data = {}) => request.post('/netops/pam/tacacs/collect/', data)
export const listPamTacacsRecords = (params = {}) => request.get('/netops/pam/tacacs/records/', { params })
export const killPamSession = (id) => request.post(`/netops/pam/sessions/${id}/kill/`)
export const exportPamSessions = (params = {}) => request.get('/netops/pam/sessions/export/', { params, responseType: 'blob' })
export const createPamTerminalSession = (data) => request.post('/netops/pam/sessions/', data)
export const createPamRemoteDesktopSession = (data) => request.post('/netops/pam/remote-desktop/sessions/', data)
export const getPamRemoteDesktopProfiles = (assetId) => request.get(`/netops/pam/remote-desktop/profiles/${assetId}/`)
export const savePamRemoteDesktopProfile = (assetId, protocol, data) => request.put(`/netops/pam/remote-desktop/profiles/${assetId}/${protocol}/`, data)
export const recoverPamRemoteDesktopSessions = () => request.post('/netops/pam/remote-desktop/recover/')
export const listPamAccessRequests = (params = {}) => request.get('/netops/pam/access-requests/', { params })
export const createPamAccessRequest = (data) => request.post('/netops/pam/access-requests/', data)
export const approvePamAccessRequest = (id, data = {}) => request.post(`/netops/pam/access-requests/${id}/approve/`, data)
export const rejectPamAccessRequest = (id, data = {}) => request.post(`/netops/pam/access-requests/${id}/reject/`, data)
export const listPamAssets = (params = {}) => request.get('/netops/pam/assets/', { params })

// ── Wave 7 PAM Windows 资产 WinRM 管理 ──
export const listPamWindowsAssets = (params = {}) => request.get('/netops/pam/windows/', { params })
export const testPamWindowsAsset = (id) => request.post(`/netops/pam/windows/${id}/test/`)
export const getPamWindowsSummary = (id) => request.get(`/netops/pam/windows/${id}/summary/`)
export const listPamWindowsServices = (id, params = {}) => request.get(`/netops/pam/windows/${id}/services/`, { params })
export const runPamWindowsServiceAction = (id, serviceName, data) => request.post(`/netops/pam/windows/${id}/services/${encodeURIComponent(serviceName)}/actions/`, data)

// ── Wave 8 运行报表 ──
export const getReportsDashboard = (params = {}) => request.get('/netops/reports/dashboard/', { params })
export const exportReports = (params = {}) => request.get('/netops/reports/export/', { params, responseType: 'blob' })
export const listCustomReports = () => request.get('/netops/custom-reports/')
export const getCustomReportDatasets = () => request.get('/netops/custom-reports/datasets/')
export const createCustomReport = (data) => request.post('/netops/custom-reports/', data)
export const updateCustomReport = (id, data) => request.put(`/netops/custom-reports/${id}/`, data)
export const deleteCustomReport = (id) => request.delete(`/netops/custom-reports/${id}/`)
export const runCustomReport = (id) => request.post(`/netops/custom-reports/${id}/run/`)
export const exportCustomReport = (id, params = {}) => request.get(`/netops/custom-reports/${id}/export/`, { params, responseType: 'blob' })
export const listReportSubscriptions = () => request.get('/netops/report-subscriptions/')
export const getReportSubscription = (id) => request.get(`/netops/report-subscriptions/${id}/`)
export const createReportSubscription = (data) => request.post('/netops/report-subscriptions/', data)
export const updateReportSubscription = (id, data) => request.put(`/netops/report-subscriptions/${id}/`, data)
export const deleteReportSubscription = (id) => request.delete(`/netops/report-subscriptions/${id}/`)
export const listReportSubscriptionRuns = (id, params = {}) => request.get(`/netops/report-subscriptions/${id}/runs/`, { params })
export const runReportSubscription = (id) => request.post(`/netops/report-subscriptions/${id}/run/`)
export const retryReportSubscriptionRun = (id, runId) => request.post(`/netops/report-subscriptions/${id}/runs/${runId}/retry/`)
export const searchReportRecipients = (params = {}) => request.get('/netops/report-subscriptions/recipients/', { params })

// ── Wave 8 平台注册与版本 ──
export const listPlatformProfiles = () => request.get('/netops/platforms/profiles/')
export const getPlatformProfile = (id) => request.get(`/netops/platforms/profiles/${id}/`)
export const createPlatformProfile = (data) => request.post('/netops/platforms/profiles/', data)
export const updatePlatformProfile = (id, data) => request.put(`/netops/platforms/profiles/${id}/`, data)
export const deletePlatformProfile = (id) => request.delete(`/netops/platforms/profiles/${id}/`)
export const getPlatformCapabilities = () => request.get('/netops/platforms/capabilities/')
export const getPlatformProfileHealth = (id, params = {}) => request.get(`/netops/platforms/profiles/${id}/health/`, { params })
export const listPlatformProfileActions = (id, params = {}) => request.get(`/netops/platforms/profiles/${id}/actions/`, { params })
export const createPlatformRelease = (id, data = {}) => request.post(`/netops/platforms/profiles/${id}/releases/`, data)
export const rollbackPlatformProfile = (id, data = {}) => request.post(`/netops/platforms/profiles/${id}/rollback/`, data)
export const deletePlatformRelease = (id) => request.delete(`/netops/platforms/releases/${id}/`)
export const validatePlatformRelease = (id) => request.post(`/netops/platforms/releases/${id}/validate/`)
export const submitPlatformRelease = (id) => request.post(`/netops/platforms/releases/${id}/submit/`)
export const withdrawPlatformRelease = (id) => request.post(`/netops/platforms/releases/${id}/withdraw/`)
export const approvePlatformRelease = (id) => request.post(`/netops/platforms/releases/${id}/approve/`)
export const rejectPlatformRelease = (id, data = {}) => request.post(`/netops/platforms/releases/${id}/reject/`, data)
export const publishPlatformRelease = (id) => request.post(`/netops/platforms/releases/${id}/publish/`)
export const updatePlatformReleaseAction = (id, actionCode, data) => request.put(`/netops/platforms/releases/${id}/actions/${actionCode}/`, data)
export const listPlatformConflicts = (params = {}) => request.get('/netops/platforms/identification-conflicts/', { params })
export const previewPlatformAction = (data) => request.post('/netops/platforms/actions/preview/', data)
export const executePlatformAction = (data) => request.post('/netops/platforms/actions/execute/', data)
export const batchExecutePlatformActions = (data) => request.post('/netops/platforms/actions/batch/', data)
export const listPlatformActionTemplates = (params = {}) => request.get('/netops/platforms/action-templates/', { params })
export const createPlatformActionTemplate = (data) => request.post('/netops/platforms/action-templates/', data)
export const updatePlatformActionTemplate = (id, data) => request.put(`/netops/platforms/action-templates/${id}/`, data)
export const deletePlatformActionTemplate = (id) => request.delete(`/netops/platforms/action-templates/${id}/`)
export const listDeviceActionRuns = (deviceId, params = {}) => request.get(`/netops/platforms/devices/${deviceId}/action-runs/`, { params })

// ── Wave 8 对象存储 ──
export const listLibrenmsInstances = () => request.get('/netops/platforms/librenms/instances/')
export const createLibrenmsInstance = (data) => request.post('/netops/platforms/librenms/instances/', data)
export const updateLibrenmsInstance = (id, data) => request.patch(`/netops/platforms/librenms/instances/${id}/`, data)
export const deleteLibrenmsInstance = (id, force = false) =>
  request.delete(`/netops/platforms/librenms/instances/${id}/${force ? '?force=1' : ''}`)
export const listLibrenmsWirelessControllers = (id, params = {}) =>
  request.get(`/netops/platforms/librenms/instances/${id}/wireless/`, { params })
export const syncLibrenmsWirelessControllers = (id) =>
  request.post(`/netops/platforms/librenms/instances/${id}/wireless/sync/`)
export const checkLibrenmsHealth = (id) => request.post(`/netops/platforms/librenms/instances/${id}/health/`)
export const listLibrenmsNativeDevices = (id, params = {}) => request.get(`/netops/platforms/librenms/instances/${id}/devices/`, { params })
export const listLibrenmsBindings = (params = {}) => request.get('/netops/platforms/librenms/bindings/', { params })
export const upsertLibrenmsBinding = (data) => request.post('/netops/platforms/librenms/bindings/upsert/', data)
export const disableLibrenmsBinding = (data) => request.post('/netops/platforms/librenms/bindings/disable/', data)
export const bulkUpsertLibrenmsBindings = (data) => request.post('/netops/platforms/librenms/bindings/bulk/', data)
export const bulkDisableLibrenmsBindings = (data) => request.post('/netops/platforms/librenms/bindings/bulk/disable/', data)
export const listLibrenmsInstanceAlerts = (id, params = {}) => request.get(`/netops/platforms/librenms/instances/${id}/alerts/`, { params })
export const syncLibrenmsAlerts = (id) => request.post(`/netops/platforms/librenms/instances/${id}/alerts/sync/`)
export const listLibrenmsRules = (params = {}) => request.get('/netops/platforms/librenms/rules/', { params })
export const getLibrenmsRulesStatus = () => request.get('/netops/platforms/librenms/rules/status/')
export const syncLibrenmsRules = () => request.post('/netops/platforms/librenms/rules/sync/')

export const getStorageStatus = () => request.get('/netops/storage/status/')
export const listStorageObjects = (params = {}) => request.get('/netops/storage/objects/', { params })
export const getStorageObjectContent = (params = {}) => request.get('/netops/storage/objects/content/', { params, responseType: 'text' })
export const listStorageProviders = () => request.get('/netops/storage/providers/')
export const createStorageProvider = (data) => request.post('/netops/storage/providers/', data)
export const updateStorageProvider = (id, data) => request.put(`/netops/storage/providers/${id}/`, data)
export const deleteStorageProvider = (id) => request.delete(`/netops/storage/providers/${id}/`)
export const testStorageProvider = (data) => request.post('/netops/storage/providers/test/', data)
export const testSavedStorageProvider = (id) => request.post(`/netops/storage/providers/${id}/test/`)
export const listStorageUsages = () => request.get('/netops/storage/usages/')
export const updateStorageUsage = (purpose, data) => request.put(`/netops/storage/usages/${purpose}/`, data)
export const bulkUpdateStorageUsages = (data) => request.post('/netops/storage/usages/bulk/', data)
export const testStorageUsage = (purpose, data) => request.post(`/netops/storage/usages/${purpose}/test/`, data)
export const auditStorageUsage = (purpose, data) => request.post(`/netops/storage/usages/${purpose}/audit/`, data)
export const uploadStorageObject = (formData) => request.post('/netops/storage/upload/', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
export const deleteStorageObject = (data) => request.post('/netops/storage/objects/delete/', data)
export const listStorageMigrations = (params = {}) => request.get('/netops/storage/migrations/', { params })
export const getStorageMigration = (id) => request.get(`/netops/storage/migrations/${id}/`)
export const createStorageMigration = (data) => request.post('/netops/storage/migrations/', data)

// ── Wave 9 知识库 ──
export const getKnowledgeStats = () => request.get('/netops/knowledge/stats/')
export const listKnowledgeBases = () => request.get('/netops/knowledge/bases/')
export const createKnowledgeBase = (data) => request.post('/netops/knowledge/bases/', data)
export const listKnowledgeDirectories = () => request.get('/netops/knowledge/directories/')
export const createKnowledgeDirectory = (data) => request.post('/netops/knowledge/directories/', data)
export const renameKnowledgeDirectory = (id, data) => request.patch(`/netops/knowledge/directories/${id}/`, data)
export const deleteKnowledgeDirectory = (id) => request.delete(`/netops/knowledge/directories/${id}/`)
export const listKnowledgeDocuments = (params = {}) => request.get('/netops/knowledge/documents/', { params })
export const getKnowledgeDocument = (id) => request.get(`/netops/knowledge/documents/${id}/`)
export const getKnowledgeDocumentImpact = (id) => request.get(`/netops/knowledge/documents/${id}/impact/`)
export const performKnowledgeDocumentAction = (id, data) => request.post(`/netops/knowledge/documents/${id}/actions/`, data)
export const batchDeleteKnowledgeDocuments = (data) => request.post('/netops/knowledge/documents/batch-delete/', data)
export const exportKnowledgeDocuments = (params = {}) => request.get('/netops/knowledge/documents/export/', { params, responseType: 'blob' })
export const importKnowledgeBundle = (data) => request.post('/netops/knowledge/documents/import/', data)
export const uploadKnowledgeDocument = (data) => request.post('/netops/knowledge/documents/upload/', data)
export const reindexKnowledgeDocument = (id, data) => request.post(`/netops/knowledge/documents/${id}/reindex/`, data)
export const getKnowledgeReindexJob = (id) => request.get(`/netops/knowledge/reindex-jobs/${id}/`)
export const listKnowledgeSources = (params = {}) => request.get('/netops/knowledge/sources/', { params })
export const createKnowledgeSource = (data) => request.post('/netops/knowledge/sources/', data)
export const updateKnowledgeSource = (id, data) => request.put(`/netops/knowledge/sources/${id}/`, data)
export const validateKnowledgeSource = (id) => request.post(`/netops/knowledge/sources/${id}/validate/`)
export const enableKnowledgeSource = (id) => request.post(`/netops/knowledge/sources/${id}/enable/`)
export const disableKnowledgeSource = (id, data = {}) => request.post(`/netops/knowledge/sources/${id}/disable/`, data)
export const deleteKnowledgeSource = (id) => request.delete(`/netops/knowledge/sources/${id}/`)
export const getKnowledgeCatalog = (params = {}) => request.get('/netops/knowledge/catalog/', { params })
export const listKnowledgeCatalogAliases = (params = {}) => request.get('/netops/knowledge/catalog/aliases/', { params })
export const resolveKnowledgeCatalogAlias = (params = {}) => request.get('/netops/knowledge/catalog/resolve/', { params })
export const createKnowledgeCatalogModel = (data) => request.post('/netops/knowledge/catalog/', data)
export const updateKnowledgeCatalogModel = (id, data) => request.patch(`/netops/knowledge/catalog/${id}/`, data)
export const deleteKnowledgeCatalogModel = (id, params = {}) => request.delete(`/netops/knowledge/catalog/${id}/`, { params })
export const listKnowledgeConversations = (params = {}) => request.get('/netops/knowledge/conversations/', { params })
export const createKnowledgeConversation = (data = {}) => request.post('/netops/knowledge/conversations/', data)
export const getKnowledgeConversation = (id) => request.get(`/netops/knowledge/conversations/${id}/`)
export const renameKnowledgeConversation = (id, data) => request.patch(`/netops/knowledge/conversations/${id}/`, data)
export const deleteKnowledgeConversation = (id) => request.delete(`/netops/knowledge/conversations/${id}/`)
export const chatKnowledgeAssistant = (data) => request.post('/netops/knowledge/assistant/chat/', data)
export const getKnowledgeAssistantStatus = () => request.get('/netops/knowledge/assistant/status/')
export const listKnowledgeAssistantModels = () => request.get('/netops/knowledge/assistant/models/')
export const getKnowledgeConversationFeedback = (id) => request.get(`/netops/knowledge/conversations/${id}/feedback/`)
export const submitKnowledgeConversationFeedback = (id, data) => request.post(`/netops/knowledge/conversations/${id}/feedback/`, data)
export const setKnowledgeConversationModel = (id, data) => request.post(`/netops/knowledge/conversations/${id}/model/`, data)
export const listKnowledgeDiagnosticCases = (params = {}) => request.get('/netops/knowledge/diagnostic-cases/', { params })
export const getKnowledgeDiagnosticCase = (id) => request.get(`/netops/knowledge/diagnostic-cases/${id}/`)
export const createKnowledgeDiagnosticCase = (data) => request.post('/netops/knowledge/diagnostic-cases/', data)
export const updateKnowledgeDiagnosticCase = (id, data) => request.patch(`/netops/knowledge/diagnostic-cases/${id}/`, data)
export const listKnowledgeProviders = (params = {}) => request.get('/netops/knowledge/providers/', { params })
export const createKnowledgeProvider = (data) => request.post('/netops/knowledge/providers/', data)
export const updateKnowledgeProvider = (id, data) => request.patch(`/netops/knowledge/providers/${id}/`, data)
export const deleteKnowledgeProvider = (id) => request.delete(`/netops/knowledge/providers/${id}/`)
export const getKnowledgeProviderSecurity = (id) => request.get(`/netops/knowledge/providers/${id}/security/`)
export const saveKnowledgeProviderSecurity = (id, data) => request.put(`/netops/knowledge/providers/${id}/security/`, data)
export const listKnowledgeModels = (params = {}) => request.get('/netops/knowledge/models/', { params })
export const createKnowledgeModel = (data) => request.post('/netops/knowledge/models/', data)
export const updateKnowledgeModel = (id, data) => request.patch(`/netops/knowledge/models/${id}/`, data)
export const deleteKnowledgeModel = (id) => request.delete(`/netops/knowledge/models/${id}/`)
export const listKnowledgeUatCases = (params = {}) => request.get('/netops/knowledge/uat/', { params })
export const signKnowledgeUatCase = (id, data) => request.post(`/netops/knowledge/uat/${id}/sign/`, data)
export const getKnowledgeUatHistory = (id) => request.get(`/netops/knowledge/uat/${id}/history/`)
export const listKnowledgeRetrievalTraces = (params = {}) => request.get('/netops/knowledge/retrieval-traces/', { params })
export const getKnowledgeRetrievalTrace = (id) => request.get(`/netops/knowledge/retrieval-traces/${id}/`)

export async function streamKnowledgeAssistant(data, handlers = {}) {
  const { signal, onEvent } = handlers
  let user = null
  try { user = JSON.parse(localStorage.getItem(USER_KEY) || 'null') } catch { /* ignore invalid cache */ }
  if (user?.is_preview) {
    throw new Error('访客体验模式：可浏览页面和表单，暂不支持提交或执行操作。')
  }
  const token = localStorage.getItem(TOKEN_KEY)
  const response = await fetch('/api/netops/knowledge/assistant/stream/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Token ${token}` } : {}),
    },
    body: JSON.stringify(data),
    signal,
  })
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`
    try {
      const body = await response.json()
      const detail = body?.detail || body?.message
      if (Array.isArray(detail)) message = detail.join('；')
      else if (detail) message = String(detail)
    } catch { /* keep status message */ }
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  if (!response.body) throw new Error('浏览器不支持流式响应')
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  const dispatch = (block) => {
    let event = 'message'
    const dataLines = []
    block.split(/\r?\n/).forEach((line) => {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    })
    if (!dataLines.length) return
    try {
      onEvent?.({ event, data: JSON.parse(dataLines.join('\n')) })
    } catch { /* ignore malformed event */ }
  }
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let index = buffer.indexOf('\n\n')
      while (index >= 0) {
        dispatch(buffer.slice(0, index))
        buffer = buffer.slice(index + 2)
        index = buffer.indexOf('\n\n')
      }
    }
    if (buffer.trim()) dispatch(buffer)
  } finally {
    reader.releaseLock()
  }
}

// ── Wave 9 变更工单 ──
export const listChangeOrders = (params = {}) => request.get('/netops/change-orders/', { params })
export const getChangeOrderSummary = () => request.get('/netops/change-orders/summary/')
export const createChangeOrder = (data) => request.post('/netops/change-orders/', data)
export const getChangeOrder = (id) => request.get(`/netops/change-orders/${id}/`)
export const updateChangeOrder = (id, data) => request.put(`/netops/change-orders/${id}/`, data)
export const transitionChangeOrder = (id, data) => request.post(`/netops/change-orders/${id}/transition/`, data)
export const deleteChangeOrder = (id) => request.delete(`/netops/change-orders/${id}/`)
export const toggleChangeOrderBookmark = (id) => request.post(`/netops/change-orders/${id}/bookmark/`)
export const listChangeOrderBookmarks = () => request.get('/netops/change-orders/bookmarks/')
export const listChangeOrderTemplates = () => request.get('/netops/change-order-templates/')
export const createChangeOrderTemplate = (data) => request.post('/netops/change-order-templates/', data)
export const deleteChangeOrderTemplate = (id) => request.delete(`/netops/change-order-templates/${id}/`)
export const listChangeOrderAttachments = (id) => request.get(`/netops/change-orders/${id}/attachments/`)
export const uploadChangeOrderAttachment = (id, file) => {
  const form = new FormData()
  form.append('file', file)
  return request.post(`/netops/change-orders/${id}/attachments/`, form)
}
export const downloadChangeOrderAttachment = (id, attachmentId) => request.get(`/netops/change-orders/${id}/attachments/${attachmentId}/`, { responseType: 'blob' })
export const previewChangeOrderAttachment = (id, attachmentId) => request.get(`/netops/change-orders/${id}/attachments/${attachmentId}/preview/`, { responseType: 'blob' })
export const deleteChangeOrderAttachment = (id, attachmentId) => request.delete(`/netops/change-orders/${id}/attachments/${attachmentId}/`)
export const listChangeOrderComments = (id) => request.get(`/netops/change-orders/${id}/comments/`)
export const addChangeOrderComment = (id, data) => request.post(`/netops/change-orders/${id}/comments/`, data)
export const reviewChangeOrderResult = (id, data) => request.post(`/netops/change-orders/${id}/result-review/`, data)
export const getChangeOrderReminders = () => request.get('/netops/change-orders/reminders/')
export const bulkTransitionChangeOrders = (data) => request.post('/netops/change-orders/bulk-transition/', data)
export const exportChangeOrders = (params = {}) => request.get('/netops/change-orders/export/', { params, responseType: 'blob' })

// ── 站内消息 ──
export const listNetopsNotifications = (params = {}) => request.get('/netops/notifications/', { params })
export const getNetopsNotificationSummary = (options = {}) => request.get('/netops/notifications/summary/', options)
export const markNetopsNotificationRead = (id) => request.post(`/netops/notifications/${id}/read/`)
export const markAllNetopsNotificationsRead = () => request.post('/netops/notifications/read-all/')
export const deleteNetopsNotification = (id) => request.delete(`/netops/notifications/${id}/`)
export const clearNetopsNotifications = (scope = 'read') => request.post('/netops/notifications/clear/', { scope })
