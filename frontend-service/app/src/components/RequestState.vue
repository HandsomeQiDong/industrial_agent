<script setup>
defineProps({ loading: Boolean, error: String, hasData: Boolean })
defineEmits(['retry'])
</script>
<template>
  <el-skeleton v-if="loading && !hasData" :rows="3" animated class="request-loading" role="status" aria-label="正在读取数据" />
  <el-alert v-if="error" role="alert" type="error" :closable="false" show-icon :title="hasData ? error + '；下方保留上次成功读取的内容' : error">
    <el-button size="small" @click="$emit('retry')">重新加载</el-button>
  </el-alert>
  <p v-if="hasData && loading" role="status">正在刷新，暂时显示上次读取的内容…</p>
  <slot v-if="hasData || (!loading && !error)" />
</template>
