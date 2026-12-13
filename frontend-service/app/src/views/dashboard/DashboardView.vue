<script setup>
import DataActionButton from '../../components/common/DataActionButton.vue'
import { computed, onMounted } from 'vue'
import axios from 'axios'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import DataOrigin from '../../components/common/DataOrigin.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { productionMetrics } from '../../config/preview.js'
import RequestState from '../../components/RequestState.vue'
import { useResource } from '../../composables/useResource.js'
import KeyOrders from '../../components/KeyOrders.vue'
import OperationsChart from '../../components/charts/OperationsChart.vue'
import OrderMetrics from '../../components/OrderMetrics.vue'
import { usePendingOrders } from '../../composables/usePendingOrders.js'
const route = useRoute()
const router = useRouter()
const {data: pending, loading, error, load} = usePendingOrders()
const { data: events, loading: eventsLoading, error: eventsError, load: loadEvents } = useResource(async signal => {
  const { data } = await axios.get('/api/production-events/latest', { signal, timeout: 15000 })
  if (!Array.isArray(data)) throw new Error('生产事件响应无效')
  return data
})
const eventClock = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Shanghai' })
onMounted(() => loadEvents())
const range = computed({ get: () => route.query.range === 'month' ? 'month' : 'week',
  set: range => router.replace({ query: { ...route.query, range } }) })
</script>
<template>
  <PageHeading title="经营驾驶舱" />
  <section class="kpi-strip" aria-label="订单与销售指标">
    <OrderMetrics :summary="pending" :loading="loading" :error="error" @refresh="load()" />
  </section>
  <div class="overview-charts">
    <article class="panel"><div class="toolbar"><div><h2>生产运行趋势</h2><DataOrigin kind="sample" /></div><el-radio-group v-model="range" size="small" aria-label="生产趋势时间范围">
      <el-radio-button value="week">周</el-radio-button><el-radio-button value="month">月</el-radio-button></el-radio-group></div>
      <div class="production-kpis"><div v-for="[label,value,unit] in productionMetrics" :key="label"><small>{{ label }}</small><strong>{{ value }} <em>{{ unit }}</em></strong></div></div>
      <OperationsChart kind="trend" :range="range" /></article>
    <article class="panel order-distribution"><h2>订单状态分布</h2><small>待交付订单 · 按数据库状态</small><DataOrigin :updated-at="pending?.as_of" :loading="loading" :error="error" />
      <OperationsChart v-if="pending?.total" kind="status" :distribution="pending.distribution" />
      <p v-else>{{ error ? '订单统计读取失败' : pending ? '暂无待交付订单' : '读取中…' }}</p>
    </article>
  </div>
  <KeyOrders />
  <section class="panel"><div class="toolbar"><h2>最新生产事件</h2><div class="actions">
    <router-link :to="{name:'events.feed'}">查看事件中心 →</router-link>
    <DataActionButton :loading="eventsLoading" :action="()=>loadEvents()" /></div></div>
    <RequestState :loading="eventsLoading" :error="eventsError" @retry="loadEvents()">
      <router-link v-for="e in events" :key="e.event_id" class="event-line" :to="{name:'events.feed',query:{event:e.event_id}}">
        <time :datetime="e.occurred_at" :title="new Date(e.occurred_at).toLocaleString('zh-CN', {timeZone:'Asia/Shanghai'})">{{ eventClock.format(new Date(e.occurred_at)) }}</time>
        <StatusLabel tone="neutral">{{ e.event_type }}</StatusLabel><span>{{ e.title }}</span><small>{{ e.source }}</small>
      </router-link>
      <p v-if="!events?.length">暂无生产事件</p>
    </RequestState>
  </section>
</template>
