<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { productionMetrics, events } from '../../config/preview.js'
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
  <section class="panel"><div class="toolbar"><h2>最新生产事件</h2><router-link :to="{name:'events.feed'}">查看事件中心 →</router-link></div>
    <router-link v-for="e in events.slice(0,3)" :key="e.id" class="event-line" :to="{name:'events.feed',query:{event:e.id}}">
      <time>{{ e.time }}</time><StatusLabel :tone="e.exception ? 'danger' : 'neutral'">{{ e.type }}</StatusLabel><span>{{ e.title }}</span><small>{{ e.source }}</small>
    </router-link>
  </section>
</template>
