import request from '../request'

export const getNetopsStatus = () => request.get('/netops/status/')

export const listCredentials = (params = {}) => request.get('/netops/credentials/', { params })
export const getCredential = (id) => request.get(`/netops/credentials/${id}/`)
export const createCredential = (data) => request.post('/netops/credentials/', data)
export const updateCredential = (id, data) => request.put(`/netops/credentials/${id}/`, data)
export const deleteCredential = (id) => request.delete(`/netops/credentials/${id}/`)
export const listCredentialDevices = (id) => request.get(`/netops/credentials/${id}/devices/`)

export const listDevices = (params = {}) => request.get('/netops/devices/', { params })
export const getDevice = (id) => request.get(`/netops/devices/${id}/`)
export const createDevice = (data) => request.post('/netops/devices/', data)
export const updateDevice = (id, data) => request.put(`/netops/devices/${id}/`, data)
export const deleteDevice = (id) => request.delete(`/netops/devices/${id}/`)
export const getDeviceSummary = (params = {}) => request.get('/netops/devices/summary/', { params })
export const listDeviceInterfaces = (id, params = {}) => request.get(`/netops/devices/${id}/interfaces/`, { params })
export const getDeviceTags = (id) => request.get(`/netops/devices/${id}/tags/`)
export const setDeviceTags = (id, tagIds) => request.put(`/netops/devices/${id}/tags/`, { tag_ids: tagIds })

export const listTagDefinitions = (params = {}) => request.get('/netops/tags/', { params })
export const listTagCategories = () => request.get('/netops/tags/categories/')

export const listSnapshots = (params = {}) => request.get('/netops/snapshots/', { params })
export const getSnapshot = (id) => request.get(`/netops/snapshots/${id}/`)
export const getSnapshotContent = (id) => request.get(`/netops/snapshots/${id}/content/`)
export const deleteSnapshot = (id) => request.delete(`/netops/snapshots/${id}/`)
export const downloadSnapshot = (id) => request.get(`/netops/snapshots/${id}/download/`, { responseType: 'blob' })

export const listBackupRuns = (params = {}) => request.get('/netops/backup-runs/', { params })
export const getBackupRun = (id) => request.get(`/netops/backup-runs/${id}/`)
export const runBackupNow = (policyId = '') => request.post('/netops/run-now/', policyId ? { policy_id: policyId } : {})

export const listBackupPolicies = (params = {}) => request.get('/netops/backup-policies/', { params })
export const getBackupPolicy = (id) => request.get(`/netops/backup-policies/${id}/`)
export const createBackupPolicy = (data) => request.post('/netops/backup-policies/', data)
export const updateBackupPolicy = (id, data) => request.put(`/netops/backup-policies/${id}/`, data)
export const deleteBackupPolicy = (id) => request.delete(`/netops/backup-policies/${id}/`)
export const previewBackupPolicy = (id, params = {}) => request.get(`/netops/backup-policies/${id}/preview/`, { params })
export const previewBackupDraft = (data, params = {}) => request.post('/netops/backup-policies/preview-draft/', data, { params })
export const runBackupPolicy = (id) => request.post(`/netops/backup-policies/${id}/run/`)