export const levelColor = { good: 'var(--success)', watch: 'var(--warning)', warn: 'var(--warning)', alarm: 'var(--danger)', unknown: 'var(--plot-muted)' }
export const number = (value, decimals = 2) => Number.isFinite(value) ? value.toFixed(decimals) : '—'
