// 旧链接只携带可安全用于读取的定位参数，不自动触发新增或编辑。
export function retiredSalesRoute(section, query = {}) {
  const value = key => typeof query[key] === 'string' && query[key] ? query[key] : undefined
  if (section === 'customers') return {name:'sales.customers',query:{customer:value('selected'),keyword:value('keyword')}}
  if (section === 'orders') return {name:'sales.orders',query:{order:value('selected'),customer:value('customer')}}
  if (section === 'tracking') return {name:'sales.tracking'}
  return {name:'sales.customers'}
}
