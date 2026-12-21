import { createRouter, createWebHashHistory } from 'vue-router'
import { pages, brand } from '../config/platform.js'
import { checkSession, currentUser, pageAllowed } from '../stores/auth.js'
import { preferences } from '../stores/preferences.js'

const views = {
  organization: () => import('../views/system/OrganizationPage.vue'),
  technicalCost: () => import('../views/operations/TechnicalCostPage.vue'),
  materialDemand: () => import('../views/planning/MaterialDemand.vue'),
  fulfillment: () => import('../views/operations/FulfillmentPage.vue'),
  dashboard: () => import('../views/dashboard/DashboardView.vue'),
  screen: () => import('../views/dashboard/FactoryScreen.vue'),
  records: () => import('../views/operations/RegisterView.vue'),
  purchaseOrders: () => import('../views/procurement/PurchaseWorkspace.vue'),
  orderTracking: () => import('../views/operations/OrderTracking.vue'),
  salesOrders: () => import('../views/operations/SalesOrders.vue'),
  customers: () => import('../views/operations/CustomerManagement.vue'),
  quotations: () => import('../views/operations/Quotations.vue'),
  products: () => import('../views/process/Products.vue'),
  inventory: () => import('../views/inventory/InventoryView.vue'),
  boms: () => import('../views/process/ProductBoms.vue'),
  productionPlans: () => import('../views/planning/ProductionPlans.vue'),
  workOrders: () => import('../views/production/WorkOrders.vue'),
  events: () => import('../views/events/EventCenter.vue'),
  special: () => import('../views/equipment/EquipmentWorkspace.vue'),
  equipmentRegistry: () => import('../views/equipment/AssetView.vue'),
  agent: () => import('../views/agent/AgentCenter.vue'),
  connections: () => import('../views/system/ServiceStatus.vue'),
  users: () => import('../views/system/UserManagement.vue'),
  settings: () => import('../views/system/SystemConfiguration.vue'),
  planned: () => import('../views/PlannedView.vue')
}
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path:'/quotation-receipt',name:'quote.receipt',component:()=>import('../views/QuotationReceipt.vue'),meta:{title:'确认报价'} },
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { title: '账号登录' } },
    { path: '/account/password', name: 'account.password', component: () => import('../views/PasswordChange.vue'), meta: {title:'修改登录密码'} },
    { path: '/', name:'home', component:{render:()=>null} },
    ...Object.entries({raw:'原材料',wip:'半成品',finished:'成品'}).map(([path,category])=>({path:'/inventory/'+path,redirect:{name:'inventory.stock',query:{category}}})),
    { path:'/system/product-categories', name:'system.product-categories', redirect:to=>({
      name:'system.configuration',
      query:{...to.query,tab:'base-data',catalog:'product-categories',classification:to.query.tab==='templates'?'templates':undefined}
    }) },
    ...pages.map(page => ({ path: page.path, name: page.id, component: views[page.view], meta: page })),
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})
router.beforeEach(async to => {
  if (['login','quote.receipt'].includes(to.name)) return
  try { await checkSession() } catch { return { name: 'login', query: { redirect: to.fullPath } } }
  if (!currentUser.value) return { name: 'login', query: { redirect: to.fullPath } }
  if(currentUser.value.must_change_password && to.name!=='account.password')return {name:'account.password'}
  // Historical quote links still obey the legacy API's read permissions.
  if(to.name==='sales.quotes'&&currentUser.value.sales_job!=='planner'&&typeof to.query.quote==='string'&&to.query.quote&&!to.query.create)return true
  if(currentUser.value.sales_job&&(to.name==='home'||to.meta.id&&!pageAllowed(to.meta)))return {name:'sales.tracking'}
  if(to.name==='home')return {name:pages.some(page=>page.id===preferences.home_page&&pageAllowed(page)&&page.view!=='planned')?preferences.home_page:'overview.cockpit'}
  if(to.meta.id && !pageAllowed(to.meta))return {name:'overview.cockpit'}
})
router.afterEach(to => { document.title = to.meta.title + ' · ' + brand.platform })
