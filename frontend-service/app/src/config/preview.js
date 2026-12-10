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
export const eventTypes = ['生产报工','工序完成','质量检验','设备异常','物料流转','生产照片采集','订单交付']
export const events = [
  ['14:35',0,'装配二组完成本班报工','SO-001','总装车间'],
  ['13:50',3,'加工中心主轴振动待复核','SO-002','机加车间'],
  ['11:42',2,'阀体壳体耐压试验待复核','SO-001','质量中心'],
  ['10:30',5,'阀体加工工位已登记照片采集事件','SO-003','机加车间'],
  ['09:56',1,'阀板精加工工序完成','SO-002','机加车间'],
  ['09:15',4,'密封圈由原材料库转入装配区','SO-001','原材料库'],
  ['08:40',6,'首批阀体办理发运交接','SO-003','成品库']
].map(([time, type, title, order, source], index) => ({
  id: 'EV-10' + (7-index), time, type: eventTypes[type], title, order, source, exception: type === 3
}))
export const metrics = [
  ['待交付订单',32,'笔'], ['生产中订单',18,'笔'], ['逾期订单',4,'笔'], ['销售金额',128.6,'万元'],
  ['今日生产数量',286,'件'], ['任务完成率',92.4,'%'], ['质量合格率',98.6,'%']
]
export const productionTrend = {
  week: { labels: ['一','二','三','四','五','六','日'], values: [182,214,199,261,241,303,286] },
  month: { labels: ['第1周','第2周','第3周','第4周'], values: [1284,1472,1368,1686] }
}
export const distribution = [{ name:'待排产', value:10 }, { name:'生产中', value:18 }, { name:'待发运', value:4 }]
