import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { preferences, preferenceOwner } from './preferences.js'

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
  const narrow = ref(window.innerWidth < 1000)
  window.addEventListener('resize',()=>{narrow.value=window.innerWidth<1000})
  const compactNav = computed({get:()=>preferences.compact_nav??narrow.value,set:value=>{preferences.compact_nav=value}})
  const agentWidth = computed({get:()=>preferences.agent_width,set:value=>{preferences.agent_width=value}})
  const navExpanded = computed({get:()=>preferences.nav_expanded,set:value=>{preferences.nav_expanded=value}})
  watch(preferenceOwner,()=>{agentOpen.value=false})
  watch(narrow,value=>{if(value)agentOpen.value=false})
  const revision = ref(0)
  const analysis = ref('')
  const operation = ref('')
  const dark = computed(()=>preferences.theme==='dark')
  const theme = value => {preferences.theme=value?'dark':'light'}
  return { agentOpen, compactNav, agentWidth, navExpanded, dark, theme, revision, analysis, operation }
})
