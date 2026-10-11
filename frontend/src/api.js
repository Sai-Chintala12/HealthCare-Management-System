import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api',
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

api.interceptors.response.use(
  (res) => res,
  (error) => {
    const isLogin = error.config?.url?.includes('/auth/login')
    if (error.response?.status === 401 && !isLogin) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

export const getErrorMessage = (error) =>
  error.response?.data?.error ||
  (error.request ? 'Cannot reach the server. Is the backend running?' : error.message) ||
  'Something went wrong'


  export const patientAPI = {
  searchDoctors: (q = '', specialization = '') => api.get('/doctors/search', { params: { q, specialization } }),
  sendRequest: (data) => api.post('/care-requests', data),
  getRequests: () => api.get('/care-requests'),
  getMyDoctors: () => api.get('/my-doctors'),
  removeRelationship: (id) => api.delete(`/care-relationships/${id}`),
}

export const doctorAPI = {
  getRequests: () => api.get('/doctor/requests'),
  respond: (id, action) => api.patch(`/doctor/requests/${id}`, { action }), // 'accept' | 'reject'
  getPatients: () => api.get('/doctor/patients'),
  getPatient: (id) => api.get(`/doctor/patients/${id}`),
  removeRelationship: (id) => api.delete(`/care-relationships/${id}`),
}

export const healthAPI = {
  sugar: (days) => api.get('/health/sugar', { params: { days } }),
  logSugar: (data) => api.post('/health/sugar', data),
  deleteSugar: (id) => api.delete(`/health/sugar/${id}`),
  doctorSugar: (pid, days) => api.get(`/doctor/patients/${pid}/health/sugar`, { params: { days } }),
  getDevices: () => api.get('/devices'),
  connectDemo: () => api.post('/devices/demo'),
  disconnect: (id) => api.delete(`/devices/${id}`),
  latest: () => api.get('/health/latest'),
  series: (metric, days) => api.get('/health/series', { params: { metric, days } }),
  doctorLatest: (pid) => api.get(`/doctor/patients/${pid}/health/latest`),
  doctorSeries: (pid, metric, days) =>
    api.get(`/doctor/patients/${pid}/health/series`, { params: { metric, days } }),
}

export const documentAPI = {
  list: () => api.get('/documents'),
  upload: (formData) => api.post('/documents', formData),
  file: (id) => api.get(`/documents/${id}/file`, { responseType: 'blob' }),
  remove: (id) => api.delete(`/documents/${id}`),
  doctorList: (pid) => api.get(`/doctor/patients/${pid}/documents`),
  doctorUpload: (pid, formData) => api.post(`/doctor/patients/${pid}/documents`, formData),
  doctorFile: (pid, id) => api.get(`/doctor/patients/${pid}/documents/${id}/file`, { responseType: 'blob' }),
  addNote: (pid, id, note) => api.post(`/doctor/patients/${pid}/documents/${id}/notes`, { note }),
  share: (id, doctorIds) => api.put(`/documents/${id}/shares`, { doctor_ids: doctorIds }),
}

export const recordAPI = {
  get: () => api.get('/record'),
  addEntry: (data) => api.post('/record/entries', data),
  deleteEntry: (id) => api.delete(`/record/entries/${id}`),
  addEpisode: (title) => api.post('/record/episodes', { title }),
  pdf: () => api.get('/record/pdf', { responseType: 'blob' }),
  doctorRecord: (pid) => api.get(`/doctor/patients/${pid}/record`),
  addVisit: (pid, data) => api.post(`/doctor/patients/${pid}/visits`, data),
  addAddendum: (visitId, text) => api.post(`/doctor/visits/${visitId}/addenda`, { text }),
  resolveEpisode: (id) => api.post(`/doctor/episodes/${id}/resolve`),
  formerPatients: () => api.get('/doctor/former-patients'),
  editVisit: (id, data) => api.put(`/doctor/visits/${id}`, data),
}

export const privacyAPI = {
  doctors: () => api.get('/privacy/doctors'),
  setPermissions: (id, data) => api.put(`/privacy/doctors/${id}`, data),
  log: () => api.get('/privacy/log'),
  alerts: () => api.get('/privacy/alerts'),
  doctorAccess: (pid) => api.get(`/doctor/patients/${pid}/access`),
  emergency: (pid, reason) => api.post(`/doctor/patients/${pid}/emergency`, { reason }),
}

export const historyAPI = {
  requests: () => api.get('/history/requests'),
  shareable: () => api.get('/history/shareable'),
  approve: (id, data) => api.post(`/history/requests/${id}/approve`, data),
  decline: (id) => api.post(`/history/requests/${id}/decline`),
  grants: () => api.get('/history/grants'),
  share: (data) => api.post('/history/grants', data),
  revoke: (id) => api.delete(`/history/grants/${id}`),
  doctorView: (pid) => api.get(`/doctor/patients/${pid}/history`),
  doctorRequest: (pid, message) => api.post(`/doctor/patients/${pid}/history-requests`, { message }),
  doctorFile: (pid, id) => api.get(`/doctor/patients/${pid}/shared/documents/${id}/file`, { responseType: 'blob' }),
}

export const appointmentAPI = {
  list: () => api.get('/appointments'),
  slots: (doctorId, date) => api.get(`/doctors/${doctorId}/slots`, { params: { date } }),
  followups: () => api.get('/appointments/followups'),
  book: (data) => api.post('/appointments', data),
  respond: (id, action) => api.post(`/appointments/${id}/respond`, { action }),
  cancel: (id, reason) => api.post(`/appointments/${id}/cancel`, { reason }),
  soon: () => api.get('/appointments/soon'),
  doctorList: () => api.get('/doctor/appointments'),
  doctorSlots: (date) => api.get('/doctor/slots', { params: { date } }),
  doctorBook: (data) => api.post('/doctor/appointments', data),
  approve: (id) => api.post(`/doctor/appointments/${id}/approve`),
  decline: (id, note) => api.post(`/doctor/appointments/${id}/decline`, { note }),
  propose: (id, data) => api.post(`/doctor/appointments/${id}/propose`, data),
  complete: (id) => api.post(`/doctor/appointments/${id}/complete`),
  schedule: () => api.get('/doctor/schedule'),
  saveSchedule: (days) => api.put('/doctor/schedule', { days }),
  addTimeOff: (data) => api.post('/doctor/time-off', data),
  removeTimeOff: (id) => api.delete(`/doctor/time-off/${id}`),
}

export default api