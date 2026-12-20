import test from 'node:test'
import assert from 'node:assert/strict'
import {copyProduct, comparison, keySpecs, changeRows, display, attributeRequired, specText, productEditorFields} from '../src/utils/productWorkspace.js'

test('产品卡片按模板展示关键规格、单重和跨分组条件必填项，保留原定义和零值',()=>{
  const fields=[
    {key:'grade',identity:true},
    {key:'unit_weight',type:'number'},
    {key:'depth',type:'number'},
    {key:'detail',required_when:{key:'depth',equals:'0.0'}},
    {key:'drawing',required:true}
  ]
  const values={depth:0,detail:false}
  const {primary,extra}=productEditorFields(fields,values)
  assert.deepEqual(primary.map(f=>f.key),['grade','unit_weight','detail','drawing'])
  assert.deepEqual(extra.map(f=>f.key),['depth'])
  assert.equal(attributeRequired(primary[2],primary,values),true)
  assert.deepEqual(productEditorFields(fields,{depth:1}).extra.map(f=>f.key),['depth','detail'])
  assert.deepEqual(fields[3].required_when,{key:'depth',equals:'0.0'})
  assert.deepEqual(values,{depth:0,detail:false})
  assert.deepEqual(productEditorFields([],{}),{primary:[],extra:[]})
})

const schema=[{key:'diameter',label:'通径',unit:'mm',identity:true,type:'number'},{key:'sealed',label:'密封',type:'boolean',identity:true}]
const product={product_id:'id',product_code:'P1',product_name:'阀门',category_id:'c',unit:'台',version:'6',is_active:true,lifecycle_status:'启用',can_sell:true,can_stock:true,reference_count:5,inventory:{balance:25},boms:[1],orders:[2],manufacturing_processes:['cast'],attribute_schema:schema,attributes:{diameter:0,sealed:false}}
test('copy is an independent draft, without identity, references, stock balances or frozen schema',()=>{
  const next=copyProduct(product)
  assert.equal(next.lifecycle_status,'开发中')
  assert.equal(next.is_active,false)
  for(const k of ['product_code','version','product_id','inventory','boms','orders','reference_count','attribute_schema'])assert(!(k in next))
  for(const k of ['category_id','unit','can_sell','can_stock','attributes','manufacturing_processes'])assert.deepEqual(next[k],product[k])
  next.attributes.diameter=20
  next.manufacturing_processes.push('mill')
  assert.equal(product.attributes.diameter,0)
  assert.equal(product.manufacturing_processes.length,1)
})
test('summary preserves zero, units and explicit negative boolean values',()=>{
  assert.deepEqual(keySpecs(product).map(specText),['0 mm','否'])
  assert.equal(display(null),'—')
  assert.equal(keySpecs({...product,attributes:{diameter:''}}).length,0)
})
test('comparison joins heterogeneous templates by key, flags missing or differing values',()=>{
  const rows=comparison([product,{...product,attributes:{diameter:50},attribute_schema:[schema[0]]}])
  assert.deepEqual(rows.filter(x=>x.different).map(x=>x.values),[['0 mm','50 mm'],['否','—']])
  assert.equal(comparison([product,structuredClone(product)]).some(x=>x.different),false)
})
test('audit translates process codes and compares individual attributes rather than object references',()=>{
  const before_data=structuredClone(product),after_data=structuredClone(product)
  after_data.attributes.sealed=true
  after_data.manufacturing_processes=['mill']
  assert.deepEqual(changeRows({before_data,after_data},c=>c==='mill'?'机加工':'铸造'),[
    {label:'制造工艺',prev:'铸造',next:'机加工'},{label:'密封',prev:'否',next:'是'}])
})
test('conditional requirements use numeric and boolean equality without losing falsy values',()=>{
  const required=(key,equals)=>attributeRequired({required_when:{key,equals}},schema,product.attributes)
  assert(required('diameter','0.000'))
  assert(required('sealed',false))
  assert(!required('sealed','false'))
  assert(!required('missing',0))
})
