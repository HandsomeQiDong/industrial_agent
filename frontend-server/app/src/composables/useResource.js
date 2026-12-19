import { onScopeDispose, ref, shallowRef } from 'vue'

// 组件卸载或切换阀门时丢弃旧请求，避免较慢的响应覆盖当前选择。
export function useResource(fetcher, { retainData = false } = {}) {
  const data = shallowRef(null)
  const loading = ref(false)
  const error = ref('')
  const updatedAt = ref(null)
  let active
  let previousArgs
  async function load(...args) {
    active?.abort()
    const request = new AbortController()
    active = request
    const keep = typeof retainData === 'function' ? retainData(args, previousArgs) : retainData
    previousArgs = args
    if (!keep) { data.value = null; updatedAt.value = null }
    error.value = ''
    loading.value = true
    try {
      const result = await fetcher(...args, request.signal)
      if (!request.signal.aborted) { data.value = result; updatedAt.value = new Date().toISOString() }
    } catch (cause) {
      if (!request.signal.aborted) error.value = cause.response?.data?.error || (cause.response ? '读取失败，请稍后重试' : cause.isAxiosError ? '网络连接失败，请重试' : cause.message || '读取失败，请重试')
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }
  function reset(){active?.abort();data.value=null;loading.value=false;error.value='';updatedAt.value=null;previousArgs=undefined}
  onScopeDispose(() => active?.abort())
  return { data, error, loading, updatedAt, load, reset }
}
