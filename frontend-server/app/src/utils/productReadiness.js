import { attributeRequired, specs, filled } from './productWorkspace.js'

// 分类管理员可分组引入，只有保存模板、产品应用新版本后才参与该产品档案。
export const fieldSets = [
  ['图纸与技术文件', [
    ['drawing_revision','图纸版本'], ['drawing_status','图纸状态'], ['drawing_source','图纸来源'],
    ['drawing_effective','图纸生效日期','date'], ['drawing_file','图纸文件编号'], ['model_file','三维模型编号'],
    ['agreement_ref','技术协议编号'], ['technical_owner','技术负责人']
  ]],
  ['材料与尺寸', [
    ['material_type','材料类别'], ['alternative_material','替代材料'], ['overall_size','外形尺寸'],
    ['critical_tolerance','关键尺寸与公差'], ['net_weight','理论净重','number','kg'], ['weight_tolerance','重量允许偏差']
  ]],
  ['阀门工况', [
    ['seal_type','密封形式'], ['medium','适用介质'], ['working_temperature','适用温度范围']
  ]],
  ['铸造工艺', [
    ['shrinkage_rate','铸造收缩率','number','%'], ['casting_grade','铸件精度等级'], ['surface_finish','表面处理要求'],
    ['special_requirements','特殊技术要求']
  ]],
  ['生产与工艺', [
    ['route_code','工艺路线编号'], ['route_revision','工艺路线版本'], ['mould_code','模具编号'],
    ['work_instruction','作业指导书编号'], ['production_days','标准生产周期','number','天'],
    ['standard_hours','标准工时','number','h'], ['workshop','默认生产车间']
  ]],
  ['质量与检验', [
    ['inspection_standard','检验标准'], ['inspection_plan','检验方案编号'], ['critical_quality','关键质量特性'],
    ['dimension_check','尺寸检验要求'], ['chemical_check','化学成分要求'], ['mechanical_check','力学性能要求'],
    ['ndt_check','无损检测要求'], ['pressure_check','压力试验要求'], ['certificate','材质证明要求'],
    ['customer_acceptance','特殊验收要求']
  ]],
  ['库存与物流', [
    ['heat_trace','炉号追溯','boolean'], ['serial_trace','序列号管理','boolean'],
    ['safety_stock','安全库存','number'], ['min_stock','最小库存','number'], ['max_stock','最大库存','number'],
    ['packaging','包装方式'], ['package_count','每包装数量','number'], ['unit_conversion','单位换算说明']
  ]]
].map(([name,items])=>({name,fields:items.map(([key,label,type='text',unit])=>({
  key,label,type,required:false,identity:false,searchable:type==='text',...(unit?{unit}:{})
}))}))

export function additions(schema,set) {
  return set.fields.filter(f=>!schema.some(old=>old.key===f.key || old.label===f.label))
}

const groups = new Map([
  ['基础技术参数',['material','material_standard','unit_weight','generic_dimensions','technical_notes']],
  ['阀门参数',['dn','pressure','connection','drive_mode','actuator','body_material']],
  ['铸造参数',['casting_method','blank_weight','machining_allowance','casting_tolerance','heat_treatment']],
  ['其他技术参数',[]],
  ...fieldSets.map(({name,fields})=>[name,fields.map(f=>f.key)])
])
groups.get('图纸与技术文件').unshift('drawing_number')
groups.get('质量与检验').unshift('inspection_requirements')
const byKey = new Map([...groups].flatMap(([name,keys])=>keys.map(key=>[key,name])))
const sectionName = name=>({
  '阀门工况':'阀门参数','铸造工艺':'铸造参数','材料与尺寸':'基础技术参数'
})[name]||name
export const hasValue = value=>filled(value) && (typeof value!=='string'||!!value.trim())

export function productReadiness(row) {
  const schema=row.attribute_schema||[]
  const sections=new Map([...groups.keys()].map(name=>[name,[]]))
  const fields=specs(row).map(field=>{
    const required=attributeRequired(field,schema,row.attributes||{})
    const missing=!hasValue(field.value)
    const entry={...field,required,missing}
    sections.get(sectionName(byKey.get(field.key)||'其他技术参数')).push(entry)
    return entry
  })
  const required=fields.filter(f=>f.missing && f.required).map(f=>f.label)
  const keyMissing=fields.filter(f=>f.missing && !f.required && f.identity).map(f=>f.label)
  const count=fields.filter(f=>!f.missing).length
  const total=fields.length
  let label='未配置参数'
  if (total) {
    if (required.length || keyMissing.length || !count) label='待完善'
    else if (count===total) label='已填齐'
    else label=fields.some(f=>f.required || f.identity)?'关键项已填':'部分已填'
  }
  return {label,count,total,required,keyMissing,
    sections:[...sections].filter(([,items])=>items.length).map(([name,items])=>({name,items})),
    note:[required.length?'必填缺失：'+required.join('、'):'',keyMissing.length?'关键规格缺失：'+keyMissing.join('、'):''].filter(Boolean).join('。')}
}

// 只核对工单绑定的 BOM 快照，避免把后来改动的产品参数当作当时的依据。
export function releaseReview(workOrder,bom) {
  if (!workOrder.bom_id || bom?.bom_id!==workOrder.bom_id) return '未能确认关联 BOM，请人工核对图纸、材料和工艺版本。'
  const lines=[bom.bom_code+' / V'+bom.revision+' · '+bom.status+' · '+(bom.in_effect?'生效中':'不在有效期')]
  const snapshot=bom.product_snapshot
  if (!snapshot?.attribute_schema?.length) lines.push('BOM 缺少技术参数快照，请人工核对。')
  else {
    const report=productReadiness(snapshot)
    lines.push('BOM 产品快照已填 '+report.count+' / '+report.total+' 项。')
    if (report.note) lines.push(report.note)
    if (!report.count&&!report.note) lines.push('尚未填写技术参数，请人工核对。')
  }
  return lines.join(' ')
}
