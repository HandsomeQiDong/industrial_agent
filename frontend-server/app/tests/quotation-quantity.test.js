import test from 'node:test'
import assert from 'node:assert/strict'
import { quantityRules, quantityError } from '../src/utils/orderQuantity.js'
import { quoteAmounts, printQuotation } from '../src/utils/quotation.js'

const item = (quantity, unit_price='11.50', unit='千克') => ({product:'测试阀体',quantity,unit,unit_price,discount_percent:'0',tax_percent:'0'})

test('quotation weights preserve all six existing decimal places and exact cents', () => {
  for (const [quantity,price,total] of [['2.1','11.50','24.15'],['42.4','11.50','487.60'],['0.5','11.50','5.75'],['0.125','80.00','10.00'],['0.000001','5000','0.01']]) {
    assert.equal(quantityError(quantity,'千克'),'')
    assert.deepEqual(quantityRules('千克'),{min:'0.000001',step:'0.000001'})
    assert.equal(quoteAmounts([item(quantity,price)],'0').total,total)
    const restored=JSON.parse(JSON.stringify(item(quantity,price)))
    assert.equal(restored.quantity,quantity)
    assert.equal(quoteAmounts([structuredClone(restored)],'0').total,total)
  }
})

test('unit changes validate original text without rounding it, and integer counts still pass', () => {
  const row=item('2.1')
  row.unit='套'
  assert.match(quantityError(row.quantity,row.unit),/整数.*重新确认/)
  assert.equal(row.quantity,'2.1')
  for(const unit of ['件','套','台'])assert.equal(quantityError('2',unit),'')
  for(const value of ['0','-1','0.0000001','2.1234567','2147483647.000001'])assert.ok(quantityError(value,'千克'))
  assert.equal(quantityError('','千克'),'')
  assert.equal(quantityError('2147483646.123456','千克'),'')
})

test('quotation print keeps the pricing total weight rather than truncating or multiplying sets', () => {
  const original=globalThis.window
  let html=''
  globalThis.window={open:()=>({document:{write:text=>{html=text},close(){}},focus(){},print(){}})}
  try {
    printQuotation({quotation_number:'TEST',revision:1,items:[{...item('42.4'),net_amount:'487.60',tax_amount:'0.00'}],net_total:'487.60',tax_total:'0.00',shipping_fee:'0.00',grand_total:'487.60'})
    assert.match(html,/<td>42\.4 千克<\/td>/)
    assert.match(html,/487\.60/)
  } finally {globalThis.window=original}
})
