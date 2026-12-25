import test from 'node:test'
import assert from 'node:assert/strict'
import { quotationCustomer } from '../src/utils/quotationCustomer.js'
import { printQuotation } from '../src/utils/quotation.js'

const snapshot = { customer_id: 'customer-1', customer_name: '原客户', contact_name: '原联系人', phone: '', email: 'old@example.test', address: '原地址' }
const current = { customer_id: 'customer-1', customer_name: '最新客户', contact_name: '新联系人', phone: '13800000000', email: 'new@example.test', address: '新地址' }

test('existing quotations use current customer details in every quotation state without rewriting snapshots', () => {
  for (const status of ['草稿', '已报价', '已接受', '已拒绝', '已作废', '已修订']) {
    const quote = { customer_id: 'customer-1', status, converted_at: status === '已接受' ? '2026-12-15' : null, customer_snapshot: { ...snapshot }, customer_current: { ...current } }
    const before = structuredClone(quote)
    assert.deepEqual(quotationCustomer(quote), current)
    assert.deepEqual(quote, before)
  }
})

test('intentional clearing of contact fields does not resurrect historical data', () => {
  const cleared = { ...current, phone: '', email: null, contact_name: '' }
  const result = quotationCustomer({ customer_id: 'customer-1', customer_snapshot: { ...snapshot, phone: 'old-phone' }, customer_current: cleared })
  assert.equal(result.phone, '')
  assert.equal(result.email, null)
  assert.equal(result.contact_name, '')
})

test('missing customer or older backend responses fall back to snapshot; a different customer is never mixed in', () => {
  for (const customer_current of [undefined, null, {}, { ...current, customer_id: 'customer-2' }]) {
    assert.deepEqual(quotationCustomer({ customer_id: 'customer-1', customer_snapshot: snapshot, customer_current }), snapshot)
  }
  assert.deepEqual(quotationCustomer(null), {})
})

test('print/PDF uses the same latest customer data and escapes it, retaining quotation terms and totals', t => {
  const previous = globalThis.window
  let html = '', printed = false
  globalThis.window = { open: () => ({ document: { write: text => { html = text }, close() {} }, focus() {}, print() { printed = true } }) }
  t.after(() => { if (previous === undefined) delete globalThis.window; else globalThis.window = previous })
  printQuotation({ customer_id: 'customer-1', customer_snapshot: snapshot, customer_current: { ...current, contact_name: '<新联系人>' },
    items: [], quotation_number: 'QUO-TEST', revision: 1, title: '测试报价', status: '已接受', seller_name: '测试企业', currency: 'CNY',
    net_total: '0.00', tax_total: '0.00', shipping_fee: '100.00', grand_total: '100.00', payment_terms: '原约定账期', delivery_address: '约定交货地址' })
  assert.equal(printed, true)
  for (const value of ['最新客户', '&lt;新联系人&gt;', '13800000000', 'new@example.test', '新地址', '原约定账期', '约定交货地址', '100.00']) assert(html.includes(value), value)
  assert(!html.includes('old@example.test'))
  assert(!html.includes('<新联系人>'))
})

test('quotation print preserves filled snapshot specifications and marks draft documents', t => {
  const previous = globalThis.window
  let html = ''
  globalThis.window = { open: () => ({ document: { write: text => { html = text }, close() {} }, focus() {}, print() {} }) }
  t.after(() => { if (previous === undefined) delete globalThis.window; else globalThis.window = previous })
  printQuotation({status:'草稿', customer_snapshot:snapshot, currency:'CNY', grand_total:'230.52', items:[{
    product:'球阀',quantity:'2',unit:'台',product_snapshot:{attribute_schema:[{key:'material',label:'材质'}],attributes:{material:'WCB'}},
    technical_requirements:'<特定要求>'
  }]})
  assert(html.includes('材质 WCB'))
  assert(html.includes('&lt;特定要求&gt;'))
  assert(html.includes('人民币大写：贰佰叁拾元伍角贰分'))
  assert(html.includes('class="watermark">草稿'))
})
