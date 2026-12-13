<script setup>
import TableToolbar from '../../components/common/TableToolbar.vue'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { ArrowDown, ChatDotRound, Coin, Cpu, Monitor } from '@element-plus/icons-vue'
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { canUseAI } from '../../stores/auth.js'
import { agentAdapter } from '../../agent/adapter.js'
import { activeDshUrl } from '../../stores/dshConnection.js'

const checking = ref(false)
const result = ref(null)
const checkedAt = ref(null)
const duration = ref(null)
const expanded = ref('')
const endpoint = '/api/orders/pending-summary'
let request
const states = {
  verified: { label:'已验证', tone:'success' },
  checking: { label:'检查中', tone:'info' },
  failed: { label:'检查失败', tone:'danger' },
  unknown: { label:'未确认', tone:'warning' },
  untested: { label:'未检测', tone:'neutral' }
}
const businessState = computed(() => checking.value ? states.checking : !result.value ? states.untested : result.value.ok ? states.verified : states.failed)
const databaseState = computed(() => checking.value ? states.checking : !result.value ? states.untested : result.value.ok ? states.verified : states.unknown)
const summary = computed(() => {
  if (checking.value) return {title:'正在检查业务连接',description:'通过订单统计接口检查后端响应与数据库读取，DSH 不在本次检查范围内。'}
  if (result.value?.ok) return {title:'业务连接已验证',description:'订单统计接口已返回有效数据，完成本次后端与数据库读取验证。DSH 连通性仍为未检测。'}
  if (result.value) return {title:'业务连接检查失败',description:result.value.message}
  return {title:'业务连接未检测',description:'进入页面时检查一次，也可手动重新检查。'}
})
const services = computed(() => [
  {id:'frontend',name:'node-dev',role:'前端工作台',icon:Monitor,state:states.verified,
    content:'提供业务页面、导航与 AI 工作区入口。',address:location.origin,
    evidence:'当前浏览器已加载工作台页面，仅验证当前页面可访问，不代表容器运行状态的独立检查。'},
  {id:'backend',name:'python-dev',role:'制造业务与 MCP 服务',icon:Cpu,state:businessState.value,
    content:'提供制造业务接口与 MCP 工具服务。',address:new URL(endpoint,location.origin).href,
    evidence:checking.value ? '正在等待订单统计接口响应。' : result.value?.ok ? 'GET /api/orders/pending-summary 返回了符合约定的订单统计数据；本次结果不代表所有业务接口或 MCP 工具均可用。' : result.value?.message || '尚未检查业务接口。'},
  {id:'dsh',name:'DSH',role:'原生智能体工作区',icon:ChatDotRound,state:states.untested,
    content:'提供智能体对话、任务与工具调用。',address:canUseAI.value && !agentAdapter.value ? activeDshUrl.value : '',
    evidence:agentAdapter.value ? '当前使用智能体适配器，未检测其连接与会话状态。' : '尚未检测 DSH 的网络、认证或会话状态。此处地址为当前工作区入口，配置地址不等于连接已验证。'},
  {id:'database',name:'PostgreSQL',role:'业务数据库',icon:Coin,state:databaseState.value,
    content:'存储客户、报价、订单、生产计划和事件等业务数据。',address:'',
    evidence:checking.value ? '通过同一次订单统计请求验证数据库读取。' : result.value?.ok ? '后端已完成本次订单统计查询，通过业务请求间接验证读取成功，不代表数据库实例的全面健康检查。' : result.value ? '本次业务请求未完成，无法确认数据库读取状态，请结合后端错误排查。' : '尚未通过业务请求验证数据库读取。'}
])
const checkedTime = computed(() => checkedAt.value ? new Intl.DateTimeFormat('zh-CN', {
  timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false
}).format(checkedAt.value) : '尚未检查')

