const actions = {
  '已报价':'已生成报价',
  '已发送报价':'已发送报价',
  '客户已接受':'已接受报价',
  '人工代录已接受':'已接受报价',
  '生成订单':'已生成订单'
}

// 后端事件按发生顺序倒序返回；只保留每类最近一次真实记录。
export function quotationProgress(events, quote) {
  const seen = new Set()
  const milestones = []
  for (const event of events || []) {
    const label = actions[event.action]
    if (!label || seen.has(label)) continue
    seen.add(label)
    milestones.push({ ...event, label })
  }
  // 拒绝、作废或修订时不能将旧的成功节点描述为当前状态。
  const status = quote?.status
  const currentLabel = quote?.converted_at ? '已生成订单'
    : status === '已接受' ? '已接受报价'
    : status === '已报价' ? milestones.find(e => ['已发送报价','已生成报价'].includes(e.label))?.label
    : undefined
  return milestones.map(event => ({ ...event, current: event.label === currentLabel }))
}
