<script setup>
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
      <template #title>{{ label }} · 数据库
        <el-button v-if="key === 'total'" link size="small" :disabled="loading" aria-label="刷新订单统计" @click="$emit('refresh')">刷新</el-button>
      </template>
      <template #suffix>{{ summary ? '笔' : error ? '读取失败' : '读取中' }}</template>
    </el-statistic>
  </div>
</template>
