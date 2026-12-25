import test from 'node:test'
import assert from 'node:assert/strict'
import { technicalFields, specText, quotationDisplayStatus, quotationVersions } from '../src/utils/documentDetails.js'

test('converted quotations show one converted status without changing their saved status', () => {
  const quote = { status:'已接受', converted_at:'2026-12-23T00:00:00Z' }
  assert.equal(quotationDisplayStatus(quote), '已转单')
  assert.equal(quote.status, '已接受')
  assert.equal(quotationDisplayStatus({status:'已接受',converted_at:null}), '已接受')
  assert.equal(quotationDisplayStatus({status:'草稿'}), '草稿')
})

test('empty attributes do not create a technical details disclosure', () => {
  const attribute_schema = Array.from({length:16}, (_,i)=>({key:'k'+i}))
  assert.deepEqual(technicalFields({product_snapshot:{attribute_schema, attributes:{k0:'  ',k1:null}}}),[])
})

test('historical values supplement the product snapshot without overriding zero or false', () => {
  const fields = technicalFields({
    product_snapshot:{attribute_schema:[{key:'dn',unit:'mm'},{key:'coated'}],attributes:{dn:0,coated:false}},
    dn:20, source_technical_snapshot:{pressure:'PN16'}, legacy_commercial:{连接:'法兰'}
  })
  assert.deepEqual(fields.map(specText), ['0 mm','否','PN16','法兰'])
})

test('quotation history keeps exact numbers across pages, newest first, with no duplicate IDs', async () => {
  const old = {quotation_number:'Q-1',quotation_id:'old',revision:1}
  const pages = [[old,{...old,quotation_number:'Q-10',quotation_id:'other'}],[old,{...old,quotation_id:'new',revision:2}]]
  const versions = await quotationVersions('Q-1',page => ({items:pages[page-1],total:4,page_size:2}),new AbortController().signal)
  assert.deepEqual(versions.map(v=>v.quotation_id),['new','old'])
})

test('cancelled history stops fetching subsequent pages, malformed pages fail visibly', async () => {
  const controller = new AbortController()
  let reads = 0
  await quotationVersions('Q',()=>{
    reads++
    controller.abort()
    return {items:[{quotation_number:'Q'}],page_size:1,total:5}
  },controller.signal)
  assert.equal(reads,1)
  await assert.rejects(quotationVersions('Q',()=>({items:[]}),new AbortController().signal),/报价版本数据不完整/)
})
