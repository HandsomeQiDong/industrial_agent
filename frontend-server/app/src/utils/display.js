export const levelColor = { good: 'var(--success)', watch: 'var(--warning)', warn: 'var(--warning)', alarm: 'var(--danger)', unknown: 'var(--plot-muted)' }
export const number = (value, decimals = 2) => Number.isFinite(value) ? value.toFixed(decimals) : '—'

// Preserve server decimal precision; this formatter is display-only (no Number coercion).
export function quantityText(value) {
  if (value === null || value === undefined || value === '') return '—'
  return String(value).replace(/(\.\d*?[1-9])0+$|\.0+$/, '$1')
}
