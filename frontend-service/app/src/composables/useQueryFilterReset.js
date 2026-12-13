import { computed, toValue } from 'vue'
import { useRoute, useRouter } from 'vue-router'

// Reset a page's filter query in one navigation. Selection and unrelated view
// parameters survive; useRegister observes the changed filters and loads page 1.
export function useQueryFilterReset(filters, defaults = {}) {
  const route = useRoute(), router = useRouter()
  const filtersActive = computed(() => Object.entries(filters).some(([key,value]) =>
    toValue(value) !== (key in defaults ? toValue(defaults[key]) : '')))
  function resetFilters() {
    const query = { ...route.query }
    for (const key of Object.keys(filters)) delete query[key]
    delete query.page
    return router.replace({ query })
  }
  return { filtersActive, resetFilters }
}
