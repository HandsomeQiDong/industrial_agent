import { onMounted } from 'vue'
import axios from 'axios'
import { useResource } from './useResource.js'

export function usePendingOrders() {
  const resource = useResource(async signal => {
    const { data } = await axios.get('/api/orders/pending-summary', { signal, timeout: 10000 })
    const counts = [data?.total, data?.in_production, data?.overdue]
    if (!counts.every(value => Number.isSafeInteger(value) && value >= 0) || !Array.isArray(data?.distribution)) {
      throw new Error('订单统计响应无效')
    }
    return data
  }, { retainData: true })
  onMounted(() => resource.load())
  return resource
}
