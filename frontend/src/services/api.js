import axios from 'axios'

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.PROD ? '' : 'http://127.0.0.1:8000')
).replace(/\/+$/, '')

const TOKEN_STORAGE_KEY = 'trauma_link_access_token'
const USER_STORAGE_KEY = 'trauma_link_user'

export function getStoredToken() {
  try {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredAuth(token, user) {
  try {
    if (token) {
      sessionStorage.setItem(TOKEN_STORAGE_KEY, token)
    }
    if (user) {
      sessionStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user))
    }
  } catch {
    // Ignore storage quota errors
  }
}

export function getStoredUser() {
  try {
    const raw = sessionStorage.getItem(USER_STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function clearStoredAuth() {
  try {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    sessionStorage.removeItem(USER_STORAGE_KEY)
  } catch {
    // Ignore storage errors
  }
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
})

// Attach JWT Bearer token automatically when present
apiClient.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Surface expired-session event cleanly on 401
let unauthorizedHandler = null
export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn
}

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && unauthorizedHandler) {
      unauthorizedHandler()
    }
    return Promise.reject(error)
  }
)

export function extractErrorMessage(err, fallback = 'Request failed. Please try again.') {
  if (!err) return fallback
  if (err.code === 'ECONNABORTED') return 'Request timed out. The backend did not respond in time.'
  if (!err.response) return `Cannot reach backend at ${API_BASE_URL}. Confirm FastAPI is running.`
  const detail = err.response.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((d) => `${d.loc?.slice(1).join('.') || 'field'}: ${d.msg}`).join('; ')
  }
  return fallback
}

// ---------------------------------------------------------------------------
// API functions matching the exact FastAPI v1.1.0 endpoints
// ---------------------------------------------------------------------------

export const traumaApi = {
  // System
  getHealth: () => apiClient.get('/health').then((r) => r.data),
  getEvaluation: () => apiClient.get('/evaluation').then((r) => r.data),

  // Auth
  login: async (username, password) => {
    const form = new URLSearchParams()
    form.append('username', username)
    form.append('password', password)
    const { data } = await apiClient.post('/auth/token', form, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    })
    return data
  },
  getMe: () => apiClient.get('/auth/me').then((r) => r.data),

  // Hospitals & Freshness
  listHospitals: (city) =>
    apiClient.get('/hospitals', { params: city ? { city } : undefined }).then((r) => r.data),
  getHospital: (id) => apiClient.get(`/hospitals/${id}`).then((r) => r.data),
  getFreshness: (hospitalId) => apiClient.get(`/freshness/${hospitalId}`).then((r) => r.data),

  // Incidents
  listIncidents: () => apiClient.get('/incidents').then((r) => r.data),
  getIncident: (id) => apiClient.get(`/incidents/${id}`).then((r) => r.data),
  createIncident: (payload) => apiClient.post('/incidents', payload).then((r) => r.data),
  updateIncidentStatus: (id, payload) =>
    apiClient.patch(`/incidents/${id}/status`, payload).then((r) => r.data),
  getIncidentTimeline: (id) => apiClient.get(`/incidents/${id}/timeline`).then((r) => r.data),

  // Recommendations
  recommend: (payload) => apiClient.post('/recommend', payload).then((r) => r.data),

  // Staff Check-Ins
  submitCheckIn: (payload) => apiClient.post('/checkins', payload).then((r) => r.data),
  listCheckIns: (hospitalId) =>
    apiClient
      .get('/checkins', { params: hospitalId ? { hospital_id: hospitalId } : undefined })
      .then((r) => r.data),
}
