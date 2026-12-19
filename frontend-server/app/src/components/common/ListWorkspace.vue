<script setup>
import { defineComponent, h } from 'vue'
import AppliedFilters from './AppliedFilters.vue'
import TableToolbar from './TableToolbar.vue'
import ResetFiltersButton from './ResetFiltersButton.vue'
import AddRecordRow from './AddRecordRow.vue'
import RequestState from '../RequestState.vue'
import SplitPane from './SplitPane.vue'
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
  pageSizes: Array,
  refresh: Function,
  exportAction: Function,
  disabled: Boolean,
  exportDisabled: Boolean,
  filtersActive: Boolean,
  resetFilters: Function,
  createLabel: String,
  detailActive: Boolean,
  resizableDetail: Boolean,
  initialRatio: {type:Number,default:40},
  tableHint: { type: String, default: '左右滑动表格，查看完整资料与操作' }
})
defineEmits(['create', 'page-change', 'size-change'])
// 只有需要同时对照列表和树节点的工作区启用分栏。
const WorkspaceLayout = defineComponent({
  props: { active: Boolean, resizable: Boolean, initialRatio:Number },
  setup(props, { slots }) {
    return () => props.resizable
      ? h(SplitPane, { active: props.active, initialRatio:props.initialRatio }, slots)
      : h('div', { class: 'crm-layout' }, slots.default?.())
  }
})
</script>

<template>
  <div class="crm-workspace list-workspace">
    <header class="crm-heading"><h1>{{ title }}</h1><div v-if="$slots['heading-actions']" class="workspace-actions">
      <slot name="heading-actions" />
    </div></header>
    <slot name="dialogs" />
    <WorkspaceLayout :active="detailActive" :resizable="resizableDetail" :initial-ratio="initialRatio">
      <section class="crm-register" :aria-label="registerLabel">
        <TableToolbar class="crm-filters" :loading="loading" :refresh="refresh" :export-action="exportAction" :disabled="disabled" :export-disabled="exportDisabled">
          <template v-if="$slots['toolbar-actions']" #actions><slot name="toolbar-actions" /></template>
          <slot name="filters" />
          <ResetFiltersButton v-if="resetFilters" :active="filtersActive" :action="resetFilters" :disabled="disabled" />
          <span v-if="hasData" class="crm-result-count" role="status">{{ filtersActive ? '筛选结果' : '共' }} <b>{{ total }}</b> {{ countUnit }}</span>
        </TableToolbar>
        <AppliedFilters :disabled="disabled"/>
        <slot name="selection" />
        <RequestState :loading="loading" :error="error" :has-data="hasData" @retry="refresh?.()"><slot /></RequestState>
        <AddRecordRow v-if="createLabel" :disabled="disabled" :label="createLabel" @create="$emit('create')" />
        <div class="crm-register-footer">
          <p v-if="tableHint" class="crm-table-hint">{{ tableHint }}</p>
          <el-pagination v-if="hasData && pageSize > 0 && (total > pageSize || pageSizes?.length)" :layout="pageSizes?.length?'sizes, prev, pager, next':'prev, pager, next'" :page-sizes="pageSizes" @size-change="$emit('size-change', $event)"
            :current-page="page" :page-size="pageSize" :total="total" @current-change="$emit('page-change', $event)" />
        </div>
      </section>
      <template #detail><slot v-if="detailActive" name="detail" /></template>
    </WorkspaceLayout>
  </div>
</template>
