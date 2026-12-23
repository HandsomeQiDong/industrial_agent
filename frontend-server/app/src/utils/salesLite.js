import { SALES_STAGES } from '../config/salesStages.js'

export function salesLiteWriteHeaders(headers = {}) {
  return { ...headers, 'X-Sales-Lite': '1' }
}

export function quoteActionsFor(status, converted) {
  if (converted) return []
  switch (status) {
    case '草稿': return ['publish']
    case '已报价': return ['accept', 'reject']
    case '已接受': return ['convert']
    default: return []
  }
}

const deliveryFields = ['due_date', 'estimated_delivery_date', 'delivery_address', 'remark']
const directFields = [
  'customer_id', 'owner_name', 'order_date', 'payment_terms', 'shipping_fee',
  'items', 'product_id', 'product', 'product_model', 'quantity', 'unit',
  'line_unit_price', 'discount_percent', 'tax_percent', 'priority', 'price_reason'
]

export function orderEditableFields(sourceQuotationId, status) {
  if (!SALES_STAGES.includes(status)) return []
  if (status !== SALES_STAGES[0]) return ['remark']
  return sourceQuotationId ? [...deliveryFields] : [...deliveryFields, ...directFields]
}

export function orderCanEdit(status, sourceQuotationId) {
  return orderEditableFields(sourceQuotationId, status).length > 0
}
