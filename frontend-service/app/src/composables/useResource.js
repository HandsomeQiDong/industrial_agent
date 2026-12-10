import { onScopeDispose, ref, shallowRef } from 'vue'

// 组件卸载或切换阀门时丢弃旧请求，避免较慢的响应覆盖当前选择。
export function useResource(fetcher) {
  const data = shallowRef(null)
  const loading = ref(false)
  const error = ref('')
  let active
  async function load(...args) {
    active?.abort()
    const request = new AbortController()
    active = request
    data.value = null
    error.value = ''
    loading.value = true
    try {
      const result = await fetcher(...args, request.signal)
      if (!request.signal.aborted) data.value = result
    } catch (cause) {
      if (!request.signal.aborted) error.value = cause.message
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }
  onScopeDispose(() => active?.abort())
  return { data, error, loading, load }
}
