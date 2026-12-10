<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
import StatusLabel from '../../components/common/StatusLabel.vue'
import { metrics, orders, events } from '../../config/preview.js'
import OperationsChart from '../../components/charts/OperationsChart.vue'
import PendingOrderMetric from '../../components/PendingOrderMetric.vue'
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
function orderLink(order) { return { name: 'sales.orders', query: { order: order.id } } }
</script>
<template>
  <PageHeading title="经营驾驶舱">
    <el-button @click="router.push({name:'overview.screen'})">工业大屏 ↗</el-button>
    <el-button type="primary" @click="analyze">AI 分析交付风险</el-button>
  </PageHeading>
  <section class="kpi-strip" aria-label="订单与销售指标">
    <div><PendingOrderMetric :summary="pending" :loading="loading" :error="error" @refresh="load()" /></div>
    <div v-for="[label,value,unit] in metrics.slice(0,3)" :key="label">
      <el-statistic :class="{'at-risk':label === '逾期订单' && value > 0}" :title="label" :value="value" :precision="Number.isInteger(value) ? 0 : 1">
        <template #suffix>{{ unit }}</template></el-statistic>
    </div>
  </section>
  <div class="overview-charts">
    <article class="panel"><div class="toolbar"><h2>生产运行趋势</h2><el-radio-group v-model="range" size="small" aria-label="生产趋势时间范围">
      <el-radio-button value="week">周</el-radio-button><el-radio-button value="month">月</el-radio-button></el-radio-group></div>
      <div class="production-kpis"><div v-for="[label,value,unit] in metrics.slice(3)" :key="label"><small>{{ label }}</small><strong>{{ value }} <em>{{ unit }}</em></strong></div></div>
      <OperationsChart kind="trend" :range="range" /></article>
    <article class="panel order-distribution"><h2>订单状态分布</h2><small>待交付订单 · 按数据库状态</small>
      <OperationsChart v-if="pending?.total" kind="status" :distribution="pending.distribution" />
      <p v-else>{{ error ? '订单统计读取失败' : pending ? '暂无待交付订单' : '读取中…' }}</p>
    </article>
  </div>
  <section class="panel"><div class="toolbar"><h2>重点订单交付</h2><router-link :to="{name:'sales.orders'}">查看全部订单 →</router-link></div>
    <el-table :data="orders" @row-click="row => router.push(orderLink(row))">
      <el-table-column label="销售订单" min-width="140"><template #default="{row}"><router-link :to="orderLink(row)" @click.stop>{{ row.product }}</router-link><small class="object-detail">{{ row.id }}</small></template></el-table-column>
      <el-table-column prop="status" label="当前工序" min-width="88" />
      <el-table-column label="生产进度" min-width="130"><template #default="{row}"><el-progress :percentage="row.progress" :stroke-width="5" /></template></el-table-column>
      <el-table-column prop="due" label="计划交付" min-width="90" />
      <el-table-column label="交付风险" min-width="100"><template #default="{row}"><StatusLabel :tone="row.risk === '按计划' ? 'success' : 'warning'">{{ row.risk }}</StatusLabel></template></el-table-column>
    </el-table>
  </section>
  <section class="panel"><div class="toolbar"><h2>最新生产事件</h2><router-link :to="{name:'events.feed'}">查看事件中心 →</router-link></div>
    <router-link v-for="e in events.slice(0,3)" :key="e.id" class="event-line" :to="{name:'events.feed',query:{event:e.id}}">
      <time>{{ e.time }}</time><StatusLabel :tone="e.exception ? 'danger' : 'neutral'">{{ e.type }}</StatusLabel><span>{{ e.title }}</span><small>{{ e.source }}</small>
    </router-link>
  </section>
</template>
