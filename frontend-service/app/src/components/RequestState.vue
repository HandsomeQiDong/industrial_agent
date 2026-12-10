<script setup>
defineProps({ loading: Boolean, error: String })
defineEmits(['retry'])
</script>
<template>
  <el-skeleton v-if="loading" :rows="3" animated class="panel" role="status" aria-label="正在读取数据" />
  <el-alert v-else-if="error" role="alert" type="error" :closable="false" show-icon :title="error">
    <el-button size="small" @click="$emit('retry')">重新加载</el-button>
  </el-alert>
  <slot v-else />
</template>
