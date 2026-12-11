<script setup>
import DataOrigin from './common/DataOrigin.vue'
defineProps({ summary: Object, error: String, loading: Boolean, panel: Boolean })
defineEmits(['refresh'])
const metrics = [
  ['total', '待交付订单'],
  ['in_production', '生产中订单'],
  ['overdue', '逾期订单']
]
</script>
<template>
  <div v-for="[key, label] in metrics" :key="key" :class="{ panel }">
    <el-statistic :value="summary?.[key]" :formatter="summary ? undefined : () => '—'" :aria-busy="loading"
      :class="{ 'at-risk': key === 'overdue' && summary?.overdue > 0 }">
      <template #title>{{ label }}{{ key === 'total' ? '' : ' · 数据库' }}
        <el-button v-if="key === 'total'" link size="small" :disabled="loading" aria-label="刷新订单统计" @click="$emit('refresh')">刷新</el-button>
        <DataOrigin v-if="key === 'total'" :updated-at="summary?.as_of" :loading="loading" :error="error" />
      </template>
      <template #suffix>{{ summary ? '笔' : error ? '读取失败' : '读取中' }}</template>
    </el-statistic>
  </div>
  <div :class="{ panel }">
    <el-statistic :formatter="() => summary?.sales_amount_wan ?? '—'" :aria-busy="loading">
      <template #title>销售金额 · 数据库
        <small v-if="summary?.unpriced_orders">（{{ summary.unpriced_orders }} 笔未报价）</small>
      </template>
      <template #suffix>{{ summary?.sales_amount_wan != null ? '万元' : loading ? '读取中' : summary?.unpriced_orders ? '待报价' : '读取失败' }}</template>
    </el-statistic>
  </div>
</template>
