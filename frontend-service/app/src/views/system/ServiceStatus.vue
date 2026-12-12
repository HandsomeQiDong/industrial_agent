<script setup>
import { canUseAI } from '../../stores/auth.js'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { ArrowDown, ArrowRight, ChatDotRound, CircleCheck, Coin, Connection, Cpu, DataLine, Monitor, Refresh, WarningFilled } from '@element-plus/icons-vue'
import { apiEnabled } from '../../api/index.js'
import { agentAdapter } from '../../agent/adapter.js'
import { useWorkspace } from '../../stores/workspace.js'

const workspace = useWorkspace()
const checking = ref(false)
const result = ref(null)
const checkedAt = ref(null)
const duration = ref(null)
const expanded = ref('')
const endpoint = '/api/orders/pending-summary'
let request

const dshAddress = computed(() => {
  try {
    const url = new URL(import.meta.env.VITE_DSH_WEB_URL || 'http://127.0.0.1:3080/', window.location.href)
    return ['http:', 'https:'].includes(url.protocol) ? url.origin + url.pathname : '入口地址待检查'
  } catch { return '入口地址待检查' }
})
const summary = computed(() => {
  if (checking.value) return { title: '正在检查业务读取链路', description: '通过现有订单统计接口，验证后端响应与数据库业务读取。', tone: 'info', icon: Refresh }
  if (result.value?.ok) return { title: '业务读取链路已验证', description: '后端已返回有效业务数据。DSH 与设备诊断 API 的状态仍以各自的原生响应为准。', tone: 'success', icon: CircleCheck }
  if (result.value) return { title: '业务读取链路需要检查', description: result.value.message, tone: 'warning', icon: WarningFilled }
  return { title: '业务读取链路待检查', description: '查看服务接入配置，或发起一次只读连接检查。', tone: 'info', icon: Connection }
})
const business = computed(() => checking.value
  ? { label: '检查中', tone: 'info', note: '正在等待业务接口响应。' }
  : result.value?.ok
    ? { label: '业务接口已响应', tone: 'success', note: '订单统计接口返回了符合约定的 JSON 数据，仅证明本次业务请求成功。' }
    : { label: result.value ? '请求未通过' : '待检查', tone: result.value ? 'warning' : 'neutral', note: result.value?.message || '尚未检查业务接口。' })
const database = computed(() => checking.value
  ? { label: '验证中', tone: 'info', note: '通过同一次业务请求验证数据库读取，不进行数据库直连。' }
  : result.value?.ok
    ? { label: '业务读取成功', tone: 'success', note: '后端完成了订单统计查询。此结果不是 PostgreSQL 实例的全面健康检查。' }
    : { label: result.value ? '无法确认' : '待验证', tone: result.value ? 'warning' : 'neutral', note: '数据库状态通过后端间接验证；业务请求未成功时，不能据此判断数据库已离线。' })
const services = computed(() => [
  { id: 'frontend', name: 'node-dev', role: '前端工作台', icon: Monitor, label: '页面已加载', tone: 'success',
    fields: [{ label: '服务职责', value: '提供业务页面、导航与 AI 工作区入口' }, { label: '访问入口', value: window.location.origin, code: true }, { label: '状态依据', value: '当前页面已在浏览器中加载，不代表容器运行状态的独立探测。' }] },
  { id: 'backend', name: 'python-dev', role: '制造业务与 MCP 服务', icon: Cpu, ...business.value,
    fields: [{ label: '服务职责', value: '提供制造业务接口、MCP 与工业算法服务' }, { label: '检查入口', value: 'GET ' + endpoint, code: true }, { label: '状态依据', value: business.value.note }, { label: '检查范围', value: '本次检查覆盖订单统计读取，不代表所有 MCP 工具或算法接口均可用。' }] },
  { id: 'dsh', name: 'DSH', role: '原生智能体工作区', icon: ChatDotRound, label: agentAdapter.value ? '适配器已配置' : '入口已配置', tone: 'info',
    fields: [{ label: '服务职责', value: '智能体对话、任务与工具调用' }, { label: '接入方式', value: agentAdapter.value ? '已注册的智能体适配器' : 'DSH 原生 Web 工作区' }, { label: '访问入口', value: dshAddress.value, code: true }, { label: '状态依据', value: '此处显示接入配置，未检测 DSH 实际连通性。认证、设备配对与会话由 DSH 原生界面管理。' }] },
  { id: 'database', name: 'PostgreSQL', role: '业务数据库', icon: Coin, ...database.value,
    fields: [{ label: '服务职责', value: '存储客户、报价、订单和生产事件等业务数据' }, { label: '验证方式', value: '浏览器 → python-dev → PostgreSQL' }, { label: '状态依据', value: database.value.note }] },
  { id: 'diagnostics', name: '设备诊断 API', role: '在役控制阀专业诊断', icon: DataLine, label: apiEnabled ? '已启用 · 未检测' : '未启用', tone: apiEnabled ? 'info' : 'neutral',
    fields: [{ label: '服务职责', value: '提供设备诊断、巡检与专业问答' }, { label: '前端配置', value: 'VITE_API_ENABLED = ' + apiEnabled, code: true }, { label: '状态依据', value: apiEnabled ? '前端已启用接口，实际可用性需通过设备诊断页面响应确认。' : '设备诊断接口尚未在前端启用，不作为业务读取链路故障。' }] }
])
const path = computed(() => [
  { name: 'node-dev', label: '页面已加载', tone: 'success', icon: Monitor },
  { name: 'python-dev', label: business.value.label, tone: business.value.tone, icon: Cpu },
  { name: 'PostgreSQL', label: database.value.label, tone: database.value.tone, icon: Coin }
])
const checkedTime = computed(() => checkedAt.value ? new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false
}).format(checkedAt.value) : '尚未检查')

