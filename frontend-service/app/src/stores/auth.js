import { computed, ref } from 'vue'
import axios from 'axios'

export const currentUser = ref(null)
export const roleNames = {admin:'系统管理员',operator:'业务操作员',viewer:'只读用户'}
export const isAdmin = computed(() => currentUser.value?.role === 'admin')
export const canWrite = computed(() => ['admin','operator'].includes(currentUser.value?.role) && !currentUser.value?.must_change_password)
export const canUseAI = computed(() => isAdmin.value && !currentUser.value?.must_change_password)
export function pageAllowed(page) {
  if (!currentUser.value) return false
  if (page.section === 'system' && page.id !== 'system.connections') return isAdmin.value
  if (page.section === 'agent' || page.view === 'special') return canUseAI.value
  return true
}
let checked = false
let csrf = ''

function accept(data) {
  currentUser.value = {user_id:data.user_id,username:data.username,display_name:data.display_name,role:data.role,must_change_password:Boolean(data.must_change_password)}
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
export function clearSession() { currentUser.value=null;csrf='';checked=true }
export function attachSessionHeaders(config) {
  const url=config.url||''
  const combined=config.baseURL&&!/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(url)?config.baseURL.replace(/\/$/,'')+'/'+url.replace(/^\//,''):url
  const target=new URL(combined,location.origin)
  if(csrf&&target.origin===location.origin&&target.pathname.startsWith('/api/')&&!['get','head','options'].includes((config.method||'get').toLowerCase())){config.headers ||= {};config.headers['X-CSRF-Token']=csrf}
  return config
}
axios.interceptors.request.use(attachSessionHeaders)
axios.interceptors.response.use(response => response, error => {
  if (error.response?.data?.code === 'PASSWORD_CHANGE_REQUIRED') {
    if(currentUser.value)currentUser.value.must_change_password=true
    location.hash='/account/password'
  }
  if (error.response?.status === 401 && !error.config?.url?.startsWith('/api/auth/')) {
    currentUser.value = null
    csrf = ''
    checked = false
    const path = location.hash.slice(1)
    location.hash = '/login?redirect=' + encodeURIComponent(path.startsWith('/') ? path : '/')
  }
  return Promise.reject(error)
})
