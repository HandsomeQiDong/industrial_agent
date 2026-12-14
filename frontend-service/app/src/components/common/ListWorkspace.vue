<script setup>
import { ref } from 'vue'
import TableToolbar from './TableToolbar.vue'
import ResetFiltersButton from './ResetFiltersButton.vue'
import AddRecordRow from './AddRecordRow.vue'
import RequestState from '../RequestState.vue'
import '../../assets/styles/sales-workspace.css'

defineProps({
  title: { type: String, required: true },
  registerLabel: { type: String, required: true },
  loading: Boolean,
  error: String,
  hasData: Boolean,
  total: { type: Number, default: 0 },
  countUnit: { type: String, default: '条记录' },
  page: { type: Number, default: 1 },
  pageSize: { type: Number, default: 20 },
  refresh: { type: Function, required: true },
  exportAction: Function,
  disabled: Boolean,
  exportDisabled: Boolean,
  filtersActive: Boolean,
  resetFilters: Function,
  createLabel: String,
  detailActive: Boolean,
  tableHint: { type: String, default: '左右滑动表格，查看完整资料与操作' }
})
defineEmits(['create', 'page-change'])
// Consumers may preserve their existing narrow-layout detail reveal behavior.
const registerElement = ref(null)
defineExpose({ registerElement })
</script>

<template>
  <div class="crm-workspace list-workspace">
    <header class="crm-heading"><h1>{{ title }}</h1><slot name="heading-actions" /></header>
    <slot name="dialogs" />
    <div class="crm-layout" :class="{ 'with-selection': detailActive }">
      <section ref="registerElement" class="crm-register" :aria-label="registerLabel">
        <TableToolbar class="crm-filters" :loading="loading" :refresh="refresh" :export-action="exportAction" :disabled="disabled" :export-disabled="exportDisabled">
          <slot name="filters" />
          <ResetFiltersButton v-if="resetFilters" :active="filtersActive" :action="resetFilters" :disabled="disabled" />
          <span v-if="hasData" class="crm-result-count" role="status">{{ filtersActive ? '筛选结果' : '共' }} <b>{{ total }}</b> {{ countUnit }}</span>
        </TableToolbar>
        <RequestState :loading="loading" :error="error" :has-data="hasData" @retry="refresh()"><slot /></RequestState>
        <AddRecordRow v-if="createLabel" :label="createLabel" @create="$emit('create')" />
        <div class="crm-register-footer">
          <p v-if="tableHint" class="crm-table-hint">{{ tableHint }}</p>
          <el-pagination v-if="hasData && pageSize > 0 && total > pageSize" layout="prev, pager, next"
            :current-page="page" :page-size="pageSize" :total="total" @current-change="$emit('page-change', $event)" />
        </div>
      </section>
      <slot v-if="detailActive" name="detail" />
    </div>
  </div>
</template>
