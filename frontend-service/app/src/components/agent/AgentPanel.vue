<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MarkdownIt from 'markdown-it'
import { ChatDotRound, Plus, Clock, Close, FullScreen, CopyDocument, Paperclip, Position } from '@element-plus/icons-vue'
import { useAgent } from '../../stores/agent.js'
import { businessContext, useWorkspace } from '../../stores/workspace.js'
import { agentAdapter } from '../../agent/adapter.js'
import { applyPageAction } from '../../agent/actions.js'
import { apiEnabled } from '../../api/index.js'
import AskPanel from '../AskPanel.vue'
defineProps({ expanded: Boolean })
const emit = defineEmits(['update:expanded'])
const route = useRoute()
const router = useRouter()
const workspace = useWorkspace()
const agent = useAgent()
const context = computed(() => businessContext(route))
const thread = ref(null)
const composer = ref(null)
const dshUrl = import.meta.env.VITE_DSH_WEB_URL || 'http://127.0.0.1:3080/'
const frameMounted = ref(workspace.agentOpen)
const frameRevision = ref(0)
const panelTitle = ref(null)
let opener
watch(() => workspace.agentOpen, async open => {
  if (open) {
    opener = document.activeElement
    frameMounted.value = true
    await nextTick()
    if (agentAdapter.value) composer.value?.focus()
    else panelTitle.value?.focus()
  } else {
    await nextTick()
    if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
  }
})
const historyOpen = ref(false)
const diagnostic = ref(false)
const md = new MarkdownIt({html:false, breaks:true, linkify:false}).disable(['image'])
const shortcuts = ['生成生产日报','分析订单交付风险','查询生产异常']
watch(() => route.meta.section, () => { diagnostic.value = false })
watch(() => [agent.activeId, agent.current.messages.length], async () => {
  await nextTick()
  if (thread.value) thread.value.scrollTop = thread.value.scrollHeight
})
function send() {
  agent.send(context.value, action => applyPageAction(action, router, workspace))
}
function attach(file) {
  if (file.raw) agent.current.files.push(file.raw)
}
</script>
<template>
  <aside id="agent-panel" class="agent-panel" aria-label="AI 工作区" @keydown.esc="expanded && emit('update:expanded', false)">
    <header class="agent-heading"><el-icon><ChatDotRound /></el-icon><h2 ref="panelTitle" tabindex="-1">AI 工作区</h2>
      <el-button :icon="expanded ? CopyDocument : FullScreen" text circle :aria-label="expanded ? '返回分栏' : '全屏工作区'" :title="expanded ? '返回分栏' : '全屏工作区'" @click="emit('update:expanded', !expanded)" />
      <el-button :icon="Close" text circle aria-label="收起 AI 工作区" @click="workspace.agentOpen = false" /></header>
    <div class="agent-inner" :class="{ 'dsh-workspace': !agentAdapter && !diagnostic }"><div class="agent-scroll">
      <div v-if="!agentAdapter && !diagnostic" class="dsh-controls">
        <a :href="dshUrl" target="_blank" rel="noopener noreferrer" title="在独立标签页完成 DSH 设备配对">设备配对 ↗</a>
        <el-button size="small" @click="frameRevision++">重新加载</el-button>
      </div>
      <p v-if="!agentAdapter && agent.current.draft">可在 DSH 中提问：{{ agent.current.draft }}</p>
      <template v-if="agentAdapter">
      <div class="agent-context"><small>当前业务上下文</small><b>{{ route.meta.moduleTitle }} / {{ route.meta.title }}</b>
        <small v-if="context.order">订单 · {{ context.order }}</small><small v-if="context.workOrder">工单 · {{ context.workOrder }}</small>
        <small v-if="context.device">设备 · {{ context.device }}</small>
        <small v-if="context.filters.keyword || context.filters.category">筛选 · {{ [context.filters.keyword, context.filters.category].filter(Boolean).join(' / ') }}</small>
        <small v-if="route.meta.view === 'dashboard' || route.query.range">图表范围 · {{ context.range === 'month' ? '月' : '周' }}</small>
      </div>
      <div class="agent-actions"><el-button :icon="Plus" size="small" @click="agent.create(); historyOpen = false">新会话</el-button>
        <el-button :icon="Clock" size="small" @click="historyOpen = !historyOpen">历史会话</el-button></div>
      <div v-if="historyOpen" class="history-list"><button v-for="s in agent.sessions" :key="s.id" class="history-row"
        @click="agent.activeId = s.id; historyOpen = false">{{ s.title }}<small>{{ s.messages.length }}</small></button></div>
      </template>
      <template v-if="route.meta.section === 'equipment'"><el-checkbox v-model="diagnostic">设备诊断问答</el-checkbox></template>
      <template v-if="diagnostic">
        <AskPanel v-if="apiEnabled" :key="context.device" :tag="context.device" />
        <el-empty v-else :image-size="56" description="设备诊断接口未启用" />
      </template>
      <template v-else-if="agentAdapter">
        <div ref="thread" class="agent-thread" role="log">
          <article v-for="(m,i) in agent.current.messages" :key="i" class="agent-message" :data-role="m.role">
            <small>{{ m.role }} · {{ m.context?.title || agent.current.title }}</small>
            <div v-html="md.render(m.text)"></div><small v-if="m.files?.length">{{ m.files.join('、') }}</small>
          </article>
        </div>
        <section v-if="!agent.current.messages.length" class="quick-tasks"><h3>快捷任务</h3>
          <button v-for="task in shortcuts" :key="task" @click="agent.current.draft = task">{{ task }}<span>↗</span></button></section>
        <small class="task-state">任务状态 · {{ agent.current.status }}</small>
        <div v-for="(tool,index) in agent.current.tools" :key="index" class="tool-entry">{{ tool.name }} · {{ tool.status }}</div>
        <div v-if="agent.current.approval" class="panel"><p>{{ agent.current.approval.label }}</p>
          <el-button :disabled="!agentAdapter?.approve" @click="agent.decide(true)">批准</el-button>
          <el-button :disabled="!agentAdapter?.approve" @click="agent.decide(false)">拒绝</el-button></div>
      </template>
      </div>
      <iframe v-if="frameMounted && !agentAdapter" v-show="!diagnostic" :key="frameRevision" :src="dshUrl"
        class="dsh-frame" title="DSH 原生 AI 工作区"></iframe>
      <div v-if="agentAdapter && !diagnostic" class="agent-input-area">
        <form class="agent-compose" @submit.prevent="send">
          <el-input ref="composer" v-model="agent.current.draft" type="textarea" :rows="3" resize="none" maxlength="4000"
            placeholder="输入业务需求…" aria-label="业务需求" @keydown.ctrl.enter.prevent="send" />
          <el-tag v-for="(file,index) in agent.current.files" :key="index" closable @close="agent.current.files.splice(index,1)">{{ file.name }}</el-tag>
          <div class="compose-tools"><el-upload action="#" :auto-upload="false" :show-file-list="false" :on-change="attach">
            <el-button :icon="Paperclip" text circle aria-label="选择本地附件" /></el-upload>
            <el-button v-if="agent.runningId === agent.activeId" size="small" @click="agent.stop()">停止任务</el-button>
            <el-button native-type="submit" type="primary" :disabled="!agent.current.draft.trim() || agent.runningId !== null" :icon="Position" size="small">发送</el-button>
          </div>
        </form>
      </div>
    </div>
  </aside>
</template>
