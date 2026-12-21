<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MarkdownIt from 'markdown-it'
import { Plus, Clock, Close, FullScreen, CopyDocument, Paperclip, Position, Setting } from '@element-plus/icons-vue'
import { useAgent } from '../../stores/agent.js'
import { businessContext, useWorkspace } from '../../stores/workspace.js'
import { agentAdapter } from '../../agent/adapter.js'
import { applyPageAction } from '../../agent/actions.js'
import { apiEnabled } from '../../api/index.js'
import AskPanel from '../AskPanel.vue'
import { activeDshUrl as dshUrl, activeDshError, desiredDsh, dshConnection, dshAddressPending, applyDshAddress } from '../../stores/dshConnection.js'
defineProps({ expanded: Boolean })
const emit = defineEmits(['update:expanded'])
const route = useRoute()
const router = useRouter()
const workspace = useWorkspace()
const agent = useAgent()
const context = computed(() => businessContext(route))
const thread = ref(null)
const composer = ref(null)
const frameMounted = ref(workspace.agentOpen && !agentAdapter.value)
const frameRevision = ref(0)
const frame = ref(null)
const frameFailed = ref(false)
const checkedUrl=ref(''),confirmedUrl=ref(''),frameReason=ref('')
watch(dshUrl,()=>{checkedUrl.value='';confirmedUrl.value='';frameFailed.value=false;frameReason.value=''})
function confirmSession(){
  confirmedUrl.value=dshUrl.value
  reloadFrame()
}
const checking = ref(false)
const panel = ref(null)
const settingsOpen = ref(false)
let opener
watch(() => workspace.agentOpen, async open => {
  if (open) {
    opener = document.activeElement
    if (!agentAdapter.value) frameMounted.value = true
    await nextTick()
    if (agentAdapter.value) composer.value?.focus()
    else if (!diagnostic.value && !frameFailed.value) frame.value?.focus()
    else panel.value?.focus()
  } else {
    settingsOpen.value = false
    await nextTick()
    if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
  }
})
watch(agentAdapter, adapter => {
  if (!adapter && workspace.agentOpen) frameMounted.value = true
})
watch([()=>workspace.agentOpen,frameMounted,dshUrl,frameRevision,agentAdapter,activeDshError],([open,mounted,url,,adapter,invalid],_,cleanup)=>{
  checking.value=false
  if(!open||!mounted||!url||adapter||invalid)return
  if(checkedUrl.value===url&&frame.value)return
  checking.value=true
  frameReason.value=''
  const controller=new AbortController()
  let stale=false
  const timer=setTimeout(()=>{if(!stale){frameFailed.value=true;checking.value=false;controller.abort()}},8000)
  cleanup(()=>{stale=true;clearTimeout(timer);controller.abort()})
  // Browsers can fire iframe load for network error pages as well.
  const sameOrigin=new URL(url,location.href).origin===location.origin
  window.fetch(url,{mode:sameOrigin?'same-origin':'no-cors',credentials:'same-origin',cache:'no-store',referrerPolicy:'no-referrer',signal:controller.signal})
    .then(response=>{
      if(stale)return
      const policy=response.headers.get('content-security-policy')||''
      if(response.status===401||response.redirected)frameReason.value='请先在当前浏览器单独打开 DSH 并完成登录。'
      else if(/frame-ancestors\s+'none'/i.test(policy)||response.headers.get('x-frame-options')?.toUpperCase()==='DENY')frameReason.value='DSH 禁止嵌入此页面，请单独打开并检查登录状态。'
      else if(response.type==='opaque'&&confirmedUrl.value!==url)frameReason.value='地址可访问，浏览器无法核实跨域登录状态。请先单独打开 DSH，完成登录后再加载。'
      else if(response.type==='opaque'||response.ok)checkedUrl.value=url
      else frameReason.value='DSH 返回错误（HTTP '+response.status+'），请检查服务地址。'
      frameFailed.value=!!frameReason.value
    })
    .catch(()=>{if(!stale)frameFailed.value=true}).finally(()=>{clearTimeout(timer);if(!stale)checking.value=false})
},{immediate:true})
function reloadFrame() {
  settingsOpen.value = false
  frameFailed.value = false
  checkedUrl.value=''
  frameRevision.value++
}
function applyAddress(){applyDshAddress();settingsOpen.value=false;frameFailed.value=false}
const historyOpen = ref(false)
const diagnostic = ref(false)
const md = new MarkdownIt({html:false, breaks:true, linkify:false}).disable(['image'])
const shortcuts = ['生成生产日报','分析订单交付风险','查询生产异常']
watch(() => route.meta.section, () => { diagnostic.value = false; settingsOpen.value = false })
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
  <aside id="agent-panel" ref="panel" class="agent-panel" aria-label="AI 工作区" tabindex="-1" @keydown.esc="expanded && emit('update:expanded', false)">
    <div class="agent-tools" role="toolbar" aria-label="AI 工作区控件" aria-orientation="vertical">
      <button type="button" :aria-label="expanded ? '返回分栏' : '全屏工作区'" :title="expanded ? '返回分栏' : '全屏工作区'" @click="emit('update:expanded', !expanded)">
        <el-icon aria-hidden="true"><component :is="expanded ? CopyDocument : FullScreen" /></el-icon>
      </button>
      <el-popover v-model:visible="settingsOpen" title="工作区设置" trigger="click" placement="left-start" :hide-after="0" :width="260" popper-class="agent-settings">
        <template #reference><button type="button" aria-label="AI 工作区设置" title="AI 工作区设置" :aria-expanded="settingsOpen"><el-icon aria-hidden="true"><Setting /></el-icon></button></template>
        <template v-if="!agentAdapter">
          <a v-if="dshUrl" :href="dshUrl" target="_blank" rel="noopener noreferrer">设备配对 / 在 DSH 中登录</a>
          <p>认证和会话由 DSH 原生界面管理。</p>
          <p v-if="dshConnection.error">{{dshConnection.error}}</p>
          <p v-if="dshAddressPending">服务地址已更新，应用后将重新载入 DSH，可能中断当前操作。</p>
          <el-button v-if="dshAddressPending" :disabled="Boolean(desiredDsh.error)" size="small" @click="applyAddress">应用新地址</el-button>
          <p><router-link :to="{name:'system.configuration',query:{tab:'services'}}" @click="settingsOpen=false">设置 DSH 服务地址</router-link></p>
          <el-button size="small" @click="reloadFrame">重新加载 DSH</el-button>
          <div v-if="agent.current.draft" class="agent-settings-draft"><small>业务提问草稿</small><p>{{ agent.current.draft }}</p></div>
        </template>
        <el-checkbox v-if="route.meta.section === 'equipment'" v-model="diagnostic">设备诊断问答</el-checkbox>
        <p v-if="agentAdapter && route.meta.section !== 'equipment'">当前使用已配置的智能体适配器。</p>
      </el-popover>
      <button type="button" aria-label="收起 AI 工作区" title="收起 AI 工作区" @click="workspace.agentOpen = false"><el-icon aria-hidden="true"><Close /></el-icon></button>
    </div>
    <div class="agent-inner" :class="{ 'dsh-workspace': !agentAdapter && !diagnostic }"><div v-show="agentAdapter || diagnostic" class="agent-scroll">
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
      <!-- Keep the browsing context mounted across closing, routing, resizing and fullscreen changes. -->
      <p v-if="!dshConnection.ready && !agentAdapter" role="status">正在读取 DSH 入口配置…</p>
      <section v-if="activeDshError && !agentAdapter" class="dsh-error" role="alert"><p>{{activeDshError}}</p><router-link :to="{name:'system.configuration',query:{tab:'services'}}">设置 DSH 服务地址</router-link></section>
      <p v-if="checking" role="status">正在检查 DSH 连接…</p>
      <div v-if="frameMounted && dshConnection.ready && dshUrl && !activeDshError && !agentAdapter && !diagnostic && !checking && !frameFailed" class="dsh-help">
        <small>若嵌入被拒绝，请单独登录 DSH 并核对框架策略</small>
        <el-button link type="primary" @click="reloadFrame">重新检查</el-button>
        <a :href="dshUrl" target="_blank" rel="noopener noreferrer">单独打开</a>
      </div>
      <iframe v-if="checkedUrl===dshUrl && frameMounted && dshConnection.ready && dshUrl && !activeDshError" v-show="!agentAdapter && !diagnostic && !frameFailed && !checking" ref="frame" :key="frameRevision" :src="dshUrl"
        class="dsh-frame" title="DSH 原生 AI 工作区" @error="frameFailed = true"></iframe>
      <section v-if="frameFailed && !checking && !agentAdapter && !diagnostic" class="dsh-error" role="alert">
        <h2>无法载入 DSH 工作区</h2><p>{{frameReason||(desiredDsh.loopback?'当前地址指向你的电脑，请在系统配置中核对服务器地址。':'连接失败或超时，请检查服务地址与网络，或打开原生页面完成配对。')}}</p>
        <router-link :to="{name:'system.configuration',query:{tab:'services'}}">核对服务地址</router-link>
        <a :href="dshUrl" target="_blank" rel="noopener noreferrer">去 DSH 登录 / 单独打开</a>
        <el-button @click="confirmSession">已登录，重新检查并加载</el-button>
      </section>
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
