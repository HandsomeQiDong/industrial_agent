<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import RowActions from '../../components/common/RowActions.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { canSell as canWrite } from '../../stores/auth.js'
import { Search, Star, StarFilled } from '@element-plus/icons-vue'
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import OrderEditor from '../../components/OrderEditor.vue'
import OrderWorkspace from '../../components/OrderWorkspace.vue'
import { useRoute, useRouter } from 'vue-router'
import '../../assets/styles/sales-workspace.css'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRegister } from '../../composables/useRegister.js'

const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const order = usePageQuery('order', { record:true, clear:['line','tab'] })
const customer = usePageQuery('customer')
const route = useRoute()
const router = useRouter()
const { data, loading, error, refresh } = useRegister('/api/sales-orders',
  () => ({ keyword: keyword.value, category: category.value, customer: customer.value }), order, {retainData:true})
const editorOpen = ref(false)
const editing = ref(null)
const writing = ref(false)
async function exportOrders(){
 if(writing.value)return
 writing.value=true
 try{
  const {data:blob}=await axios.get('/api/sales-orders',{params:{export:1,keyword:keyword.value,customer:customer.value,category:category.value},responseType:'blob',timeout:30000})
  const link=document.createElement('a')
  link.href=URL.createObjectURL(blob);link.download='销售订单.csv';link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }catch{ElMessage.error('订单导出失败，请重试')}finally{writing.value=false}
}
const current = computed(() => data.value?.selected?.order_id === order.value ? data.value.selected : null)
// 历史链接可能使用订单明细 ID，等本次查询完成后再定位所属订单。
watch(data, result => {
  const selected = result?.selected
  if (order.value && selected && selected.order_id !== order.value) {
    router.replace({query:{...route.query,order:selected.order_id,line:order.value}})
  }
})
function selectOrder(id) {
  order.value = id
}
function statusTone(status) {
  return { '已签收':'success','已发运':'info','待排产':'neutral','已排产':'info', '生产中': 'info', '待发运': 'warning', '已取消': 'neutral' }[status] || 'neutral'
}
async function openEditor(row = null) {
  if(writing.value)return
  if(row&&!row.items){writing.value=true;try{row=(await axios.get('/api/sales-orders',{params:{selected:row.order_id},timeout:15000})).data.selected;if(!row)throw Error('订单不存在')}catch{ElMessage.error('订单明细读取失败，请刷新后重试');return}finally{writing.value=false}}
  editing.value=row;editorOpen.value=true
}
function saved(id) {
  editorOpen.value = false
  if (id && id !== order.value) selectOrder(id)
  else refresh()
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
  <DocumentWorkspace label="销售订单" variant="sales-order" :selected="order" :rows="data?.items" id-key="order_id"
    :ready="Boolean(current)" :busy="writing" :loading="loading" :error="error" @select="selectOrder" @retry="refresh()">
<ListWorkspace :export-action="exportOrders" title="销售订单" register-label="订单档案" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" count-unit="条订单" :page="data?.page" :page-size="data?.page_size"
    :refresh="()=>refresh()" :disabled="writing || editorOpen" :filters-active="filtersActive" :reset-filters="resetFilters"
    :create-label="canWrite?'新增订单':undefined" @create="openEditor()" @page-change="refresh">
    <template #filters>
      <div v-if="customer" class="crm-search-field"><span>正在查看关联客户的订单</span><el-button text size="small" @click="customer = ''">显示全部客户</el-button></div>
        <div class="crm-search-field"><label for="sales-order-search">搜索订单</label>
        <el-input id="sales-order-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="订单号、客户或产品" aria-label="搜索订单" /></div>
    </template>

    <el-table :data="data?.items" row-key="order_id" :row-class-name="({row}) => row.order_id === order ? 'crm-row-selected' : ''"
          @row-click="row => selectOrder(row.order_id)">
          <el-table-column label="重点" width="64" align="center"><template #default="{row}">
            <button type="button" class="order-star" :aria-label="'重点订单 ' + row.order_id" :aria-pressed="row.is_key_order"
              :disabled="writing||!canWrite" :title="row.is_key_order ? '取消重点订单' : '设为重点订单'"
              @click.stop="changeOrder(row)"><el-icon aria-hidden="true"><component :is="row.is_key_order ? StarFilled : Star" /></el-icon></button>
          </template></el-table-column>
          <el-table-column label="订单号 / 客户" min-width="210"><template #default="{row}">
            <el-button class="crm-record-link" link type="primary" @click.stop="selectOrder(row.order_id)">{{ row.order_id }}</el-button>
            <span class="crm-secondary">{{ row.customer }}</span>
          </template></el-table-column>
          <el-table-column label="产品 / 规格" min-width="140"><template #default="{row}"><span>{{ row.product }}</span><span class="crm-secondary">{{ row.product_model || '—' }}</span></template></el-table-column>
          <el-table-column label="订单状态" min-width="110">
          <template #header><ColumnFilter label="订单状态" :model-value="category" :options="data?.categories||[]" :allow-empty="false" @apply="category=$event.value"/></template><template #default="{row}"><span class="crm-status" :data-tone="statusTone(row.status)">{{ row.status }}</span></template></el-table-column>
          <el-table-column label="数量" min-width="90" align="right"><template #default="{row}">{{ row.quantity==null?row.items_count+'项产品':row.quantity+' '+row.unit }}</template></el-table-column>
          <el-table-column label="含税总额（元）" min-width="140" align="right"><template #default="{row}">{{row.grand_total??'—'}}</template></el-table-column>
          <el-table-column label="未税货款（元）" min-width="130" align="right"><template #default="{row}"><span class="sales-amount">{{row.pricing_mode==='legacy'?'历史货款 ':''}}{{ row.amount ?? '未定价' }}</span></template></el-table-column>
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
  </ListWorkspace>
  <template #document>
    <OrderWorkspace v-if="current" :key="current.order_id" :order="current" :disabled="loading || writing || Boolean(error)" @edit="openEditor" @updated="refresh()" />
  </template>
  </DocumentWorkspace>
  <OrderEditor v-if="editorOpen" :order="editing" @close="editorOpen = false" @saved="saved" />
  </div>
</template>
<style scoped>
.order-star { display: inline-flex; justify-content: center; align-items: center; width: 44px; height: 44px; background: transparent; border: 0; border-radius: 6px; color: var(--muted); font-size: 20px; }
.order-star:hover { background: var(--soft); }
.order-star:disabled { opacity: .5; cursor: not-allowed; }
.order-star[aria-pressed="true"] { color: var(--warning); }
</style>
