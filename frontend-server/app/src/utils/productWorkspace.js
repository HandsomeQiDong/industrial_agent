export const uses = {can_sell:'销售',can_purchase:'采购',can_manufacture:'制造',can_stock:'库存'}
export const deliveryStates = ['毛坯','粗加工','精加工','装配成品']
export const supplyModes = ['自制','外购','委外','外购/自制','仅存量']
export const fields = {product_name:'产品名称',product_code:'产品编号',product_model:'规格型号',category_path:'产品分类',product_type:'产品类型',unit:'基本单位',
  manufacturing_processes:'制造工艺',delivery_state:'交付状态',supply_mode:'供应方式',lifecycle_status:'生命周期',stock_category:'库存类别',
  ...uses,technical_requirements:'标准技术说明',remark:'备注',template_revision:'属性模板版本'}
export const filled = v => v != null && v !== ''
export function display(v) {
  if (!filled(v)) return '—'
  if (typeof v==='boolean') return v?'是':'否'
  if (Array.isArray(v)) return v.map(display).join('、') || '—'
  return String(v)
}
export const purposes = row => Object.keys(uses).filter(k=>row[k]).map(k=>uses[k])
export function specs(row) {
  return (row.attribute_schema || []).map(f=>({...f,value:row.attributes?.[f.key]}))
}
export const keySpecs = row => specs(row).filter(f=>f.identity && filled(f.value))
export const specText = f => display(f.value)+(filled(f.value)&&f.unit?' '+f.unit:'')
export function comparison(rows) {
  const fixed=['product_model','category_path','unit','product_type','manufacturing_processes','delivery_state','supply_mode','lifecycle_status','technical_requirements']
  const entries=fixed.map(key=>({key,label:fields[key],values:rows.map(r=>display(r[key]))}))
  const attrs=new Map()
  rows.forEach(r=>specs(r).forEach(f=>attrs.set(f.key,f)))
  for(const f of attrs.values()){
    const values=rows.map(r=>{const item=specs(r).find(v=>v.key===f.key);return item?specText(item):'—'})
    if(values.some(v=>v!=='—')) entries.push({key:'attr:'+f.key,label:f.label,values})
  }
  return entries.map(entry=>({...entry,different:new Set(entry.values).size>1}))
}
export function changeRows(entry,processName) {
  const a=entry.before_data||{},b=entry.after_data||{}
  const result=[]
  function append(label,prev,next){
    if(prev!==next)result.push({label,prev,next})
  }
  for(const [key,label] of Object.entries(fields)){
    const value=row=>display(key==='manufacturing_processes'?row[key]?.map(processName):row[key])
    append(label,value(a),value(b))
  }
  if(!a.category_path&&!b.category_path)append('产品分类',display(a.category),display(b.category))
  const schema=new Map([...(a.attribute_schema||[]),...(b.attribute_schema||[])].map(f=>[f.key,f]))
  for(const key of new Set([...Object.keys(a.attributes||{}),...Object.keys(b.attributes||{})])){
    const f=schema.get(key)
    append(f?.label||key,specText({...f,value:a.attributes?.[key]}),specText({...f,value:b.attributes?.[key]}))
  }
  return result
}
export function copyProduct(source) {
  const allowed=['product_name','product_model','category_id','product_type','unit','attributes','manufacturing_processes','delivery_state','supply_mode','technical_requirements','stock_category','remark',...Object.keys(uses)]
  return JSON.parse(JSON.stringify({...Object.fromEntries(allowed.map(k=>[k,source[k]])),lifecycle_status:'开发中',is_active:false,template_signature:'latest'}))
}

function decimal(value){const parts=String(value??'').match(/^(-?)(\d+)(?:\.(\d+))?$/);if(!parts)return null;const fraction=(parts[3]||'').replace(/0+$/,'');const text=BigInt(parts[2]).toString()+(fraction?'.'+fraction:'');return (parts[1]&&text!=='0'?'-':'')+text}
// Resolve conditional requirements before splitting the template across two grids.
export function productEditorFields(schema, values) {
  const primary = [], extra = []
  for (const field of schema) {
    const required = attributeRequired(field, schema, values)
    const group = required || field.identity || field.key === 'unit_weight' ? primary : extra
    group.push(field.required_when ? {...field, required, required_when: undefined} : field)
  }
  return {primary, extra}
}

export function attributeRequired(f,schema,values){
 if(f.required)return true
 if(!f.required_when)return false
 const value=values[f.required_when.key],expected=f.required_when.equals
 if(value==null||value==='')return false
 const other=schema.find(field=>field.key===f.required_when.key)
 return other?.type==='number'?decimal(value)!==null&&decimal(value)===decimal(expected):other?.type==='boolean'?value===expected:String(value)===String(expected)
}
