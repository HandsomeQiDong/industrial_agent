import { ref, watch } from 'vue'

export function usePreference(key, fallback, valid = value => typeof value === typeof fallback) {
  let initial = fallback
  try {
    const saved = JSON.parse(localStorage.getItem('industrial.workspace.' + key))
    if (valid(saved)) initial = saved
  } catch { /* Storage can be disabled or contain an obsolete value. */ }
  const value = ref(initial)
  watch(value, next => {
    try { localStorage.setItem('industrial.workspace.' + key, JSON.stringify(next)) } catch { /* Session-only preference. */ }
  }, { deep: true, flush: 'sync' })
  return value
}
