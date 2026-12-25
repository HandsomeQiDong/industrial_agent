const legacyFields = [
  ['dn','公称通径 DN','DN'], ['pressure','公称压力','压力'], ['material','材质','材质'],
  ['connection','连接方式','连接'], ['actuator','驱动方式','驱动']
]
export const present = value => value != null && String(value).trim() !== ''
export const quotationDisplayStatus = quote => quote?.converted_at ? '已转单' : quote?.status

export function technicalFields(row) {
  const snapshot = row.product_snapshot
  const values = snapshot?.attributes || {}
  const fields = (snapshot?.attribute_schema || []).filter(f => present(values[f.key]))
    .map(f => ({ key:f.key, label:f.label, unit:f.unit, value:values[f.key] }))
  for (const [key,label,old] of legacyFields) {
    const value = [row[key], row.source_technical_snapshot?.[key], row.legacy_commercial?.[old]].find(present)
    if (present(value) && !fields.some(field => field.key === key)) fields.push({key,label,value})
  }
  return fields
}

export function specText(field) {
  const value = typeof field.value === 'boolean' ? (field.value ? '是' : '否') : field.value
  return String(value) + (field.unit ? ' '+field.unit : '')
}

export async function quotationVersions(number, readPage, signal) {
  const versions = new Map()
  let page = 1
  while (!signal.aborted) {
    const data = await readPage(page)
    if (!Array.isArray(data?.items) || !(data.page_size > 0) || !Number.isSafeInteger(data.total)) {
      throw new Error('报价版本数据不完整')
    }
    for (const row of data.items) {
      if (row.quotation_number === number) versions.set(row.quotation_id,row)
    }
    if (page * data.page_size >= data.total || !data.items.length) break
    page++
  }
  return [...versions.values()].sort((a,b) => b.revision - a.revision)
}
