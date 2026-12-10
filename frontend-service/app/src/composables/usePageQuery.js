import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

// 将业务筛选和选择反映到地址，供页面、前进/后退及 AI 上下文共享。
export function usePageQuery(key) {
  const route = useRoute()
  const router = useRouter()
  return computed({
    get: () => typeof route.query[key] === 'string' ? route.query[key] : '',
    set: value => router.replace({ query: { ...route.query, [key]: value || undefined } })
  })
}
