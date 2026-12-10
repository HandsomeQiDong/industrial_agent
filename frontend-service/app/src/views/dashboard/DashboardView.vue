<script setup>
import { computed, onMounted } from 'vue'
import axios from 'axios'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { productionMetrics } from '../../config/preview.js'
import RequestState from '../../components/RequestState.vue'
import { useResource } from '../../composables/useResource.js'
import KeyOrders from '../../components/KeyOrders.vue'
import OperationsChart from '../../components/charts/OperationsChart.vue'
import OrderMetrics from '../../components/OrderMetrics.vue'
import { usePendingOrders } from '../../composables/usePendingOrders.js'
import { useWorkspace } from '../../stores/workspace.js'
import { useAgent } from '../../stores/agent.js'
const route = useRoute()
const router = useRouter()
const workspace = useWorkspace()
const agent = useAgent()
const {data: pending, loading, error, load} = usePendingOrders()
const { data: events, loading: eventsLoading, error: eventsError, load: loadEvents } = useResource(async signal => {
  const { data } = await axios.get('/api/production-event-files/latest', { signal, timeout: 15000 })
  if (!Array.isArray(data)) throw new Error('生产事件响应无效')
  return data
})
const eventClock = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Shanghai' })
onMounted(() => loadEvents())
const range = computed({ get: () => route.query.range === 'month' ? 'month' : 'week',
  set: range => router.replace({ query: { ...route.query, range } }) })
function analyze() { agent.current.draft = '分析当前重点订单的交付风险'; workspace.agentOpen = true }
</script>
<template>
  <PageHeading title="经营驾驶舱">
    <el-button @click="router.push({name:'overview.screen'})">工业大屏 ↗</el-button>
    <el-button type="primary" @click="analyze">AI 分析交付风险</el-button>
  </PageHeading>
  <section class="kpi-strip" aria-label="订单与销售指标">
    <OrderMetrics :summary="pending" :loading="loading" :error="error" @refresh="load()" />
  </section>
  <div class="overview-charts">
    <article class="panel"><div class="toolbar"><h2>生产运行趋势</h2><el-radio-group v-model="range" size="small" aria-label="生产趋势时间范围">
      <el-radio-button value="week">周</el-radio-button><el-radio-button value="month">月</el-radio-button></el-radio-group></div>
      <div class="production-kpis"><div v-for="[label,value,unit] in productionMetrics" :key="label"><small>{{ label }}</small><strong>{{ value }} <em>{{ unit }}</em></strong></div></div>
      <OperationsChart kind="trend" :range="range" /></article>
    <article class="panel order-distribution"><h2>订单状态分布</h2><small>待交付订单 · 按数据库状态</small>
      <OperationsChart v-if="pending?.total" kind="status" :distribution="pending.distribution" />
      <p v-else>{{ error ? '订单统计读取失败' : pending ? '暂无待交付订单' : '读取中…' }}</p>
    </article>
  </div>
  <KeyOrders />
  <section class="panel"><div class="toolbar"><h2>最新生产事件</h2><div class="actions">
    <el-button text size="small" :disabled="eventsLoading" @click="loadEvents()">刷新</el-button>
    <router-link :to="{name:'events.feed'}">查看事件中心 →</router-link></div></div>
    <RequestState :loading="eventsLoading" :error="eventsError" @retry="loadEvents()">
      <router-link v-for="e in events" :key="e.event_id" class="event-line" :to="{name:'events.feed',query:{event:e.event_id}}">
        <time :datetime="e.occurred_at" :title="new Date(e.occurred_at).toLocaleString('zh-CN', {timeZone:'Asia/Shanghai'})">{{ eventClock.format(new Date(e.occurred_at)) }}</time>
        <StatusLabel tone="neutral">{{ e.event_type }}</StatusLabel><span>{{ e.title }}</span><small>{{ e.source }}</small>
      </router-link>
      <p v-if="!events?.length">暂无生产事件</p>
    </RequestState>
  </section>
</template>
