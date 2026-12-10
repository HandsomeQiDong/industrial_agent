// 仅用于显式标注的制造业务界面预览。设备 API 与 DSH 适配器不读取此模块。
export const orders = [
  { id: 'SO-001', product: '法兰球阀', spec: 'DN80 · PN16', qty: 120, progress: 85, due: '06-12', status: '总装', risk: '交付临近', workOrder: 'WO-101' },
  { id: 'SO-002', product: '对夹蝶阀', spec: 'DN150 · PN10', qty: 80, progress: 63, due: '06-14', status: '机加工', risk: '物料待齐', workOrder: 'WO-102' },
  { id: 'SO-003', product: '楔式闸阀', spec: 'DN100 · PN16', qty: 60, progress: 42, due: '06-16', status: '粗加工', risk: '按计划', workOrder: 'WO-103' }
]
export const inspections = [
  { id: 'IQ-001', stage: 'incoming', subject: '阀体铸件', result: '待检', order: 'SO-002' },
  { id: 'PQ-001', stage: 'process', subject: '密封面尺寸', result: '合格', order: 'SO-003' },
  { id: 'FQ-001', stage: 'final', subject: '壳体耐压试验', result: '待复核', order: 'SO-001' }
]
export const productionMetrics = [
  ['今日生产数量',286,'件'], ['任务完成率',92.4,'%'], ['质量合格率',98.6,'%']
]
export const productionTrend = {
  week: { labels: ['一','二','三','四','五','六','日'], values: [182,214,199,261,241,303,286] },
  month: { labels: ['第1周','第2周','第3周','第4周'], values: [1284,1472,1368,1686] }
}