async function checkConnection() {
  if (checking.value) return
  checking.value = true
  request = new AbortController()
  const current = request
  const start = performance.now()
  try {
    const { data } = await axios.get(endpoint, { signal: current.signal, timeout: 8000 })
    if (![data?.total, data?.in_production, data?.overdue].every(n => Number.isSafeInteger(n) && n >= 0) || !Array.isArray(data?.distribution)) {
      result.value = { ok: false, message: '接口响应不符合业务数据格式，请检查前端代理地址与后端版本。' }
    } else result.value = { ok: true }
  } catch (error) {
    if (current.signal.aborted) return
    const status = error.response?.status
    result.value = { ok: false, message: status
      ? `业务接口返回 HTTP ${status}，请检查登录权限、后端日志与数据库连接。`
      : ['ECONNABORTED', 'ETIMEDOUT'].includes(error.code)
        ? '业务接口请求超时，请检查网络与后端服务后重试。'
        : '无法完成业务接口请求，请检查网络、前端代理与后端服务。' }
  } finally {
    if (!current.signal.aborted) {
      duration.value = Math.round(performance.now() - start)
      checkedAt.value = new Date()
      checking.value = false
      if (!result.value?.ok && !expanded.value) expanded.value = 'backend'
    }
  }
}
onMounted(checkConnection)
onBeforeUnmount(() => request?.abort())
</script>

