import { pageById } from '../config/platform.js'

// 仅接受已注册路由、有限枚举与短文本。调用方传入当前路由和工作台状态。
// 参数经 Vue Router 编码；任何字符串都不会作为脚本或 HTML 执行。
export async function applyPageAction(action, router, workspace) {
  if (!action || typeof action !== 'object') throw new Error('页面操作格式无效')
  const { type, value } = action
  const route = router.currentRoute.value
  const text = (input, limit = 120) => {
    if (typeof input !== 'string' || input.length > limit) throw new Error('参数类型或长度无效')
    return input.trim()
  }
  const update = patch => router.push({ name: route.name, query: { ...route.query, ...patch } })
  switch (type) {
    case 'navigate':
      if (!pageById.has(value)) throw new Error('未注册的页面')
      return router.push({ name: value })
    case 'setFilters':
      if (!['records', 'events'].includes(route.meta.view)) throw new Error('当前页面没有业务表格筛选')
      if (!value || typeof value !== 'object' || Array.isArray(value) ||
          Object.keys(value).some(key => !['keyword', 'category'].includes(key))) throw new Error('筛选字段无效')
      return update(Object.fromEntries(Object.entries(value).map(([key, val]) => [key, text(val)])))
    case 'showOrder':
    case 'showDevice': {
      const id = text(value, 80)
      if (!id) throw new Error('缺少对象编号')
      return type === 'showOrder' ? router.push({ name: 'sales.orders', query: { order: id } })
        : router.push({ name: 'equipment.health', query: { device: id } })
    }
    case 'setRange':
      if (!['dashboard','screen'].includes(route.meta.view)) throw new Error('当前页面没有此图表范围')
      if (!['week', 'month'].includes(value)) throw new Error('时间范围无效')
      return update({ range: value })
    case 'refresh': workspace.revision++; return
    case 'showAnalysis': workspace.analysis = text(value, 8000); return
    case 'openOperation':
      if (value !== 'assetRegistration') throw new Error('不支持的业务窗口')
      await router.push({ name: 'equipment.assets' })
      workspace.operation = value
      return
    default: throw new Error('不支持的页面操作')
  }
}
