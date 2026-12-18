<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRoute } from 'vue-router'
import { brand } from '../../config/platform.js'
import { productionMetrics } from '../../config/preview.js'
import KeyOrders from '../../components/KeyOrders.vue'
import OperationsChart from '../../components/charts/OperationsChart.vue'
import OrderMetrics from '../../components/OrderMetrics.vue'
import { usePendingOrders } from '../../composables/usePendingOrders.js'
import DataOrigin from '../../components/common/DataOrigin.vue'
const {data: pending, loading, error, load} = usePendingOrders()
const route = useRoute()
const full = ref(false)
function sync() { full.value = Boolean(document.fullscreenElement) }
async function toggle() {
  try {
    if (full.value) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch { ElMessage.info('此浏览器未允许全屏，可使用浏览器全屏功能') }
}
onMounted(() => document.addEventListener('fullscreenchange', sync))
onBeforeUnmount(() => { document.removeEventListener('fullscreenchange', sync); if (full.value) document.exitFullscreen().catch(() => {}) })
</script>
<template>
  <article class="factory-screen">
    <div class="view-heading"><div><small>{{ brand.company }}</small><h1>生产运行大屏</h1></div>
      <div class="actions"><el-button @click="toggle">{{ full ? '退出全屏' : '全屏展示' }}</el-button><router-link :to="{name:'overview.cockpit'}">返回工作台</router-link></div></div>
    <div class="metric-deck">
      <OrderMetrics panel :summary="pending" :loading="loading" :error="error" @refresh="load()" />
      <div v-for="[label,value,unit] in productionMetrics" :key="label" class="panel"><small>{{ label }}</small><h2>{{ value }} {{ unit }}</h2><DataOrigin kind="sample" /></div>
    </div>
    <div class="overview-charts"><div class="panel"><div class="toolbar"><div><h2>生产运行趋势</h2><DataOrigin kind="sample" /></div><small>{{ route.query.range === 'month' ? '月度 · 按周' : '周度 · 按日' }} / 件</small></div><OperationsChart kind="trend" :range="route.query.range" /></div>
      <div class="panel"><div class="toolbar"><div><h2>订单状态分布</h2><DataOrigin :updated-at="pending?.as_of" :loading="loading" :error="error" /></div><small>当前待交付 / 笔</small></div>
        <OperationsChart v-if="pending?.total" kind="status" :distribution="pending.distribution" />
        <p v-else>{{ error ? '订单统计读取失败' : pending ? '暂无待交付订单' : '读取中…' }}</p>
      </div></div>
    <KeyOrders />
  </article>
</template>
