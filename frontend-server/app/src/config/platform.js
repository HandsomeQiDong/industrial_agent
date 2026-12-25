import { reactive } from 'vue'
export const brand = reactive({ company: '华钛阀门集团', shortName:'', platform: '智能制造运营平台', version: '1.0', logoUrl:null, logoFailed:false })

// 同一份页面注册表驱动侧栏、搜索、路由与智能体导航白名单。
function section(id, title, icon, entries) {
  return { id, title, icon, pages: entries.map(([key, label, view = 'planned']) => ({
    id: id + '.' + key, path: '/' + id + '/' + key, title: label, section: id, moduleTitle: title, view,
    hidden: id === 'sales' && key === 'quote-documents'
  })) }
}
export const modules = [
  section('overview', '经营总览', 'Grid', [
    ['cockpit', '经营驾驶舱', 'dashboard'],
    ['delivery', '订单交付分析'],
    ['operations', '生产运行总览'],
    ['costs', '工单成本核算', 'technicalCost'],
    ['risks', '经营风险预警'],
    ['screen', '工业智能大屏', 'screen']
  ]),
  section('sales', '销售管理', 'ShoppingCart', [
    ['customers', '客户管理', 'customers'],
    ['quotes', '产品报价', 'quotations'],
    ['quote-documents', '报价单文档', 'quoteDocuments'],
    ['orders', '销售订单', 'salesOrders'],
    ['tracking', '订单跟踪','orderTracking'],
    ['deliveries', '交付管理', 'fulfillment']
  ]),
  section('planning', '计划管理', 'Calendar', [
    ['plans', '生产计划', 'productionPlans'],
    ['work-orders', '生产工单', 'workOrders'],
    ['capacity', '产能分析'],
    ['materials', '物料需求计划', 'materialDemand'],
    ['scheduling', '智能排程']
  ]),
  section('production', '生产管理', 'OfficeBuilding', [
    ['tasks', '生产任务', 'workOrders'],
    ['progress', '生产进度', 'productionPlans'],
    ['transfers', '工序流转'],
    ['reporting', '生产报工', 'workOrders'],
    ['workshops', '车间管理'],
    ['trace', '生产记录及照片追溯']
  ]),
  section('procurement', '采购管理', 'Van', [
    ['suppliers', '供应商管理'],
    ['requests', '采购申请'],
    ['orders', '采购订单', 'purchaseOrders'],
    ['arrivals', '到货管理']
  ]),
  section('inventory', '库存管理', 'Box', [
    ['stock', '库存查询', 'inventory'],
    ['movements', '出入库管理', 'inventory'],
    ['moves', '货架移位', 'inventory'],
    ['counts', '库存盘点', 'inventory'],
    ['items', '物料档案', 'inventory'],
    ['racks', '货架管理', 'inventory'],
    ['batches', '批次档案', 'inventory'],
    ['ledger', '库存流水', 'inventory'],
    ['alerts', '库存预警'],
    ['trace', '批次追溯', 'inventory']
  ]),
  section('quality', '质量管理', 'CircleCheck', [
    ['incoming', '来料检验', 'records'],
    ['process', '过程检验', 'records'],
    ['final', '成品检验', 'fulfillment'],
    ['defects', '不合格品管理', 'fulfillment'],
    ['trace', '质量追溯', 'fulfillment'],
    ['statistics', '质量统计分析']
  ]),
  section('process', '工艺管理', 'Connection', [
    ['products', '产品管理', 'products'],
    ['bom', '产品 BOM', 'boms'],
    ['routes', '工艺路线', 'technicalCost'],
    ['steps', '工序管理'],
    ['drawings', '产品图纸', 'technicalCost'],
    ['instructions', '作业指导书', 'technicalCost']
  ]),
  section('equipment', '设备管理', 'Monitor', [
    ['assets', '设备台账', 'equipmentRegistry'],
    ['monitor', '设备状态监测'],
    ['health', '设备健康诊断', 'special'],
    ['alarms', '设备报警', 'special'],
    ['trends', '历史趋势', 'special'],
    ['maintenance', '维修保养'],
    ['plant', '工艺装置监测', 'special']
  ]),
  section('events', '生产事件中心', 'Bell', [
    ['feed', '事件列表', 'events'],
    ['timeline', '事件时间轴', 'events']
  ]),
  section('algorithms', '工业算法', 'Cpu', [
    ['catalog', '算法管理'],
    ['training', '模型训练', 'special'],
    ['evaluation', '模型评估'],
    ['inference', '在线推理', 'special'],
    ['monitoring', '模型运行监控']
  ]),
  section('agent', 'AI 工作区', 'ChatDotRound', [
    ['chat', '智能对话', 'agent'],
    ['history', '历史会话', 'agent'],
    ['tasks', '智能体任务', 'agent'],
    ['patrol', 'AI 巡检', 'special'],
    ['reports', '智能分析报告'],
    ['automation', '自动化任务'],
    ['tools', '工具调用记录', 'agent'],
    ['knowledge', '企业知识库']
  ]),
  section('system', '系统管理', 'Setting', [
    ['organization', '组织架构', 'organization'],
    ['users', '用户管理', 'users'],
    ['roles', '角色管理'],
    ['permissions', '权限管理'],
    ['configuration', '系统配置', 'settings'],
    ['connections', '服务连接状态', 'connections']
  ])
]
export const pages = modules.flatMap(group => group.pages)
export const pageById = new Map(pages.map(page => [page.id, page]))

// 一级模块的展示分组与路由定义集中在同一注册表文件。
export const navigationGroups = [
  ['工作空间', ['overview','agent']],
  ['生产经营', ['sales','planning','production','quality','events']],
  ['资源与能力', ['procurement','inventory','process','equipment','algorithms']],
  ['系统管理', ['system']]
].map(([label, ids]) => ({ label, items: ids.map(id => modules.find(group => group.id === id)) }))
