import { defineStore } from 'pinia'
import { ref } from 'vue'

// 业务选择与筛选写入路由查询，使刷新、浏览器后退和智能体读取同一份上下文。
export function businessContext(route) {
  const text = key => typeof route.query[key] === 'string' ? route.query[key] : ''
  return { module: route.meta.section, page: route.name, title: route.meta.title,
    order: text('order'), device: text('device'), workOrder: text('workOrder'),
    filters: { keyword: text('keyword'), category: text('category') },
    range: text('range') || (['screen','dashboard'].includes(route.meta.view) ? 'week' : null) }
}

export const useWorkspace = defineStore('workspace', () => {
  const agentOpen = ref(false)
  const compactNav = ref(window.innerWidth < 1000)
  const revision = ref(0)
  const analysis = ref('')
  const operation = ref('')
  const dark = ref(false)
  try { dark.value = localStorage.getItem('valve_rul_theme') === 'dark' } catch { /* 浏览器存储不可用 */ }
  const theme = value => {
    dark.value = value
    document.documentElement.classList.toggle('dark', value)
    try { localStorage.setItem('valve_rul_theme', value ? 'dark' : 'light') } catch { /* 仅在本页生效 */ }
  }
  theme(dark.value)
  return { agentOpen, compactNav, dark, theme, revision, analysis, operation }
})
