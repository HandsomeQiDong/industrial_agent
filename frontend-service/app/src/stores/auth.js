import { ref } from 'vue'
import axios from 'axios'

export const currentUser = ref(null)
let checked = false
let csrf = ''

function accept(data) {
  currentUser.value = { username: data.username }
  csrf = data.csrf_token
  checked = true
}
export async function checkSession() {
  if (checked) return
  try {
    accept((await axios.get('/api/auth/me')).data)
  } catch (error) {
    if (error.response?.status !== 401) throw error
    checked = true
  }
}
export async function login(username, password) {
  accept((await axios.post('/api/auth/login', { username, password })).data)
}
export async function logout() {
  await axios.post('/api/auth/logout')
  currentUser.value = null
  csrf = ''
  checked = true
}
axios.interceptors.request.use(config => {
  const url = config.url || ''
  if (csrf && url.startsWith('/api/') && !['get', 'head', 'options'].includes(config.method)) {
    config.headers['X-CSRF-Token'] = csrf
  }
  return config
})
axios.interceptors.response.use(response => response, error => {
  if (error.response?.status === 401 && !error.config?.url?.startsWith('/api/auth/')) {
    currentUser.value = null
    csrf = ''
    checked = false
    const path = location.hash.slice(1)
    location.hash = '/login?redirect=' + encodeURIComponent(path.startsWith('/') ? path : '/')
  }
  return Promise.reject(error)
})
