import test from 'node:test'
import assert from 'node:assert/strict'
import { productReadiness,fieldSets,additions,releaseReview } from '../src/utils/productReadiness.js'

const schema=[
  {key:'material',label:'材料牌号',identity:true},
  {key:'casting_method',label:'铸造方式',required:true},
  {key:'machining_allowance',label:'加工余量',type:'number'},
  {key:'heat_trace',label:'炉号追溯',type:'boolean'},
  {key:'inspection_requirements',label:'检测要求',required_when:{key:'heat_trace',equals:true}},
  {key:'custom',label:'自定义参数'}
]
const report=attributes=>productReadiness({attribute_schema:schema,attributes})
test('the same fields remain in their groups when values are missing or populated',()=>{
  const blank=report({}), partial=report({material:'WCB',machining_allowance:0,heat_trace:false})
  const order=r=>r.sections.map(group=>[group.name,...group.items.map(f=>f.key)])
  assert.deepEqual(order(blank),order(partial))
  assert.equal(blank.total,6)
  assert.equal(blank.count,0)
  assert.equal(partial.count,3)
  assert.equal(partial.sections.flatMap(s=>s.items).length,6)
  assert.deepEqual(blank.keyMissing,['材料牌号'])
  assert.deepEqual(blank.required,['铸造方式'])
  assert.equal(blank.label,'待完善')
})
test('conditionally required and identity fields have distinct messages',()=>{
  const a=report({heat_trace:true,casting_method:'  '})
  assert.deepEqual(a.required,['铸造方式','检测要求'])
  assert.deepEqual(a.keyMissing,['材料牌号'])
  const b=report({heat_trace:false,casting_method:'砂型',material:'WCB'})
  assert.equal(b.label,'关键项已填')
  assert.equal(b.note,'')
  assert.equal(productReadiness({}).label,'未配置参数')
  const optional={attribute_schema:schema.slice(2,4),attributes:{heat_trace:false}}
  assert.equal(productReadiness(optional).label,'部分已填')
  assert.equal(productReadiness({...optional,attributes:{heat_trace:false,machining_allowance:0}}).label,'已填齐')
})
test('template field sets use distinct stable keys and skip duplicate names and keys',()=>{
  const fields=fieldSets.flatMap(s=>s.fields)
  assert.equal(new Set(fields.map(f=>f.key)).size,fields.length)
  assert(fields.every(f=>/^[a-z][a-z0-9_]{0,49}$/.test(f.key)&&!f.required))
  const set=fieldSets[0]
  assert.equal(additions(set.fields,set).length,0)
  assert.equal(additions([{key:set.fields[0].key},{label:set.fields[1].label}],set).length,set.fields.length-2)
})
test('work order release checks only the associated BOM snapshot and explicitly reports missing evidence',()=>{
  const order={bom_id:'b1'}
  const bom={bom_id:'b1',bom_code:'B',revision:2,status:'已启用',in_effect:false,product_snapshot:{attribute_schema:schema,attributes:{heat_trace:true}}}
  assert.match(releaseReview(order,bom),/B \/ V2.*不在有效期.*检测要求.*材料牌号/)
  assert.match(releaseReview(order,{...bom,product_snapshot:null}),/缺少技术参数快照/)
  assert.match(releaseReview(order,{...bom,bom_id:'b2'}),/未能确认/)
  assert.match(releaseReview(order),/人工核对/)
})
