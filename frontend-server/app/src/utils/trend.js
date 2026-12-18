// 保留原流程画面的线性外推口径：指标取最近 8 个有效读数，退化指数取 12 个。
// 横坐标保留缺测期的间隔，预测从最后一个有效读数开始。
export function project(values, windowSize, bounded = false) {
  const points = values.map((y, x) => ({ x, y })).filter(p => Number.isFinite(p.y)).slice(-windowSize)
  const n = points.length
  if (n < 3) return null
  const meanX = points.reduce((s, p) => s + p.x, 0) / n
  const meanY = points.reduce((s, p) => s + p.y, 0) / n
  const xx = points.reduce((s, p) => s + (p.x - meanX) ** 2, 0)
  const yy = points.reduce((s, p) => s + (p.y - meanY) ** 2, 0)
  const xy = points.reduce((s, p) => s + (p.x - meanX) * (p.y - meanY), 0)
  const slope = xy / xx
  const predict = x => meanY + slope * (x - meanX)
  const se = Math.sqrt(points.reduce((s, p) => s + (p.y - predict(p.x)) ** 2, 0) / (n - 2))
  const anchor = points[n - 1].x
  const clip = value => bounded ? Math.max(0, Math.min(1, value)) : value
  const future = Array.from({ length: 6 }, (_, i) => {
    const x = anchor + i + 1
    const mid = predict(x)
    const spread = 1.96 * se * Math.sqrt(1 + 1/n + (x - meanX) ** 2 / xx)
    return { mid: clip(mid), low: clip(mid - spread), high: clip(mid + spread) }
  })
  return { anchor, slope, r2: yy ? xy ** 2 / (xx * yy) : 0, future }
}

// ratio_dev 的阈值为相对基准偏差，需要换回原始纵轴的单位。
export function thresholdLines(rule = {}, palette) {
  const lines = []
  const add = (name, yAxis, color) => lines.push({ name, yAxis, lineStyle: { color } })
  if (Number.isFinite(rule.baseline)) add('健康基准', rule.baseline, palette.success)
  for (const [key, name, color] of [['warn','关注',palette.warning], ['alarm','报警',palette.danger]]) {
    const value = rule[key]
    if (!Number.isFinite(value)) continue
    if (rule.mode === 'ratio_dev') {
      if (!Number.isFinite(rule.baseline) || !rule.baseline) continue
      const delta = Math.abs(rule.baseline) * value
      add(name, rule.baseline + delta, color)
      add(name, rule.baseline - delta, color)
    } else {
      add(name, value, color)
      if (rule.mode === 'abs') add(name, -value, color)
    }
  }
  return lines
}
