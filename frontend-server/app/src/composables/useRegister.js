import axios from 'axios'
import { ref, watch } from 'vue'
import { useResource } from './useResource.js'

export function useRegister(path, filters, selection = ref(''), options = {}) {
  const page = ref(Number(options.page?.value) || 1)
  const resource = useResource(async (params, signal) => {
    const { data } = await axios.get(path, { params, signal, timeout: 15000 })
    if (!Array.isArray(data?.items) || !Number.isSafeInteger(data.total)) {
      throw new Error('记录列表响应无效，请检查前端代理和后端版本')
    }
    return data
  }, { retainData: options.retainData ?? ((args, previous) => JSON.stringify(args) === JSON.stringify(previous)) })
  function refresh(nextPage = page.value) {
    page.value = nextPage
    if(options.page && Number(options.page.value || 1)!==nextPage)options.page.value=String(nextPage)
    return resource.load({ ...filters(), selected: selection.value || undefined, page: nextPage }).then(()=>{
      const actual=resource.data.value?.page
      if(!resource.loading.value && !resource.error.value && page.value===nextPage && actual && actual!==page.value){
        page.value=actual
        if(options.page)options.page.value=String(actual)
      }
    })
  }
  watch(filters, (_,previous) => refresh(previous?1:page.value), { immediate: true })
  if(options.page)watch(()=>Number(options.page.value)||1,value=>{if(value!==page.value)refresh(value)})
  watch(selection, () => refresh())
  return { ...resource, refresh }
}