<template>
  <div class="service-status-page">
    <header class="status-heading">
      <div><h1>服务连接状态</h1><p>查看平台服务的接入配置与业务读取链路</p></div>
      <el-button type="primary" :icon="Refresh" :loading="checking" @click="checkConnection">检查业务连接</el-button>
    </header>

    <section class="connection-overview" :data-tone="summary.tone" aria-label="业务连接概览" aria-live="polite" :aria-busy="checking">
      <div class="overview-message">
        <el-icon class="overview-icon" aria-hidden="true"><component :is="summary.icon" /></el-icon>
        <div><h2>{{summary.title}}</h2><p>{{summary.description}}</p></div>
      </div>
      <dl class="connection-meta">
        <div><dt>最近检查 · 北京时间</dt><dd><time v-if="checkedAt" :datetime="checkedAt.toISOString()">{{checkedTime}}</time><span v-else>{{checkedTime}}</span></dd></div>
        <div><dt>本次请求耗时</dt><dd>{{checking ? '等待响应…' : duration === null ? '—' : duration + ' ms'}}</dd></div>
      </dl>
    </section>

    <section class="connection-path" aria-label="业务读取链路">
      <div class="path-heading"><h2>业务读取链路</h2><span>一次请求，验证业务接口与数据库读取</span></div>
      <ol class="path-stages">
        <li v-for="(stage,index) in path" :key="stage.name">
          <div class="path-stage"><el-icon aria-hidden="true"><component :is="stage.icon" /></el-icon><div><b>{{stage.name}}</b><span class="stage-state" :data-tone="stage.tone">{{stage.label}}</span></div></div>
          <el-icon v-if="index < path.length - 1" class="path-arrow" aria-hidden="true"><ArrowRight /></el-icon>
        </li>
      </ol>
    </section>

    <section class="service-directory" aria-label="服务组件">
      <header class="directory-heading"><h2>服务组件</h2><span>{{services.length}} 项服务 · 展开查看连接详情</span></header>
      <ul class="service-list">
        <li v-for="service in services" :key="service.id" :class="{'is-expanded': expanded === service.id}">
          <button type="button" class="service-row" :aria-expanded="expanded === service.id" :aria-controls="'connection-detail-' + service.id" @click="expanded = expanded === service.id ? '' : service.id">
            <span class="service-glyph"><el-icon aria-hidden="true"><component :is="service.icon" /></el-icon></span>
            <span class="service-identity"><strong>{{service.name}}</strong><span>{{service.role}}</span></span>
            <span class="service-state" :data-tone="service.tone">{{service.label}}</span>
            <el-icon class="service-chevron" :class="{'is-open': expanded === service.id}" aria-hidden="true"><ArrowDown /></el-icon>
          </button>
          <div v-if="expanded === service.id" :id="'connection-detail-' + service.id" class="service-detail">
            <dl><div v-for="field in service.fields" :key="field.label"><dt>{{field.label}}</dt><dd :class="{'connection-code':field.code}">{{field.value}}</dd></div></dl>
            <el-button v-if="service.id === 'dsh' && canUseAI" @click="workspace.agentOpen = true">打开 AI 工作区</el-button>
            <router-link v-if="service.id === 'backend'" :to="{name:'sales.orders'}">查看销售订单<el-icon aria-hidden="true"><ArrowRight /></el-icon></router-link>
          </div>
        </li>
      </ul>
      <footer class="directory-note"><el-icon aria-hidden="true"><Connection /></el-icon><span>进入页面时检查一次，也可手动重试；配置状态与实测结果分别展示，不持续轮询服务。</span></footer>
    </section>
  </div>
</template>

