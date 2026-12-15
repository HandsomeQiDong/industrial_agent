<script setup>
import RowActions from '../../components/common/RowActions.vue'
import AppliedFilters from '../../components/common/AppliedFilters.vue'
import WorkspaceCreate from '../../components/common/WorkspaceCreate.vue'
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import TableToolbar from '../../components/common/TableToolbar.vue'
import { canWrite } from '../../stores/auth.js'
import { Search, Star, StarFilled } from '@element-plus/icons-vue'
import { nextTick, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import OrderEditor from '../../components/OrderEditor.vue'
import OrderWorkspace from '../../components/OrderWorkspace.vue'
import { useRoute, useRouter } from 'vue-router'
import '../../assets/styles/sales-workspace.css'
import AddRecordRow from '../../components/common/AddRecordRow.vue'
import RequestState from '../../components/RequestState.vue'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'

const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const order = usePageQuery('order')
const customer = usePageQuery('customer')
const route = useRoute()
const router = useRouter()
const { data, loading, error, refresh } = useRegister('/api/sales-orders',
  () => ({ keyword: keyword.value, category: category.value, customer: customer.value }), order)
const editorOpen = ref(false)
const editing = ref(null)
const writing = ref(false)
const detailPanel = ref(null)
let revealedOrder = ''
watch([order, () => data.value?.selected], async ([id, selected]) => {
  if (!id) { revealedOrder = ''; return }
  if (!selected || revealedOrder === id) return
  if(selected.order_id!==id){router.replace({query:{...route.query,order:selected.order_id,line:id}});return}
  await nextTick()
  if (order.value !== id) return
  detailPanel.value?.scrollIntoView({ block: 'start' })
  revealedOrder = id
}, { immediate: true })
function statusTone(status) {
  return { '待生产': 'neutral', '生产中': 'info', '待发运': 'warning', '已交付': 'success', '已取消': 'neutral' }[status] || 'neutral'
}
async function openEditor(row = null) {
  if(writing.value)return
  if(row&&!row.items){writing.value=true;try{row=(await axios.get('/api/sales-orders',{params:{selected:row.order_id},timeout:15000})).data.selected;if(!row)throw Error('订单不存在')}catch{ElMessage.error('订单明细读取失败，请刷新后重试');return}finally{writing.value=false}}
  editing.value=row;editorOpen.value=true
}
function saved(id) {
  editorOpen.value = false
  if(id)order.value=id
  refresh(editing.value ? data.value?.page : 1)
  ElMessage.success(id ? '订单已保存：' + id : '订单已保存')
}
async function changeOrder(row, remove = false) {
  if (writing.value) return
  writing.value = true
  try {
    if (remove) {
      await ElMessageBox.confirm('确定删除订单 ' + row.order_id + '？', '删除销售订单',
        { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
      await axios.delete('/api/sales-orders', { data: { order_id: row.order_id, version: row.version } })
      if (order.value === row.order_id) order.value = ''
      ElMessage.success('订单已删除')
    } else {
      await axios.patch('/api/sales-orders', { order_id: row.order_id, version: row.version, is_key_order: !row.is_key_order })
    }
    await refresh()
  } catch (cause) {
    if (cause === 'cancel' || cause === 'close') return
    ElMessage.error(cause.response?.data?.error || '操作失败，请刷新后重试')
    await refresh()
  } finally { writing.value = false }
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,customer})
</script>
<template>
  <div class="crm-workspace sales-orders-workspace">
  <header class="crm-heading">
    <h1>销售订单</h1><WorkspaceCreate  label="新增订单" @create="openEditor()"/>
  </header>
  <OrderEditor v-if="editorOpen" :order="editing" @close="editorOpen = false" @saved="saved" />
  <div class="crm-layout">
    <section class="crm-register" aria-label="订单档案">

      <TableToolbar class="crm-filters" :loading="loading" :refresh="()=>refresh()">
        <div v-if="customer" class="crm-search-field"><span>正在查看关联客户的订单</span><el-button text size="small" @click="customer = ''">显示全部客户</el-button></div>
        <div class="crm-search-field"><label for="sales-order-search">搜索订单</label>
        <el-input id="sales-order-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="订单号、客户或产品" aria-label="搜索订单" /></div>
        <div class="crm-status-field"><label for="sales-order-status">订单状态</label>
        <el-select id="sales-order-status" v-model="category" clearable placeholder="全部状态" aria-label="订单状态">
          <el-option v-for="item in data?.categories" :key="item" :value="item" />
        </el-select></div>
        <ResetFiltersButton :active="filtersActive" :action="resetFilters" />
      <span v-if="data" class="crm-result-count" role="status">{{ keyword || category ? '筛选结果' : '共' }} <b>{{ data.total }}</b> 条订单</span>
        </TableToolbar><AppliedFilters/>
      <RequestState :loading="loading" :error="error" :has-data="Boolean(data)" @retry="refresh()">
        <el-table :data="data?.items" row-key="order_id" :row-class-name="({row}) => row.order_id === order ? 'crm-row-selected' : ''"
          @row-click="row => order = row.order_id">
          <el-table-column label="重点" width="64" align="center"><template #default="{row}">
            <button type="button" class="order-star" :aria-label="'重点订单 ' + row.order_id" :aria-pressed="row.is_key_order"
              :disabled="writing||!canWrite" :title="row.is_key_order ? '取消重点订单' : '设为重点订单'"
              @click.stop="changeOrder(row)"><el-icon aria-hidden="true"><component :is="row.is_key_order ? StarFilled : Star" /></el-icon></button>
          </template></el-table-column>
          <el-table-column label="订单号 / 客户" min-width="210"><template #default="{row}">
            <el-button class="crm-record-link" link type="primary" @click.stop="order = row.order_id">{{ row.order_id }}</el-button>
            <span class="crm-secondary">{{ row.customer }}</span>
          </template></el-table-column>
          <el-table-column label="产品 / 规格" min-width="140"><template #default="{row}"><span>{{ row.product }}</span><span class="crm-secondary">{{ row.product_model || '—' }}</span></template></el-table-column>
          <el-table-column label="订单状态" min-width="110"><template #default="{row}"><span class="crm-status" :data-tone="statusTone(row.status)">{{ row.status }}</span></template></el-table-column>
          <el-table-column label="数量" min-width="90" align="right"><template #default="{row}">{{ row.quantity==null?row.items_count+'项产品':row.quantity+' '+row.unit }}</template></el-table-column>
          <el-table-column label="货款（元）" min-width="130" align="right"><template #default="{row}"><span class="sales-amount">{{ row.amount ?? '未定价' }}</span></template></el-table-column>
          <el-table-column prop="due_date" label="承诺交付" min-width="120" />
          <el-table-column label="销售负责人" min-width="110"><template #default="{row}">{{ row.owner_name || '未分配' }}</template></el-table-column>
          <el-table-column v-if="canWrite" label="操作" width="114" fixed="right"><template #default="{row}">
              <RowActions :label="String(row.order_id || row.product)" :disabled="writing" @command="changeOrder(row,true)">
                <el-button link type="primary" :disabled="writing" @click="openEditor(row)">编辑</el-button>
                <template #menu><el-dropdown-item command="delete"><span class="danger">删除订单</span></el-dropdown-item></template>
              </RowActions>
            </template></el-table-column>
          <template #empty><div class="crm-empty"><h3>{{ keyword || category ? '没有找到匹配的订单' : '还没有销售订单' }}</h3><p>{{ keyword || category ? '试试其他关键词，或重置筛选条件。' : '从下方新增订单，开始维护订单资料。' }}</p></div></template>
        </el-table>
      </RequestState>
      <AddRecordRow label="新增订单" @create="openEditor()" />
        <div class="crm-register-footer">
      <p class="crm-table-hint">左右滑动表格，查看完整资料与操作</p>

      <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
        :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
      </div>
    </section>
    <section v-if="order" ref="detailPanel" class="crm-detail sales-detail" aria-label="订单详情">
      <div class="crm-detail-toolbar"><h2>订单详情</h2><el-button text @click="order = ''">收起</el-button></div>
      <template v-if="data?.selected">
        <OrderWorkspace :key="data.selected.order_id" :order="data.selected" @edit="openEditor" />
      </template>
      <el-skeleton v-else-if="loading" :rows="3" animated aria-label="正在读取订单详情" />
      <el-alert v-else-if="error" :title="error" type="error" :closable="false" />
      <el-empty v-else-if="data" description="未找到该订单" />
    </section>
  </div>
  </div>
</template>
<style scoped>
.order-star { display: inline-flex; justify-content: center; align-items: center; width: 44px; height: 44px; background: transparent; border: 0; border-radius: 6px; color: var(--muted); font-size: 20px; }
.order-star:hover { background: var(--soft); }
.order-star:disabled { opacity: .5; cursor: not-allowed; }
.order-star[aria-pressed="true"] { color: var(--warning); }
</style>
