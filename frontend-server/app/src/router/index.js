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
  quoteDocuments: () => import('../views/operations/QuoteDocuments.vue'),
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
    {
      path: '/sales-lite',
      component: () => import('../views/sales-lite/SalesLiteLayout.vue'),
      meta: { title: '销售工作台', lightSales: true },
      redirect: { name: 'sales-lite.customers' },
      children: [
        { path: 'customers', name: 'sales-lite.customers', meta: { title: '客户关系' },
          component: () => import('../views/sales-lite/SalesLiteCustomers.vue') },
        { path: 'orders', name: 'sales-lite.orders', meta: { title: '销售订单' },
          component: () => import('../views/sales-lite/SalesLiteOrders.vue') },
        { path: 'tracking', name: 'sales-lite.tracking', meta: { title: '订单跟踪' },
          component: () => import('../views/sales-lite/SalesLiteTracking.vue') }
      ]
    },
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
  if(to.name==='sales.quotes'&&to.query.document)return {name:'sales.quote-documents',query:to.query}
  if(currentUser.value.sales_job&&(to.name==='home'||to.meta.id&&!pageAllowed(to.meta)))return {name:'sales.tracking'}
  if(to.name==='home')return {name:pages.some(page=>page.id===preferences.home_page&&pageAllowed(page)&&page.view!=='planned')?preferences.home_page:'overview.cockpit'}
  if(to.meta.id && !pageAllowed(to.meta))return {name:'overview.cockpit'}
})
router.afterEach(to => { document.title = to.meta.title + ' · ' + brand.platform })
