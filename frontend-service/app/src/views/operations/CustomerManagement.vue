<script setup>
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import TableToolbar from '../../components/common/TableToolbar.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { canWrite } from '../../stores/auth.js'
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import '../../assets/styles/sales-workspace.css'
import AddRecordRow from '../../components/common/AddRecordRow.vue'
import RequestState from '../../components/RequestState.vue'
import CustomerEditor from '../../components/CustomerEditor.vue'
import { customerGroups, customerStatuses } from '../../config/customers.js'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const industry = usePageQuery('industry'), industryEmpty = usePageQuery('industry_empty')
const contact = usePageQuery('contact'), contactEmpty = usePageQuery('contact_empty')
const owner = usePageQuery('owner'), ownerEmpty = usePageQuery('owner_empty')
const customerId = usePageQuery('customer')
const route = useRoute()
const router = useRouter()
const filters=()=>({keyword:keyword.value,category:category.value,industry:industry.value,industry_empty:industryEmpty.value,
  contact:contact.value,contact_empty:contactEmpty.value,owner:owner.value,owner_empty:ownerEmpty.value})
// Retain the table headings during requests so column-filter keyboard focus survives.
const { data, loading, error, refresh } = useRegister('/api/customers',filters,customerId,{retainData:true})
function applyColumnFilter(key,{value,empty}){
  const query={...route.query,[key]:value||undefined}
  if(key!=='category')query[key+'_empty']=empty?'1':undefined
  delete query.page
  return router.replace({query})
}
const editorOpen = ref(false)
const editing = ref(null)
const deleting = ref(false)
const registerPanel = ref(null)
const detailPanel = ref(null)
const exporting = ref(false)
let exportRequest
onBeforeUnmount(() => exportRequest?.abort())
async function exportCustomers() {
  if (exporting.value) return
  exporting.value = true
  exportRequest = new AbortController()
  // Capture filters at the click; later edits do not change this export's scope.
  const params = filters()
  try {
    const response = await axios.get('/api/customers/export', {
      params, responseType: 'blob', signal: exportRequest.signal, timeout: 120000
    })
    if (!response.headers['content-type']?.startsWith('text/csv')) throw Error('客户导出响应无效，请确认前后端版本一致')
    const disposition = response.headers['content-disposition'] || ''
    const encoded = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
    const filename = encoded ? decodeURIComponent(encoded) : '客户资料.csv'
    const url = URL.createObjectURL(response.data)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = filename.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_')
    document.body.append(anchor)
    anchor.click()
    anchor.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    ElMessage.success('客户资料已导出')
  } catch (cause) {
    if (axios.isCancel(cause)) return
    let message = cause.message || '客户导出失败，请稍后重试'
    if (cause.response?.data instanceof Blob) {
      try { message = JSON.parse(await cause.response.data.text()).error || message } catch { /* Use the fallback message. */ }
    }
    ElMessage.error(message)
  } finally { exporting.value = false }
}
watch(customerId, async id => {
  if (!id) return
  await nextTick()
  const detail = detailPanel.value
  const register = registerPanel.value
  if (detail && register && detail.getBoundingClientRect().top > register.getBoundingClientRect().bottom) {
    detail.scrollIntoView({ block: 'start' })
  }
}, { immediate: true })
function edit(row = null) { editing.value = row; editorOpen.value = true }
async function saved() {
  editorOpen.value = false
  await refresh(editing.value ? data.value?.page : 1)
  ElMessage.success('客户资料已保存')
}
async function remove(row) {
  if (deleting.value) return
  deleting.value = true
  try {
    await ElMessageBox.confirm('确认删除客户「' + row.customer_name + '」？', '删除客户',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' })
    await axios.delete('/api/customers', { data: { customer_id: row.customer_id, version: row.version } })
    if (customerId.value === row.customer_id) customerId.value = ''
    await refresh()
    ElMessage.success('客户已删除')
  } catch (cause) {
    if (cause === 'cancel' || cause === 'close') return
    ElMessage.error(cause.response?.data?.error || '删除失败，请刷新后重试')
    await refresh()
  } finally { deleting.value = false }
}
function time(value) { return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) }
function statusTone(status) {
  return { '潜在客户': 'info', '合作客户': 'success', '暂停合作': 'warning', '流失客户': 'neutral' }[status] || 'neutral'
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,industry,industry_empty:industryEmpty,contact,contact_empty:contactEmpty,owner,owner_empty:ownerEmpty})
</script>
<template>
  <div class="crm-workspace">
    <header class="crm-heading">
      <div><h1>客户管理</h1></div>
    </header>
    <CustomerEditor v-if="editorOpen" :customer="editing" @close="editorOpen = false" @saved="saved" />
    <div class="crm-layout" :class="{'with-selection': customerId}">
      <section ref="registerPanel" class="crm-register" aria-label="客户档案">

        <TableToolbar class="crm-filters" :loading="loading" :refresh="()=>refresh()" :export-action="exportCustomers" :disabled="exporting" :export-disabled="!data || Boolean(error)">
          <div class="crm-search-field">
            <label for="crm-search">搜索客户</label>
            <el-input id="crm-search" v-model="keyword" :prefix-icon="Search" placeholder="客户名称、编号或联系人" clearable />
          </div>
          <ResetFiltersButton :active="filtersActive" :action="resetFilters" :disabled="exporting"/>
        <span v-if="data" class="crm-result-count" role="status">{{ filtersActive ? '筛选结果' : '共' }} <b>{{ data.total }}</b> 位客户</span>
        </TableToolbar>
        <RequestState :loading="loading" :error="error" :has-data="Boolean(data)" @retry="refresh()">
          <el-table :data="data?.items" row-key="customer_id" :row-class-name="({row}) => row.customer_id === customerId ? 'crm-row-selected' : ''"
            @row-click="row => customerId = row.customer_id">
            <el-table-column label="客户名称 / 编号" min-width="240"><template #default="{row}">
              <el-button class="crm-customer-name" link type="primary" @click.stop="customerId = row.customer_id">{{ row.customer_name }}</el-button>
              <span class="crm-secondary crm-customer-code">{{ row.customer_code }}</span>
            </template></el-table-column>
            <el-table-column label="客户阶段" min-width="140"><template #header><ColumnFilter label="客户阶段" :model-value="category" :options="customerStatuses" @apply="value=>applyColumnFilter('category',value)"/></template><template #default="{row}">
              <span class="crm-status" :data-tone="statusTone(row.status)">{{ row.status || '—' }}</span>
            </template></el-table-column>
            <el-table-column label="行业" min-width="120"><template #header><ColumnFilter label="行业" :model-value="industry" :empty="industryEmpty==='1'" placeholder="输入行业关键词" @apply="value=>applyColumnFilter('industry',value)"/></template><template #default="{row}">{{ row.industry || '—' }}</template></el-table-column>
            <el-table-column label="主要联系人 / 电话" min-width="190"><template #header><ColumnFilter label="主要联系人 / 电话" :model-value="contact" :empty="contactEmpty==='1'" placeholder="输入联系人姓名或电话" empty-label="姓名和电话均未填写" @apply="value=>applyColumnFilter('contact',value)"/></template><template #default="{row}">
              <span class="crm-contact-name">{{ row.contact_name || '—' }}</span>
              <span class="crm-secondary">{{ row.phone || '—' }}</span>
            </template></el-table-column>
            <el-table-column label="销售负责人" min-width="140"><template #header><ColumnFilter label="销售负责人" :model-value="owner" :empty="ownerEmpty==='1'" placeholder="输入负责人姓名" empty-label="未分配" @apply="value=>applyColumnFilter('owner',value)"/></template><template #default="{row}">{{ row.owner_name || '未分配' }}</template></el-table-column>
            <el-table-column v-if="canWrite" label="操作" width="124" fixed="right"><template #default="{row}">
              <el-button link type="primary" @click.stop="edit(row)">编辑</el-button>
              <el-button link type="danger" :disabled="deleting" @click.stop="remove(row)">删除</el-button>
            </template></el-table-column>
            <template #empty>
              <div class="crm-empty">
                <h3>{{ filtersActive ? '没有找到匹配的客户' : '还没有客户档案' }}</h3>
                <p>{{ filtersActive ? '试试其他关键词，或重置筛选条件。' : '从下方新增客户，开始维护客户资料。' }}</p>
              </div>
            </template>
          </el-table>
        </RequestState>
        <AddRecordRow label="新增客户" @create="edit()" />
        <div class="crm-register-footer">
          <p class="crm-table-hint">左右滑动表格，查看完整资料与操作</p>

          <el-pagination v-if="data && data.total > data.page_size" layout="prev, pager, next"
            :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
        </div>
      </section>
      <section v-if="customerId" ref="detailPanel" class="crm-detail" aria-label="客户详情">
        <div class="crm-detail-toolbar"><h2>客户详情</h2><el-button text @click="customerId = ''">收起</el-button></div>
        <template v-if="data?.selected">
          <div class="crm-detail-identity">
            <div><h3>{{ data.selected.customer_name }}</h3><span class="crm-secondary">{{ data.selected.customer_code }}</span></div>
            <el-button v-if="canWrite" @click="edit(data.selected)">编辑客户</el-button>
          </div>
          <div class="crm-detail-groups">
            <p><router-link :to="{name:'sales.quotes',query:{customer:data.selected.customer_id}}">关联报价 →</router-link> · <router-link :to="{name:'sales.orders',query:{customer:data.selected.customer_id}}">关联订单 →</router-link></p>
            <section v-for="group in customerGroups" :key="group.title" class="crm-detail-group">
              <h3>{{ group.title }}</h3>
              <dl>
                <div v-for="field in group.fields" :key="field.key"><dt>{{ field.label }}</dt><dd>{{ data.selected[field.key] === '' || data.selected[field.key] == null ? '—' : data.selected[field.key] }}</dd></div>
              </dl>
            </section>
          </div>
          <div class="crm-detail-meta">
            <span v-if="data.selected.created_at">创建于 {{ time(data.selected.created_at) }}</span>
            <span v-if="data.selected.updated_at">更新于 {{ time(data.selected.updated_at) }}</span>
          </div>
        </template>
        <el-skeleton v-else-if="loading" :rows="3" animated aria-label="正在读取客户详情" />
        <el-alert v-else-if="error" :title="error" type="error" :closable="false" />
        <el-empty v-else-if="data" description="未找到该客户" />
      </section>
    </div>
  </div>
</template>
