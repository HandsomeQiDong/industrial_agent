import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

// 将业务筛选和选择反映到地址，供页面、前进/后退及 AI 上下文共享。
export function usePageQuery(key, { record = false, clear = [] } = {}) {
  const route = useRoute()
  const router = useRouter()
  return computed({
    get: () => typeof route.query[key] === 'string' ? route.query[key] : '',
    set(value) {
      const query = { ...route.query, [key]: value || undefined }
      for (const name of clear) delete query[name]
      if (record && value && !route.query[key]) return router.push({ query })
      // 从当前列表进入时回到原历史项，外部直达详情时留在本模块。
      if (record && !value && router.options.history.state?.back === router.resolve({query}).fullPath) {
        return router.back()
      }
      return router.replace({ query })
    }
  })
}
