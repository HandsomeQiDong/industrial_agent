import test from 'node:test'
import assert from 'node:assert/strict'
import { SALES_STAGES } from '../src/config/salesStages.js'

test('six shared fulfillment stages followed by cancellation', () => {
  assert.deepEqual(SALES_STAGES, ['待排产','已排产','生产中','待发运','已发运','已签收','已取消'])
})
