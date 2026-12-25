import test from 'node:test'
import assert from 'node:assert/strict'
import { quotationProgress } from '../src/utils/quotationProgress.js'

test('关键进展只来自明确的真实事件，最新一次转单为唯一当前节点', () => {
  const events = [
    {action:'生成订单'}, {action:'人工代录已接受'}, {action:'已发送报价'},
    {action:'链接已复制'}, {action:'生成确认链接'}, {action:'已报价'}
  ]
  const result = quotationProgress(events, {status:'已接受',converted_at:'2026-12-23'})
  assert.deepEqual(result.map(e=>e.label), ['已生成订单','已接受报价','已发送报价','已生成报价'])
  assert.deepEqual(result.filter(e=>e.current).map(e=>e.label), ['已生成订单'])
})

test('复制链接不能证明发送，缺少真实事件时不虚构节点或当前状态', () => {
  const result=quotationProgress([{action:'链接已复制'},{action:'已报价'}], {status:'已接受'})
  assert.deepEqual(result.map(e=>e.label), ['已生成报价'])
  assert.equal(result.some(e=>e.current), false)
  assert.deepEqual(quotationProgress([{action:'已报价'}], {status:'已拒绝'}).map(e=>e.current), [false])
})

test('重复发送只展示最近的事件，已报价以最近发送节点为当前', () => {
  const result=quotationProgress([{action:'已发送报价',actor:'新'},{action:'已发送报价',actor:'旧'},{action:'已报价'}], {status:'已报价'})
  assert.equal(result[0].actor, '新')
  assert.deepEqual(result.filter(e=>e.current).map(e=>e.label), ['已发送报价'])
})
