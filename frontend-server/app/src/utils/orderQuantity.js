// Measurement unit groups are fixed by the shared base-data catalog (migration 018).
const measuredUnits = new Set(['毫米','厘米','米','平方米','立方米','升','克','千克','吨'])
export function quantityRules(unit) {
  return measuredUnits.has(unit) ? { min: '0.000001', step: '0.000001' } : { min: '1', step: '1' }
}
