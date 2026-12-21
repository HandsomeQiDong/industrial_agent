import test from 'node:test'
import assert from 'node:assert/strict'
import {calculate,blankLine,addDays} from '../src/utils/quoteDocument.js'

const line={...blankLine(),product_name:'阀体',quantity:'2',unit_price:'120',discount_rate:'15'}
const doc={customer_name:'客户',items:[line],freight_amount:'0'}
test('independent quote rounds only extended amount and then tax, freight is tax inclusive',()=>{
  const a=calculate(doc,true)
  assert.deepEqual([a.net_total,a.tax_total,a.gross_total,a.amount_in_words],['204.00','26.52','230.52','贰佰叁拾元伍角贰分'])
  const b=calculate({...doc,freight_amount:'1.22',items:[{...line,quantity:'100',unit_price:'0.0001',discount_rate:'50',tax_rate:'50'}]})
  assert.equal(b.gross_total,'1.24')
  assert.equal(calculate({...doc,items:[],freight_amount:'100010001.05'}).amount_in_words,'壹亿零壹万零壹元零伍分')
})
test('independent draft and final validation, decimal bounds and dates',()=>{
  assert.equal(calculate({...doc,items:[]}).gross_total,'0.00')
  assert.throws(()=>calculate({...doc,items:[]},true))
  assert.throws(()=>calculate({...doc,items:[blankLine()]},true))
  for(const v of [{quantity:'0'},{quantity:'1.23456'},{unit_price:'-1'},{tax_rate:'100.01'},{discount_rate:'13.001'}])
    assert.throws(()=>calculate({...doc,items:[{...line,...v}]}))
  const weight={...line,quantity:'42.4',unit:'千克',unit_price:'11.50',discount_rate:'',tax_rate:'0'}
  assert.equal(calculate({...doc,items:[weight]},true).gross_total,'487.60')
  assert.equal(addDays('2026-12-21',30),'2027-01-20')
})
