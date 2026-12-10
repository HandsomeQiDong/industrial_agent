import { createRouter, createWebHashHistory } from 'vue-router'
import { pages, brand } from '../config/platform.js'

const views = {
  dashboard: () => import('../views/dashboard/DashboardView.vue'),
  screen: () => import('../views/dashboard/FactoryScreen.vue'),
  records: () => import('../views/operations/RegisterView.vue'),
  salesOrders: () => import('../views/operations/SalesOrders.vue'),
  events: () => import('../views/events/EventCenter.vue'),
  special: () => import('../views/equipment/EquipmentWorkspace.vue'),
  agent: () => import('../views/agent/AgentCenter.vue'),
  connections: () => import('../views/system/ServiceStatus.vue'),
  planned: () => import('../views/PlannedView.vue')
}
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: { name: 'overview.cockpit' } },
    ...pages.map(page => ({ path: page.path, name: page.id, component: views[page.view], meta: page })),
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})
router.afterEach(to => { document.title = to.meta.title + ' · ' + brand.platform })
