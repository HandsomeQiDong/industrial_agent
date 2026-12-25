import test from 'node:test'
import assert from 'node:assert/strict'
import { retiredSalesRoute } from '../src/utils/retiredSalesRoutes.js'

test('旧工作台客户和订单链接跳转到对应正式记录', () => {
  assert.deepEqual(retiredSalesRoute('customers',{selected:'customer-1',keyword:'阀门'}),
    {name:'sales.customers',query:{customer:'customer-1',keyword:'阀门'}})
  assert.deepEqual(retiredSalesRoute('orders',{selected:'order-1',customer:'customer-1'}),
    {name:'sales.orders',query:{order:'order-1',customer:'customer-1'}})
  assert.deepEqual(retiredSalesRoute('tracking'),{name:'sales.tracking'})
})

test('旧链接不触发创建或编辑，异常参数不作为记录标识', () => {
  const result=retiredSalesRoute('orders',{selected:['a','b'],new:'1',create:'1'})
  assert.deepEqual(result,{name:'sales.orders',query:{order:undefined,customer:undefined}})
})
