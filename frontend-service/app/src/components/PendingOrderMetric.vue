<script setup>
defineProps({ summary: Object, error: String, loading: Boolean })
defineEmits(['refresh'])
</script>
<template>
  <el-statistic :value="summary?.total" :formatter="summary ? undefined : () => '—'" :aria-busy="loading">
    <template #title>待交付订单 · 数据库 <el-button link size="small" :disabled="loading" aria-label="刷新待交付订单" @click="$emit('refresh')">刷新</el-button></template>
    <template #suffix>{{ summary ? '笔' : error ? '读取失败' : '读取中' }}</template>
  </el-statistic>
</template>
