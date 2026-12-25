import { SALES_STAGES } from '../config/salesStages.js'

// phase 是后端对未取消订单行计算的整体阶段；6 表示整单取消。
export function orderProgressStages(phase) {
  if (!Number.isInteger(phase) || phase < 0 || phase > 5) return []
  return SALES_STAGES.slice(0, 6).map((label, index) => ({
    label,
    current: index === phase,
    future: index > phase
  })).reverse()
}
