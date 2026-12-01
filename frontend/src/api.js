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
  slots: (doctorId, date, hospitalId) =>
    api.get(`/doctors/${doctorId}/slots`, { params: { date, hospital_id: hospitalId || undefined } }),  
  followups: () => api.get('/appointments/followups'),
  book: (data) => api.post('/appointments', data),
  respond: (id, action) => api.post(`/appointments/${id}/respond`, { action }),
  cancel: (id, reason) => api.post(`/appointments/${id}/cancel`, { reason }),
  soon: () => api.get('/appointments/soon'),
  doctorList: () => api.get('/doctor/appointments'),
  doctorSlots: (date, notice) => api.get('/doctor/slots', { params: { date, notice } }),
  acknowledge: (id) => api.post(`/appointments/${id}/acknowledge`),
  reschedule: (id, note) => api.post(`/appointments/${id}/reschedule`, { note }),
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

export const hospitalAPI = {
  mine: () => api.get('/doctor/hospitals'),
  join: (code) => api.post('/doctor/hospitals/join', { code }),
  createClinic: (data) => api.post('/doctor/hospitals/clinic', data),
  leave: (id) => api.delete(`/doctor/hospitals/${id}`),
    settings: () => api.get('/doctor/settings'),
  saveSettings: (share_location) => api.put('/doctor/settings', { share_location }),
  setListing: (id, listed) => api.put(`/doctor/hospitals/${id}/listing`, { listed }),
}

export const helpdeskAPI = {
  me: () => api.get('/helpdesk/me'),
  setVisible: (value) => api.put('/helpdesk/hospital', { patient_visible: value }),
  doctors: () => api.get('/helpdesk/doctors'),
  respond: (id, action) => api.post(`/helpdesk/doctors/${id}/respond`, { action }),
  where: (id) => api.get(`/helpdesk/doctors/${id}/where`),
    lookup: (email) => api.post('/helpdesk/patients/lookup', { email }),
  patients: () => api.get('/helpdesk/patients'),
  slots: (memberId, date, urgent) =>
    api.get(`/helpdesk/doctors/${memberId}/slots`, { params: { date, urgent: urgent ? 1 : undefined } }),
  book: (data) => api.post('/helpdesk/appointments', data),
  appointments: (date) => api.get('/helpdesk/appointments', { params: { date: date || undefined } }),
  cancel: (id, reason) => api.post(`/helpdesk/appointments/${id}/cancel`, { reason }),
  move: (id, data) => api.post(`/helpdesk/appointments/${id}/move`, data),
  refer: (patient_id, member_id) => api.post('/helpdesk/referrals', { patient_id, member_id }),
  waiting: () => api.get('/helpdesk/waiting'),
  addWaiting: (data) => api.post('/helpdesk/waiting', data),
  closeWaiting: (id, outcome) => api.post(`/helpdesk/waiting/${id}/close`, { outcome }),
  saveDetails: (data) => api.put('/helpdesk/hospital/details', data),
}


export const locationAPI = {
  blocks: () => api.get('/doctor/blocks'),
  saveBlocks: (blocks) => api.put('/doctor/blocks', { blocks }),
  turnOff: () => api.delete('/doctor/blocks'),
  cancelBlock: (data) => api.post('/doctor/blocks/cancel', data),
  hospitals: (params) => api.get('/hospitals', { params }),  
  hospitalDoctors: (id, specialization) =>
    api.get(`/hospitals/${id}/doctors`, { params: { specialization: specialization || undefined } }),
  doctorLocations: (did) => api.get(`/doctors/${did}/locations`),
  alternatives: (did, hospitalId) => api.get(`/doctors/${did}/alternatives`, { params: { hospital_id: hospitalId } }),
}


export const careAPI = {
  invitations: () => api.get('/care/invitations'),
  respondInvitation: (id, action) => api.post(`/care/invitations/${id}/respond`, { action }),
  referrals: () => api.get('/referrals'),
  dismissReferral: (id) => api.post(`/referrals/${id}/dismiss`),
}

export const authAPI = {
  verifyEmail: (token) => api.post('/auth/verify-email', { token }),
  resendVerification: (email) => api.post('/auth/resend-verification', { email }),
  forgot: (email) => api.post('/auth/forgot', { email }),
  reset: (token, password) => api.post('/auth/reset', { token, password }),
  me: () => api.get('/auth/me'),
  updateProfile: (data) => api.put('/profile', data),
  deleteRequest: (password, confirm) => api.post('/profile/delete-request', { password, confirm }),
  changePassword: (current_password, new_password) =>
    api.post('/auth/password', { current_password, new_password }),
}

export const notificationAPI = {
  list: () => api.get('/notifications'),
  read: (id) => api.post(`/notifications/${id}/read`),
  readAll: () => api.post('/notifications/read-all'),
  prefs: () => api.get('/notifications/prefs'),
  setPref: (kind, email) => api.put('/notifications/prefs', { kind, email }),
}

export const aiAPI = {
  status: () => api.get('/ai/status'),
  chat: (message) => api.post('/ai/chat', { message }),
  history: () => api.get('/ai/history'),
  clear: () => api.delete('/ai/history'),
  doctorChat: (pid, data) => api.post(`/doctor/patients/${pid}/ai`, data),
  doctorHistory: (pid) => api.get(`/doctor/patients/${pid}/ai/history`),
  doctorClear: (pid) => api.delete(`/doctor/patients/${pid}/ai/history`),
  consent: () => api.get('/privacy/ai'),
  setConsent: (allow_ai) => api.put('/privacy/ai', { allow_ai }),
}

export const dashboardAPI = {
  patient: () => api.get('/dashboard'),
  doctor: () => api.get('/doctor/dashboard'),
}

export default api