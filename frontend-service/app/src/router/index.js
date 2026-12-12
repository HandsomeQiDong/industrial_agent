import { createRouter, createWebHashHistory } from 'vue-router'
import { pages, brand } from '../config/platform.js'
import { checkSession, currentUser } from '../stores/auth.js'

const views = {
  dashboard: () => import('../views/dashboard/DashboardView.vue'),
  screen: () => import('../views/dashboard/FactoryScreen.vue'),
  records: () => import('../views/operations/RegisterView.vue'),
  salesOrders: () => import('../views/operations/SalesOrders.vue'),
  customers: () => import('../views/operations/CustomerManagement.vue'),
  quotations: () => import('../views/operations/Quotations.vue'),
  boms: () => import('../views/process/ProductBoms.vue'),
  productionPlans: () => import('../views/planning/ProductionPlans.vue'),
  workOrders: () => import('../views/production/WorkOrders.vue'),
  events: () => import('../views/events/EventCenter.vue'),
  special: () => import('../views/equipment/EquipmentWorkspace.vue'),
  agent: () => import('../views/agent/AgentCenter.vue'),
  connections: () => import('../views/system/ServiceStatus.vue'),
  planned: () => import('../views/PlannedView.vue')
}
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { title: '账号登录' } },
    { path: '/', redirect: { name: 'overview.cockpit' } },
    ...pages.map(page => ({ path: page.path, name: page.id, component: views[page.view], meta: page })),
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})
router.beforeEach(async to => {
  if (to.name === 'login') return
  try { await checkSession() } catch { return { name: 'login', query: { redirect: to.fullPath } } }
  if (!currentUser.value) return { name: 'login', query: { redirect: to.fullPath } }
})
router.afterEach(to => { document.title = to.meta.title + ' · ' + brand.platform })
