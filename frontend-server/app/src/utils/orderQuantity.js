// These are immutable base-data unit codes (migration 018), not translated display names.
// Sales order storage/model precision is six decimals (migration 031).
const measuredUnits = new Set(['毫米','厘米','米','平方米','立方米','升','克','千克','吨'])
export function quantityRules(unit) {
  return measuredUnits.has(unit) ? { min: '0.000001', step: '0.000001' } : { min: '1', step: '1' }
}

// Do not coerce to Number or round while typing: validate the entered decimal text.
// Empty inputs keep their existing required/blank-row behavior.
export function quantityError(value, unit) {
  const text = String(value ?? '')
  if (!text) return ''
  if (!/^\d+(?:\.\d{1,6})?$/.test(text)) return '数量须为正数，最多支持6位小数，请重新确认数量'
  const [whole, fraction = ''] = text.split('.')
  const scaled = BigInt(whole) * 1000000n + BigInt(fraction.padEnd(6, '0'))
  if (scaled <= 0n || scaled > 2147483647000000n) return '数量须大于0且不超过2147483647，请重新确认数量'
  if (!measuredUnits.has(unit) && /[1-9]/.test(fraction)) return '当前单位仅允许整数，请重新确认数量；原值已保留'
  return ''
}
