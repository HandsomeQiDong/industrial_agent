<script setup>
import DataActionButton from './DataActionButton.vue'

defineProps({ as: { type: String, default: 'div' }, refresh: Function, exportAction: Function,
  loading: Boolean, disabled: Boolean, exportDisabled: Boolean })
</script>

<template>
  <component :is="as" class="table-toolbar" :class="{ 'with-actions': $slots.actions }">
    <div class="table-toolbar-fields"><slot /></div>
    <div class="table-toolbar-actions" role="group" aria-label="数据操作">
      <slot name="actions" />
      <DataActionButton v-if="exportAction" kind="export" :action="exportAction" :disabled="disabled || exportDisabled || loading" />
      <DataActionButton v-if="refresh" :action="refresh" :loading="loading" :disabled="disabled" />
    </div>
  </component>
</template>

<style scoped>
.table-toolbar { display: flex; flex-wrap: nowrap; align-items: flex-end; gap: 12px; min-width: 0; }
.table-toolbar-fields { display: flex; flex: 1 1 auto; flex-wrap: wrap; align-items: inherit; gap: 12px; min-width: 0; }
.table-toolbar-actions { display: flex; flex: 0 0 auto; align-items: center; gap: 8px; margin-inline-start: auto; }
.table-toolbar.with-actions { flex-wrap:wrap; }
.with-actions .table-toolbar-fields { flex-basis:min(420px, 100%); }
.with-actions .table-toolbar-actions { max-width:100%; flex-wrap:wrap; justify-content:flex-end; }
.with-actions .table-toolbar-actions :deep(.el-button + .el-button) { margin-left:0; }
</style>
