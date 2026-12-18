<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import AppHeader from './AppHeader.vue'
import AppSidebar from './AppSidebar.vue'
import AgentPanel from '../components/agent/AgentPanel.vue'
import { brand } from '../config/platform.js'
import { useWorkspace } from '../stores/workspace.js'
import { canUseAI, currentUser } from '../stores/auth.js'
const route = useRoute()
const workspace = useWorkspace()
const width = computed({ get: () => workspace.agentWidth, set: value => { workspace.agentWidth = value } })
const viewportWidth = ref(window.innerWidth)
// Keep the business pane usable while allowing a wider AI workspace on large screens.
const maxWidth = computed(() => viewportWidth.value <= 1159
  ? Math.min(840, viewportWidth.value)
  : Math.max(360, Math.min(840, viewportWidth.value - (workspace.compactNav ? 64 : 216) - 485)))
const panelWidth = computed(() => Math.min(width.value, maxWidth.value))
const expanded = ref(false)
let ownsFullscreen = false
async function setExpanded(value) {
  expanded.value = value
  if (value && !document.fullscreenElement && document.documentElement.requestFullscreen) {
    try {
      await document.documentElement.requestFullscreen()
      ownsFullscreen = true
      if (!expanded.value) await setExpanded(false)
    } catch { /* 不支持浏览器全屏时，保留独立工作区布局。 */ }
  } else if (!value && ownsFullscreen && document.fullscreenElement) {
    ownsFullscreen = false
    await document.exitFullscreen().catch(() => {})
  }
}
function syncFullscreen() {
  if (ownsFullscreen && !document.fullscreenElement) {
    ownsFullscreen = false
    expanded.value = false
  }
}
function updateViewport() { viewportWidth.value = window.innerWidth }
onMounted(() => {
  document.addEventListener('fullscreenchange', syncFullscreen)
  window.addEventListener('resize', updateViewport)
})
onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', syncFullscreen)
  window.removeEventListener('resize', updateViewport)
  setExpanded(false)
})
watch(() => workspace.agentOpen, open => { if (!open) setExpanded(false) })
const wall = computed(() => route.name === 'overview.screen')
const sample = computed(() => route.meta.view === 'records')
const businessArea = ref(null)
function resize(next) { width.value = Math.max(360, Math.min(next, maxWidth.value)) }
function drag(event) {
  if (event.currentTarget.hasPointerCapture(event.pointerId)) resize(window.innerWidth - event.clientX)
}
watch(() => route.name, () => {
  if (wall.value) setExpanded(false)
  if (businessArea.value) businessArea.value.scrollTop = 0
})
</script>
<template>
  <div class="platform" :class="{wall, 'agent-fullscreen': expanded && !wall && canUseAI}" :style="{'--agent-width':panelWidth+'px'}">
    <div v-if="!wall" v-show="!expanded"><AppHeader /></div>
    <div class="platform-body">
      <AppSidebar v-if="!wall" v-show="!expanded" />
      <main v-show="!expanded || wall" ref="businessArea" class="business-area" :data-layout="route.meta.view === 'boms' || route.meta.view === 'classifications' ? 'master-detail' : ['dashboard', 'screen'].includes(route.meta.view) ? 'analytics' : ['special', 'agent'].includes(route.meta.view) ? 'workspace' : 'list'">
        <div v-if="!wall" class="business-path"><span>{{ route.meta.moduleTitle }}</span><el-tag v-if="sample" size="small" effect="plain">{{ route.meta.view === 'dashboard' ? '含示例数据' : '示例数据预览' }}</el-tag></div>
        <p v-if="currentUser?.role==='viewer'" class="readonly-notice">当前为只读账号，可查看内部业务资料；不能新增、修改、删除或报工。</p>
        <router-view v-slot="{ Component }"><component :is="Component" :key="workspace.revision" /></router-view>
      </main>
      <div v-show="canUseAI && workspace.agentOpen && !expanded && !wall" class="agent-divider" role="separator" aria-orientation="vertical" aria-label="调整 AI 工作区宽度"
        tabindex="0" :aria-valuenow="panelWidth" :aria-valuemin="360" :aria-valuemax="maxWidth" @pointerdown.prevent="$event.currentTarget.setPointerCapture($event.pointerId)" @pointermove="drag"
        @keydown.left.prevent="resize(panelWidth+20)" @keydown.right.prevent="resize(panelWidth-20)"></div>
      <AgentPanel v-if="canUseAI" v-show="workspace.agentOpen && !wall" :expanded="expanded" @update:expanded="setExpanded" />
    </div>
    <footer v-if="!wall && !expanded" class="platform-footer"><span>{{ route.meta.moduleTitle }}</span><span>{{ brand.platform }} V{{ brand.version }}</span></footer>
    <el-dialog :model-value="Boolean(workspace.analysis)" title="智能分析结果" @close="workspace.analysis = ''"><p class="analysis-result">{{ workspace.analysis }}</p></el-dialog>
  </div>
</template>
