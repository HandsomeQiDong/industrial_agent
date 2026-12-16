<script setup>
// Reference-only, not registered as a route. Parent supplies real data and actions.
import DocumentWorkspace from '../components/common/DocumentWorkspace.vue'
import ListWorkspace from '../components/common/ListWorkspace.vue'
import ColumnFilter from '../components/common/ColumnFilter.vue'
import StatusLabel from '../components/common/StatusLabel.vue'
import { Search } from '@element-plus/icons-vue'
import { canWrite } from '../stores/auth.js'
import { useId } from 'vue'

defineProps({
  title: { type: String, required: true },
  data: Object,
  selectedId: String,
  loading: Boolean,
  error: String,
  keyword: String,
  status: String,
  statuses: Array,
  filtersActive: Boolean,
  refresh: { type: Function, required: true },
  resetFilters: { type: Function, required: true },
  exportAction: Function,
  exporting: Boolean,
  deleting: Boolean
})
defineEmits(['update:keyword', 'filter-status', 'select', 'edit', 'delete', 'create', 'page-change'])
const searchId = useId()
</script>

<template>
  <slot name="dialogs" />
  <DocumentWorkspace record :label="title" :selected="selectedId" id-key="id" :rows="data?.items"
    :ready="Boolean(selectedId && data?.selected?.id===selectedId)" :loading="loading" :error="error"
    @select="id=>$emit('select', id ? data.items.find(row=>row.id===id) : null)" @retry="refresh()">
  <ListWorkspace :title="title" :register-label="title+'档案'" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" :page="data?.page" :page-size="data?.page_size"
    :refresh="refresh" :export-action="exportAction" :disabled="exporting" :export-disabled="!data || Boolean(error)"
    :filters-active="filtersActive" :reset-filters="resetFilters" create-label="新增记录"
    @create="$emit('create')" @page-change="$emit('page-change', $event)">
    <template #filters>
      <div class="crm-search-field"><label :for="searchId">搜索记录</label>
        <el-input :id="searchId" :model-value="keyword" :prefix-icon="Search" clearable placeholder="名称或编号"
          @update:model-value="$emit('update:keyword', $event)" />
      </div>
    </template>
    <!-- Replace these neutral column keys with the real API contract; no fake rows. -->
    <el-table :data="data?.items" row-key="id" @row-click="row=>$emit('select', row)">
      <el-table-column label="名称 / 编号" min-width="240"><template #default="{row}">
        <el-button link class="crm-record-link" @click.stop="$emit('select', row)">{{row.name}}</el-button>
        <span class="crm-secondary">{{row.code}}</span>
      </template></el-table-column>
      <el-table-column label="状态" min-width="140">
        <template #header><ColumnFilter label="状态" :model-value="status" :options="statuses" @apply="$emit('filter-status', $event)" /></template>
        <template #default="{row}"><StatusLabel>{{row.status || '—'}}</StatusLabel></template>
      </el-table-column>
      <el-table-column v-if="canWrite" label="操作" width="124" fixed="right"><template #default="{row}">
        <el-button link type="primary" @click.stop="$emit('edit', row)">编辑</el-button>
        <el-button link type="danger" :disabled="deleting" @click.stop="$emit('delete', row)">删除</el-button>
      </template></el-table-column>
      <template #empty><div class="crm-empty"><h3>{{filtersActive?'没有找到匹配记录':'暂无记录'}}</h3>
        <p>{{filtersActive?'调整条件或重置筛选。':canWrite?'从下方新增记录。':'请联系具有维护权限的人员。'}}</p>
      </div></template>
    </el-table>
  </ListWorkspace>
  <template #document>
    <header class="document-title">
      <h2>{{data.selected.name}}</h2><StatusLabel>{{data.selected.status}}</StatusLabel>
      <span class="crm-secondary">{{data.selected.code}}</span>
      <div class="workspace-actions">
        <el-button v-if="canWrite" :disabled="loading||!!error" @click="$emit('edit',data.selected)">编辑</el-button>
      </div>
    </header>
    <slot name="facts" :record="data.selected" />
  </template>
  </DocumentWorkspace>
</template>
