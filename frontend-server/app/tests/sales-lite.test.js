import test from 'node:test'
import assert from 'node:assert/strict'
import { salesLiteWriteHeaders, quoteActionsFor, orderCanEdit, orderEditableFields } from '../src/utils/salesLite.js'
import { SALES_STAGES } from '../src/config/salesStages.js'

test('light writes preserve existing CSRF and number headers without mutating ERP config', () => {
  const headers = { 'X-CSRF-Token': 'test', 'X-Number-Reservation': 'reserved' }
  assert.deepEqual(salesLiteWriteHeaders(headers), { ...headers, 'X-Sales-Lite': '1' })
  assert.equal(headers['X-Sales-Lite'], undefined)
  assert.equal(salesLiteWriteHeaders()['X-Sales-Lite'], '1')
})

test('only allow actions for current quotation state', () => {
  assert.deepEqual(quoteActionsFor('草稿', false), ['publish'])
  assert.deepEqual(quoteActionsFor('已报价', false), ['accept', 'reject'])
  assert.deepEqual(quoteActionsFor('已接受', false), ['convert'])
  assert.deepEqual(quoteActionsFor('已接受', true), [])
  assert.deepEqual(quoteActionsFor('已拒绝', false), [])
})

test('quote orders lock commercial terms and planning leaves remarks only', () => {
  const quoted = orderEditableFields('Q1', '待排产')
  assert.deepEqual(quoted.sort(), ['due_date', 'estimated_delivery_date', 'delivery_address', 'remark'].sort())
  const direct = orderEditableFields(null, '待排产')
  for (const key of ['quantity', 'line_unit_price', 'payment_terms', 'shipping_fee', 'product_id']) assert.ok(direct.includes(key))
  assert.ok(!direct.includes('status'))
  for (const source of ['Q1', null]) {
    for (const stage of SALES_STAGES.slice(1)) {
      assert.deepEqual(orderEditableFields(source, stage), ['remark'])
      assert.ok(orderCanEdit(stage, source))
    }
    assert.equal(orderCanEdit('未知', source), false)
  }
})

test('light writes use transactional endpoints and leave the shared client unchanged', async () => {
  const { default: axios } = await import('axios')
  const api = await import('../src/api/salesLite.js')
  const adapter = async config => ({ data: config, status: 200, headers: {}, config })
  const config = { adapter, headers: { 'X-Number-Reservation': 'reservation' } }
  for (const [write, method, path] of [
    [api.createLightCustomer, 'post', 'customers'], [api.updateLightCustomer, 'put', 'customers'],
    [api.createLightQuote, 'post', 'quotations'], [api.updateLightQuote, 'put', 'quotations'],
    [api.lightQuoteAction, 'patch', 'quotations'], [api.createLightOrder, 'post', 'sales-orders'],
    [api.updateLightOrder, 'put', 'sales-orders'], [api.addLightFollowup, 'post', 'sales-flow']
  ]) {
    const { data } = await write({}, config)
    assert.equal(data.method, method)
    assert.equal(data.url, '/api/' + path)
    assert.equal(data.headers.get('X-Sales-Lite'), '1')
    assert.equal(data.headers.get('X-Number-Reservation'), 'reservation')
    if (path === 'sales-flow') assert.deepEqual(JSON.parse(data.data), { op: 'follow' })
  }
  const normal = await axios.post('/api/sales-orders', {}, config)
  assert.equal(normal.data.headers.has('X-Sales-Lite'), false)
})
