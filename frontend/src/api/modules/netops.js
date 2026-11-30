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