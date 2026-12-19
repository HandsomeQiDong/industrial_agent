export const hasValue = value => value !== null && value !== undefined && String(value).trim() !== ''
export function customerAddress(customer) {
  const detail=String(customer.address ?? '').trim()
  const regions=[customer.country,customer.province,customer.city].filter(hasValue).map(value=>String(value).trim())
  const unique=[...new Set(regions)]
  return [...unique.filter(value=>!detail.includes(value) && !unique.some(other=>other!==value && other.includes(value))),detail].filter(Boolean).join(' ')
}
export function websiteHref(value) {
  if(!hasValue(value))return ''
  const raw=String(value).trim()
  try {
    const url=new URL(/^[a-z][a-z\d+.-]*:/i.test(raw)?raw:raw.startsWith('//')?'https:'+raw:'https://'+raw)
    return ['http:','https:'].includes(url.protocol) && !url.username && !url.password ? url.href : ''
  } catch{return ''}
}
export function contactHref(kind,value) {
  if(!hasValue(value))return ''
  const text=String(value).trim()
  if(kind==='phone')return /^[+\d()\s.-]+$/.test(text)?'tel:'+text.replace(/[()\s.-]/g,''):''
  return /^[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+$/.test(text)?'mailto:'+encodeURIComponent(text):''
}
export function openCustomerFromRow(event,selection='') {
  return !selection.trim() && !event.defaultPrevented && !event.target?.closest('button,a,input,textarea,select,[role="button"],[role="menuitem"],[role="checkbox"],[role="combobox"],.row-actions')
}
