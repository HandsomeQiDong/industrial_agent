<script setup>
defineProps({ kind: { type: String, default: 'live' }, updatedAt: String, loading: Boolean, error: String })
function time(value) { return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
</script>
<template>
  <small class="data-origin" :class="{ sample: kind === 'sample' }">
    <template v-if="kind === 'sample'">示例数据 · 非实时生产数据</template>
    <template v-else>数据库{{ loading ? ' · 正在读取' : '' }}{{ error ? ' · 读取失败' : '' }}<span v-if="updatedAt"> · {{ error || loading ? '上次成功读取' : '读取于' }} <time :datetime="updatedAt">{{ time(updatedAt) }}（北京时间）</time></span></template>
  </small>
</template>
<style scoped>
.data-origin { display:block; color:var(--muted); font-size:12px; line-height:1.6; font-weight:400; }
.data-origin.sample { color:var(--warning); }
</style>
