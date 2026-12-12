<script setup>
import { Plus } from '@element-plus/icons-vue'
import { canWrite } from '../../stores/auth.js'
defineProps({ label: { type: String, default: '新增记录' } })
defineEmits(['create'])
</script>
<template>
  <button v-if="canWrite" type="button" class="add-record-row" @click="$emit('create')"><el-icon aria-hidden="true"><Plus /></el-icon>{{ label }}</button>
</template>
<style scoped>
.add-record-row { display:flex; align-items:center; justify-content:center; gap:var(--s2); width:100%; min-height:var(--table-row-height); padding:var(--s2); border:0; border-bottom:1px solid var(--edge); border-radius:0; background:transparent; color:var(--muted); font:inherit; }
.add-record-row:hover { color:var(--accent); background:var(--hover); }
</style>