<style scoped>
.service-status-page { container-type: inline-size; max-width: 1440px; margin-inline: auto; }
.status-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 16px; margin: 8px 0 28px; }
.status-heading h1 { font-size: 26px; line-height: 1.35; font-weight: 650; letter-spacing: -.02em; margin: 0 0 8px; }
.status-heading p { font-size: 13px; color: var(--muted); margin: 0; }
.status-heading .el-button { min-height: 40px; padding-inline: 16px; }
.connection-overview { --connection-tone: var(--info); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 24px 32px; padding: 24px; border: 1px solid color-mix(in srgb, var(--connection-tone) 28%, var(--edge)); border-radius: 12px; background: color-mix(in srgb, var(--connection-tone) 4%, var(--surface)); }
.connection-overview[data-tone="success"] { --connection-tone: var(--success); }
.connection-overview[data-tone="warning"] { --connection-tone: var(--warning); }
.overview-message { display: flex; align-items: flex-start; gap: 14px; flex: 1 1 340px; min-width: 0; }
.overview-icon { font-size: 24px; color: var(--connection-tone); margin-top: 2px; flex: none; }
.overview-message h2 { font-size: 18px; line-height: 1.5; font-weight: 600; margin: 0 0 8px; }
.overview-message p { color: var(--muted); font-size: 13px; line-height: 1.8; max-width: 64ch; margin: 0; }
.connection-meta { display: flex; flex-wrap: wrap; gap: 16px 28px; margin: 0; }
.connection-meta dt { color: var(--muted); font-size: 12px; margin-bottom: 6px; }
.connection-meta dd { margin: 0; font-size: 13px; font-variant-numeric: tabular-nums; }
.connection-meta time { font: inherit; }
.connection-path { padding: 24px; margin-block: 20px; border: 1px solid var(--edge); border-radius: 12px; background: var(--surface); }
.path-heading, .directory-heading { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.path-heading h2, .directory-heading h2 { font-size: 15px; font-weight: 600; margin: 0; }
.path-heading > span, .directory-heading > span { color: var(--muted); font-size: 12px; }
.path-stages { display: flex; list-style: none; padding: 0; margin: 24px 0 0; }
.path-stages li { display: flex; align-items: center; flex: 1; min-width: 0; gap: 12px; }
.path-stage { display: flex; gap: 12px; align-items: center; flex: 1; min-width: 0; }
.path-stage > .el-icon { color: var(--muted); font-size: 20px; flex: none; }
.path-stage b { display: block; font-size: 14px; font-weight: 550; }
.stage-state { display: block; font-size: 12px; color: var(--muted); margin-top: 4px; }
.stage-state[data-tone="success"] { color: var(--success); }
.stage-state[data-tone="warning"] { color: var(--warning); }
.stage-state[data-tone="info"] { color: var(--info); }
.path-arrow { font-size: 16px; color: var(--plot-muted); margin-inline: auto 24px; }
.service-directory { background: var(--surface); border: 1px solid var(--edge); border-radius: 12px; overflow: hidden; }
.directory-heading { padding: 22px 24px; border-bottom: 1px solid var(--edge); }
.service-list { list-style: none; margin: 0; padding: 0; }
.service-list > li + li { border-top: 1px solid var(--edge); }
.service-row { display: grid; grid-template-columns: 36px minmax(0, 1fr) auto 16px; align-items: center; gap: 16px; width: 100%; min-height: 90px; padding: 18px 24px; border: 0; background: var(--surface); color: var(--text); text-align: left; font: inherit; }
.service-row:hover, .is-expanded .service-row { background: var(--canvas); }
.service-row:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
.service-glyph { width: 36px; height: 36px; display: grid; place-items: center; background: var(--soft); color: var(--muted); border-radius: 8px; font-size: 19px; }
.service-identity { min-width: 0; }
.service-identity strong { display: block; font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
.service-identity > span { display: block; color: var(--muted); font-size: 12px; margin-top: 4px; }
.service-state { display: inline-flex; align-items: center; gap: 6px; justify-self: start; padding: 4px 8px; border-radius: 5px; background: color-mix(in srgb, currentColor 8%, var(--surface)); color: var(--muted); font-size: 12px; white-space: nowrap; }
.service-state::before { content: ''; width: 5px; height: 5px; flex: none; background: currentColor; border-radius: 50%; }
.service-state[data-tone="success"] { color: var(--success); }
.service-state[data-tone="info"] { color: var(--info); }
.service-state[data-tone="warning"] { color: var(--warning); }
.service-chevron { font-size: 14px; color: var(--muted); transition: transform 160ms ease-out; }
.service-chevron.is-open { transform: rotate(180deg); }
.service-detail { padding: 4px 24px 24px 76px; background: var(--canvas); }
.service-detail dl { margin: 0; }
.service-detail dl > div { display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 16px; font-size: 13px; line-height: 1.8; margin-bottom: 12px; }
.service-detail dt { color: var(--muted); }
.service-detail dd { margin: 0; overflow-wrap: anywhere; }
.connection-code { font: 12px/1.8 var(--font-mono); }
.service-detail a { display: inline-flex; align-items: center; gap: 6px; margin-top: 8px; font-size: 13px; }
.service-detail .el-button { min-height: 36px; margin-top: 4px; }
.directory-note { display: flex; gap: 8px; align-items: flex-start; padding: 16px 24px; border-top: 1px solid var(--edge); color: var(--muted); font-size: 12px; line-height: 1.7; }
.directory-note .el-icon { margin-top: 3px; flex: none; }
@container (max-width: 680px) {
  .connection-overview, .connection-path { padding: 20px; }
  .connection-meta { margin-left: 38px; }
  .path-heading { align-items: flex-start; flex-direction: column; }
  .path-arrow { margin-right: 12px; }
  .service-row { padding: 18px 20px; gap: 12px; grid-template-columns: 32px minmax(0, 1fr) 14px; }
  .service-glyph { width: 32px; height: 32px; grid-row: 1 / 3; }
  .service-identity { grid-column: 2; }
  .service-state { grid-column: 2; grid-row: 2; margin-top: -4px; }
  .service-chevron { grid-column: 3; grid-row: 1 / 3; }
  .directory-heading { padding: 20px; }
  .service-detail { padding: 0 20px 20px; }
  .service-detail dl > div { gap: 12px; }
}
@container (max-width: 420px) {
  .status-heading h1 { font-size: 24px; }
  .connection-meta { margin-left: 0; gap: 20px; }
  .path-stages { flex-direction: column; gap: 16px; margin-top: 20px; }
  .path-stages li { flex-direction: column; align-items: flex-start; gap: 12px; }
  .path-arrow { margin-left: 2px; transform: rotate(90deg); }
  .service-detail dl > div { grid-template-columns: 1fr; gap: 4px; }
}
@media (prefers-reduced-motion: reduce) { .service-chevron { transition: none; } }
</style>
