import axios from 'axios'
import { ref, watch } from 'vue'
import { useResource } from './useResource.js'

export function useRegister(path, filters, selection = ref(''), options = {}) {
  const page = ref(1)
  const resource = useResource(async (params, signal) => {
    const { data } = await axios.get(path, { params, signal, timeout: 15000 })
    if (!Array.isArray(data?.items) || !Number.isSafeInteger(data.total)) {
      throw new Error('记录列表响应无效，请检查前端代理和后端版本')
    }
    return data
  }, { retainData: options.retainData ?? ((args, previous) => JSON.stringify(args) === JSON.stringify(previous)) })
  function refresh(nextPage = page.value) {
    page.value = nextPage
    return resource.load({ ...filters(), selected: selection.value || undefined, page: nextPage })
  }
  watch(filters, () => refresh(1), { immediate: true })
  watch(selection, () => refresh())
  return { ...resource, refresh }
}
