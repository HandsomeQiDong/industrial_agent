import { computed, ref } from 'vue'
import axios from 'axios'
export const baseData = ref([]), baseDataError = ref('')
let pending, loadedAt = 0
export async function loadBaseData(force = false) {
  if (pending) return pending
  if (!force && loadedAt && Date.now() - loadedAt < 60000) return baseData.value
  pending = axios.get('/api/base-data', {timeout:10000}).then(({data}) => {
    if (!Array.isArray(data.items)) throw Error('基础数据格式无效')
    baseData.value = data.items; loadedAt = Date.now(); baseDataError.value = ''
    return data.items
  }).catch(cause => { baseDataError.value = cause.response?.data?.error || '基础数据读取失败，请重试'; throw cause })
    .finally(() => { pending = null })
  return pending
}
export const currencies = computed(() => baseData.value.filter(i => i.category === 'currency'))
export const units = computed(() => baseData.value.filter(i => i.category === 'unit'))
export function defaultCode(category) { return baseData.value.find(i => i.category === category && i.is_default && i.is_active)?.code || '' }
export function currencyLabel(code) { const row = currencies.value.find(i => i.code === code); return row ? row.code + ' ' + row.name : code }
// Group exact decimal strings without converting business amounts to floating point.
export function formatAmount(value) {
  if (value === null || value === undefined || value === '') return '—'
  const text = String(value)
  if (!/^\d+(?:\.\d{1,2})?$/.test(text)) return '—'
  const [whole, fraction = ''] = text.split('.')
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + '.' + fraction.padEnd(2, '0')
}

// Presentation only: keep the existing decimal formatting and calculation rules.
export function currencySymbol(code) {
  if(!code)return ''
  try { return new Intl.NumberFormat('zh-CN',{style:'currency',currency:code,currencyDisplay:'narrowSymbol'}).formatToParts(0).find(part=>part.type==='currency')?.value || code }
  catch { return code }
}
