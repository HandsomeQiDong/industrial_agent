import test from 'node:test'
import assert from 'node:assert/strict'
import { orderProgressStages } from '../src/utils/orderProgressStages.js'

test('订单进展按下游在上倒序，唯一高亮对应整体阶段', () => {
  const stages = orderProgressStages(2)
  assert.deepEqual(stages.map(s => s.label), ['已签收','已发运','待发运','生产中','已排产','待排产'])
  assert.deepEqual(stages.filter(s => s.current).map(s => s.label), ['生产中'])
  assert.deepEqual(stages.filter(s => s.future).map(s => s.label), ['已签收','已发运','待发运'])
})

test('首尾阶段各有唯一当前节点，取消、缺失和非法数据不虚构进展', () => {
  assert.equal(orderProgressStages(0).find(s => s.current).label, '待排产')
  assert.equal(orderProgressStages(5).find(s => s.current).label, '已签收')
  for (const phase of [6, -1, null, undefined, '2', 1.5]) assert.deepEqual(orderProgressStages(phase), [])
})
