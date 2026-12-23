<script setup>
import { computed } from 'vue'
import { Search } from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { SALES_STAGES } from '../../config/salesStages.js'
import { formatAmount } from '../../stores/baseData.js'
import ListWorkspace from '../common/ListWorkspace.vue'
import DocumentWorkspace from '../common/DocumentWorkspace.vue'
import ColumnFilter from '../common/ColumnFilter.vue'
import StatusLabel from '../common/StatusLabel.vue'

const props = defineProps({ tracking: Boolean, busy: Boolean, createLabel: String })
defineEmits(['create'])
const title = props.tracking ? '订单跟踪' : '销售订单'
const router = useRouter()
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const selected = props.tracking ? undefined : usePageQuery('selected', { record: true })
const { filtersActive, resetFilters } = useQueryFilterReset({ keyword, category }, {}, () => [
  keyword.value && ['keyword', '搜索', keyword.value],
  category.value && ['category', '订单状态', category.value],
].filter(Boolean))
const { data, loading, error, refresh } = useRegister('/api/sales-orders',
  () => ({ keyword: keyword.value, category: category.value }), selected,
  { retainData: true, page: usePageQuery('page') })
const current = computed(() => selected?.value && data.value?.selected?.order_id === selected.value
  ? data.value.selected : null)
const tones = { 待排产: 'warning', 待发运: 'warning', 已签收: 'success', 已取消: 'muted' }

function open(id) {
  if (props.busy) return
  if (props.tracking) router.push({ name: 'sales-lite.orders', query: { selected: id } })
  else selected.value = id
}
function clickRow(row) {
  if (!window.getSelection()?.toString()) open(row.order_id)
}
defineExpose({ refresh })
</script>

<template>
  <DocumentWorkspace :label="title" :selected="selected" :rows="data?.items" id-key="order_id"
    :ready="Boolean(current)" :busy="busy" :loading="loading" :error="error" @select="open" @retry="refresh()">
    <ListWorkspace :title="title" :register-label="title + '列表'" :loading="loading" :error="error"
      :has-data="Boolean(data)" :total="data?.total" count-unit="张订单" :page="data?.page" :page-size="data?.page_size"
      :refresh="() => refresh()" :disabled="busy" :filters-active="filtersActive" :reset-filters="resetFilters"
      :create-label="createLabel" @create="$emit('create')" @page-change="refresh">
      <template #filters>
        <div class="crm-search-field">
          <label for="lite-order-search">搜索订单</label>
          <el-input id="lite-order-search" v-model="keyword" :prefix-icon="Search" clearable
            placeholder="订单号、客户或产品" aria-label="搜索订单" />
        </div>
        <slot name="filters" />
      </template>
      <el-table :data="data?.items" row-key="order_id" @row-click="clickRow">
        <el-table-column label="订单号 / 客户" min-width="196" :fixed="tracking ? 'left' : false">
          <template #default="{ row }">
            <el-button class="crm-record-link" link type="primary" @click.stop="open(row.order_id)">{{ row.order_id }}</el-button>
            <span class="crm-secondary">{{ row.customer }}</span>
          </template>
        </el-table-column>
        <el-table-column label="产品摘要" min-width="172">
          <template #default="{ row }">{{ row.product }}<span class="crm-secondary">{{ row.product_model }}</span></template>
        </el-table-column>
        <el-table-column label="订单状态" min-width="116">
          <template v-if="!tracking" #header>
            <ColumnFilter label="订单状态" :model-value="category" :options="SALES_STAGES"
              :allow-empty="false" @apply="category = $event.value" />
          </template>
          <template #default="{ row }"><StatusLabel :tone="tones[row.status]">{{ row.status }}</StatusLabel></template>
        </el-table-column>
        <el-table-column prop="due_date" label="承诺交付" min-width="124" />
        <template v-if="tracking">
          <el-table-column prop="estimated_delivery_date" label="预计交付" min-width="124" />
          <el-table-column prop="actual_delivery_date" label="实际交付" min-width="124" />
        </template>
        <el-table-column label="含税总额（元）" min-width="138" align="right">
          <template #default="{ row }"><span class="sales-amount">{{ formatAmount(row.grand_total) }}</span></template>
        </el-table-column>
        <template #empty>{{ filtersActive ? '没有符合条件的订单' : '暂无销售订单' }}</template>
      </el-table>
    </ListWorkspace>
    <template #document>
      <slot v-if="current" name="document" :order="current" :disabled="busy || loading || !!error" />
    </template>
  </DocumentWorkspace>
</template>