async function checkConnection() {
  if (checking.value) return
  checking.value = true
  request = new AbortController()
  const current = request
  const start = performance.now()
  try {
    const {data} = await axios.get(endpoint,{signal:current.signal,timeout:8000})
    if (![data?.total,data?.in_production,data?.overdue].every(n => Number.isSafeInteger(n) && n >= 0) || !Array.isArray(data?.distribution)) {
      result.value = {ok:false,message:'接口响应不符合业务数据格式，请检查前端代理地址与后端版本。'}
    } else result.value = {ok:true}
  } catch (error) {
    if (current.signal.aborted) return
    const status = error.response?.status
    result.value = {ok:false,message:status
      ? `业务接口返回 HTTP ${status}，请检查登录权限、后端日志与数据库连接。`
      : ['ECONNABORTED','ETIMEDOUT'].includes(error.code)
        ? '业务接口请求超时，请检查网络与后端服务后重试。'
        : '无法完成业务接口请求，请检查网络、前端代理与后端服务。'}
  } finally {
    if (!current.signal.aborted) {
      duration.value = Math.round(performance.now()-start)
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
    <PageHeading title="服务连接状态" />
    <p class="status-intro">查看服务验证结果与依据。服务地址统一在系统配置中维护。</p>
    <section class="connection-overview" aria-label="业务连接检查结果" aria-live="polite" :aria-busy="checking">
      <div class="overview-message"><StatusLabel :tone="businessState.tone">{{businessState.label}}</StatusLabel><h2>{{summary.title}}</h2><p>{{summary.description}}</p></div>
      <dl class="connection-meta"><div><dt>最近检查 · 北京时间</dt><dd><time v-if="checkedAt" :datetime="checkedAt.toISOString()">{{checkedTime}}</time><span v-else>{{checkedTime}}</span></dd></div><div><dt>请求耗时</dt><dd>{{checking?'等待响应…':duration===null?'':duration+' ms'}}</dd></div></dl>
    </section>
    <section class="service-directory" aria-label="服务组件">
      <TableToolbar as="header" class="directory-heading" :loading="checking" :refresh="checkConnection"><h2>服务组件</h2><span>{{services.length}} 项服务 · 展开查看详情</span></TableToolbar>
      <ul class="service-list">
        <li v-for="service in services" :key="service.id" :class="{'is-expanded':expanded===service.id}" :data-service="service.id">
          <button type="button" class="service-row" :aria-expanded="expanded===service.id" :aria-controls="'connection-detail-'+service.id" @click="expanded=expanded===service.id?'':service.id">
            <el-icon class="service-glyph" aria-hidden="true"><component :is="service.icon"/></el-icon>
            <span class="service-identity"><strong>{{service.name}}</strong><span>{{service.role}}</span></span>
            <StatusLabel :tone="service.state.tone">{{service.state.label}}</StatusLabel>
            <el-icon class="service-chevron" :class="{'is-open':expanded===service.id}" aria-hidden="true"><ArrowDown/></el-icon>
          </button>
          <div v-if="expanded===service.id" :id="'connection-detail-'+service.id" class="service-detail">
            <dl><div><dt>服务内容</dt><dd>{{service.content}}</dd></div><div><dt>访问入口</dt><dd class="service-address">{{service.address}}</dd></div><div><dt>状态依据</dt><dd>{{service.evidence}}</dd></div></dl>
            <router-link v-if="service.id==='dsh'&&canUseAI" :to="{name:'system.configuration',query:{tab:'services'}}">前往服务配置 →</router-link>
          </div>
        </li>
      </ul>
      <p class="directory-note">“已验证”仅对应展开详情中的验证范围。DSH 未接入连通性检测，不根据地址配置推断在线状态。</p>
    </section>
  </div>
</template>

<style scoped>
.service-status-page{container-type:inline-size;min-width:0}
.status-intro{color:var(--muted);margin:0 0 var(--s5)}
.connection-overview{display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:var(--s4) var(--s6);padding:var(--s4) 0;border-block:1px solid var(--edge)}
.overview-message{flex:1 1 360px;min-width:0}
.overview-message h2{font-size:14px;margin:var(--s2) 0 var(--s1)}
.overview-message p{color:var(--muted);font-size:13px;line-height:1.7;margin:0;max-width:76ch}
.connection-meta{display:flex;flex-wrap:wrap;gap:var(--s5);margin:0;font-size:12px}
.connection-meta dt{color:var(--muted);margin-bottom:var(--s1)}
.connection-meta dd{margin:0;min-height:18px}.connection-meta time{font:inherit}
.service-directory{margin-top:var(--s5)}
.directory-heading{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:var(--s2);padding-bottom:var(--s3);border-bottom:1px solid var(--edge)}
.directory-heading h2{font-size:14px;margin:0}.directory-heading span{color:var(--muted);font-size:12px}
.service-list{list-style:none;padding:0;margin:0}.service-list>li{border-bottom:1px solid var(--edge)}
.service-row{display:grid;grid-template-columns:20px minmax(0,1fr) auto 16px;align-items:center;gap:var(--s3);width:100%;min-height:64px;padding:var(--s3) var(--s2);border:0;border-radius:0;background:var(--surface);color:var(--text);text-align:left;font:inherit}
.service-row:hover,.is-expanded .service-row{background:var(--soft)}
.service-row:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.service-glyph{font-size:18px;color:var(--muted)}
.service-identity{min-width:0}.service-identity strong{display:block;font-size:13px;font-weight:600;overflow-wrap:anywhere}.service-identity>span{display:block;color:var(--muted);font-size:12px;margin-top:2px}
.service-chevron{font-size:13px;color:var(--muted);transition:transform 160ms ease-out}.service-chevron.is-open{transform:rotate(180deg)}
.service-detail{padding:var(--s2) var(--s2) var(--s4) 40px;background:var(--soft)}
.service-detail dl{margin:0}.service-detail dl>div{display:grid;grid-template-columns:72px minmax(0,1fr);gap:var(--s4);font-size:13px;line-height:1.7;margin-bottom:var(--s3)}
.service-detail dt{color:var(--muted)}.service-detail dd{margin:0;min-height:22px;overflow-wrap:anywhere}.service-address{font-size:12px}
.service-detail a{display:inline-block;margin-top:var(--s1);font-size:13px}
.directory-note{color:var(--muted);font-size:12px;line-height:1.7;margin:var(--s3) 0 0}
@container(max-width:540px){.connection-overview{gap:var(--s3)}.connection-meta{gap:var(--s4)}.service-detail{padding-left:var(--s2)}.service-detail dl>div{gap:var(--s2)}}
@container(max-width:340px){.service-row{grid-template-columns:18px minmax(0,1fr) 14px;gap:var(--s2)}.service-glyph{grid-row:1/3}.service-row>.status-label{grid-column:2;grid-row:2}.service-chevron{grid-column:3;grid-row:1/3}.service-detail dl>div{grid-template-columns:1fr;gap:var(--s1)}}
@media(prefers-reduced-motion:reduce){.service-chevron{transition:none}}
</style>
