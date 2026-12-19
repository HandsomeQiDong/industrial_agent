import test from 'node:test'
import assert from 'node:assert/strict'
import { quantityRules } from '../src/utils/orderQuantity.js'
import { quoteAmounts } from '../src/utils/quotation.js'

test('measured units accept sub-unit quantities and count units keep whole quantities', () => {
  for (const unit of ['千克','克','吨','米','平方米','立方米','升']) assert.equal(quantityRules(unit).step, '0.000001')
  for (const unit of ['台','件','套','箱','旧单位']) assert.deepEqual(quantityRules(unit), {min:'1',step:'1'})
})
test('decimal quantities calculate exact line amounts before rounding tax', () => {
  const amount = (quantity, unit_price, discount_percent='0', tax_percent='0') => quoteAmounts([{quantity,unit_price,discount_percent,tax_percent}], '0')
  assert.equal(amount('21.2','11.5').total, '243.80')
  assert.equal(amount('0.125','11.5','0','13').total, '1.63')
  assert.equal(amount('0.000001','5000').total, '0.01')
  assert.equal(amount('0.1','0.1').total, '0.01')
  assert.equal(amount('3','12.3456','5.12','13').total, '39.71')
  assert.equal(amount('0.0000001','11.5'), null)
})
