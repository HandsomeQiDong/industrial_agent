import { quotationCustomer } from './quotationCustomer.js'
import { technicalFields, specText } from './documentDetails.js'
import { words } from './quoteDocument.js'

function scaled(value, digits) {
  const text = String(value ?? '')
  if (!new RegExp('^\\d+(?:\\.\\d{1,' + digits + '})?$').test(text)) throw new Error('金额格式无效')
  const [whole, fraction = ''] = text.split('.')
  return BigInt(whole) * 10n ** BigInt(digits) + BigInt(fraction.padEnd(digits, '0'))
}
const rounded = (value, divisor) => (value + divisor / 2n) / divisor
const money = cents => (cents / 100n).toString() + '.' + (cents % 100n).toString().padStart(2, '0')
export function quoteAmounts(items, shipping) {
  try {
    const rows = items.map(item => {
      const quantity = scaled(item.quantity, 6)
      if (quantity <= 0n) throw new Error('数量无效')
      const discount = scaled(item.discount_percent, 2)
      const rate = scaled(item.tax_percent, 2)
      if (discount > 10000n || rate > 10000n) throw new Error('百分比无效')
      const price = rounded(scaled(item.unit_price, 4) * (10000n - discount), 10000n)
      const net = rounded(quantity * price, 100000000n)
      return { net, tax: rounded(net * rate, 10000n) }
    })
    const net = rows.reduce((sum, row) => sum + row.net, 0n)
    const tax = rows.reduce((sum, row) => sum + row.tax, 0n)
    return { rows: rows.map(row => ({ net: money(row.net), tax: money(row.tax) })),
      net: money(net), tax: money(tax), total: money(net + tax + scaled(shipping, 2)) }
  } catch { return null }
}

export function printQuotation(quote) {
  const popup = window.open('', '_blank')
  if (!popup) throw new Error('请允许浏览器打开报价打印窗口')
  const e = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  const customer = quotationCustomer(quote)
  const amountWords = (quote.currency || 'CNY') === 'CNY' && /^\d+(?:\.\d{1,2})?$/.test(String(quote.grand_total ?? ''))
    ? words(scaled(quote.grand_total, 2)) : ''
  const watermark = quote.status === '草稿' ? '草稿' : quote.status === '已作废' ? '已作废' : ''
  popup.document.write(`<!doctype html><html lang="zh-CN"><head><title>${e(quote.quotation_number)}-V${quote.revision}</title>
    <style>body{font:14px Arial,"Microsoft YaHei",sans-serif;color:#182230;margin:32px}h1{text-align:center}table{width:100%;border-collapse:collapse;margin:20px 0}td,th{border:1px solid #bbb;padding:8px;text-align:left}p,td{white-space:pre-wrap;overflow-wrap:anywhere}small{display:block}thead{display:table-header-group}.watermark{position:fixed;top:40%;left:30%;font-size:76px;color:rgba(140,140,140,.16);transform:rotate(-30deg);pointer-events:none}@page{size:A4 landscape;margin:12mm}</style></head><body>
    ${watermark ? `<div class="watermark">${e(watermark)}</div>` : ''}
    <h1>${e(quote.seller_name)} · 报价单</h1><p>${e(quote.quotation_number)} / V${quote.revision}　${e(quote.title)}　状态：${e(quote.status)}</p>
    <p>客户：${e(customer.customer_name)}　联系人：${e(customer.contact_name)}　电话：${e(customer.phone)}　邮箱：${e(customer.email)}</p>
    <p>客户地址：${e(customer.address)}<br>报价日期：${e(quote.quote_date)}　有效期至：${e(quote.valid_until)}　计划交付：${e(quote.delivery_date)}</p>
    <table><thead><tr><th>产品 / 技术规格</th><th>数量</th><th>未税单价（${e(quote.currency || 'CNY')}）</th><th>折扣%</th><th>未税金额</th><th>税率%</th><th>税额</th></tr></thead><tbody>
    ${quote.items.map(i => `<tr><td>${e(i.product)} ${e(i.product_model)}<small>${e(technicalFields(i).map(f => f.label+' '+specText(f)).join(' / '))}</small><small>${e(i.technical_requirements)}</small></td><td>${e(i.quantity)} ${e(i.unit)}</td><td>${e(i.unit_price)}</td><td>${e(i.discount_percent)}</td><td>${e(i.net_amount)}</td><td>${e(i.tax_percent)}</td><td>${e(i.tax_amount)}</td></tr>`).join('')}
    </tbody></table><p>未税金额：${e(quote.net_total)}　税额：${e(quote.tax_total)}　运费（含税）：${e(quote.shipping_fee)}　含税总额：${e(quote.grand_total)} ${e(quote.currency || 'CNY')}</p>
    ${amountWords ? `<p>人民币大写：${e(amountWords)}</p>` : ''}
    <p>付款条件：${e(quote.payment_terms)}<br>交货地点：${e(quote.delivery_address)}<br>销售负责人：${e(quote.owner_name)}<br>备注：${e(quote.remark)}</p>
    </body></html>`)
  popup.document.close()
  popup.focus()
  popup.print()
}
