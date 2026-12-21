<script setup>
import RowActions from '../../components/common/RowActions.vue'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { canSell as canWrite } from '../../stores/auth.js'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import CopyText from '../../components/common/CopyText.vue'
import SalesAccount from '../../components/SalesAccount.vue'
import CustomerImport from '../../components/CustomerImport.vue'
import CustomerBusinessRecords from '../../components/CustomerBusinessRecords.vue'
import {formatAmount} from '../../stores/baseData.js'
import {hasValue,customerAddress,websiteHref,contactHref,openCustomerFromRow} from '../../utils/customerDetails.js'
import { Search, Plus } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import CustomerEditor from '../../components/CustomerEditor.vue'
import { customerGroups, customerStatuses } from '../../config/customers.js'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
const pageQuery=usePageQuery('page'),sizeQuery=usePageQuery('page_size'),sortQuery=usePageQuery('sort')
const pageSize=computed(()=>[20,50,100].includes(Number(sizeQuery.value))?Number(sizeQuery.value):50)
const sort=computed(()=>['name_asc','name_desc'].includes(sortQuery.value)?sortQuery.value:'updated_desc')
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const industry = usePageQuery('industry'), industryEmpty = usePageQuery('industry_empty')
const contact = usePageQuery('contact'), contactEmpty = usePageQuery('contact_empty')
const owner = usePageQuery('owner'), ownerEmpty = usePageQuery('owner_empty')
const customerId = usePageQuery('customer', { record:true })
const route = useRoute()
const router = useRouter()
const filters=()=>({keyword:keyword.value,category:category.value,industry:industry.value,industry_empty:industryEmpty.value,
  contact:contact.value,contact_empty:contactEmpty.value,owner:owner.value,owner_empty:ownerEmpty.value,page_size:pageSize.value,sort:sort.value})
// Retain the table headings during requests so column-filter keyboard focus survives.
const { data, loading, error, refresh } = useRegister('/api/customers',filters,customerId,{retainData:true,page:pageQuery})
function applyColumnFilter(key,{value,empty}){
  const query={...route.query,[key]:value||undefined}
  if(key!=='category')query[key+'_empty']=empty?'1':undefined
  delete query.page
  return router.replace({query})
}
const editorOpen = ref(false)
const editing = ref(null)
const deleting = ref(false)
const detail = computed(() => data.value?.selected?.customer_id === customerId.value ? data.value.selected : null)
const activeTab=ref('overview'),recordCounts=ref({}),focusField=ref('')
watch(customerId,()=>{recordCounts.value={}})
const countLabel=kind=>recordCounts.value[kind]??detail.value?.[kind==='quotes'?'quotation_count':'order_count']??'…'
function recordTotal(kind,value){if(value.customerId===customerId.value)recordCounts.value={...recordCounts.value,[kind]:value.total}}
const fields=customerGroups.flatMap(group=>group.fields)
const profileFields=computed(()=>fields.filter(field=>['short_name','tax_id','industry','source','website','annual_revenue','employee_count'].includes(field.key)&&hasValue(detail.value?.[field.key])).map(field=>({...field,wide:!['money','number'].includes(field.type)&&String(detail.value[field.key]).length>24})))
const extraAddresses=computed(()=>[['billing_address','账单地址'],['shipping_address','收货地址']].filter(([key])=>hasValue(detail.value?.[key])))
const businessFields=computed(()=>fields.filter(field=>['payment_terms','credit_limit','remark'].includes(field.key)&&hasValue(detail.value?.[field.key])))
const address=computed(()=>customerAddress(detail.value||{}))
function fieldValue(field){const value=detail.value[field.key];return field.type==='money'?formatAmount(value):field.key==='employee_count'?new Intl.NumberFormat('zh-CN').format(Number(value)):value}
function rowClick(row,column,event){if(openCustomerFromRow(event,window.getSelection()?.toString()||''))customerId.value=row.customer_id}
function nameClick(row){if(!window.getSelection()?.toString().trim())customerId.value=row.customer_id}
function sortChanged({order}){sortQuery.value=order==='ascending'?'name_asc':order==='descending'?'name_desc':''}
function sizeChanged(value){return router.replace({query:{...route.query,page_size:String(value),page:undefined}})}
function newQuote(){if(canWrite.value&&detail.value&&!loading.value&&!error.value)router.push({name:'sales.quotes',query:{customer:customerId.value,create:'1'}})}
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
function edit(row = null,field='') { if(!canWrite.value)return;editing.value = row; focusField.value=field; editorOpen.value = true }
async function saved() {
  editorOpen.value = false
  await refresh(editing.value ? data.value?.page : 1)
  ElMessage.success('客户资料已保存')
}
async function remove(row) {
  if (!canWrite.value || deleting.value) return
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
  <CustomerEditor v-if="editorOpen" :customer="editing" :focus-field="focusField" @close="editorOpen = false" @saved="saved" />
  <DocumentWorkspace record variant="customer" label="客户" :selected="customerId" :rows="data?.items" id-key="customer_id"
  :ready="Boolean(detail)" :loading="loading" :error="error" :busy="deleting" @select="customerId=$event" @retry="refresh()">
  <ListWorkspace title="客户管理" register-label="客户档案"
    :loading="loading" :error="error" :has-data="Boolean(data)" :total="data?.total" count-unit="位客户"
    :page="data?.page" :page-size="data?.page_size" :page-sizes="[20,50,100]" @size-change="sizeChanged" :refresh="()=>refresh()"
    :export-action="exportCustomers" :disabled="exporting" :export-disabled="!data || Boolean(error)"
    :filters-active="filtersActive" :reset-filters="resetFilters" :create-label="canWrite?'新增客户':undefined"
    @create="edit()" @page-change="refresh">
    <template #toolbar-actions><CustomerImport v-if="canWrite" @saved="refresh()"/></template>
    <template #filters>
          <div class="crm-search-field">
            <label for="crm-search">搜索客户</label>
            <el-input id="crm-search" v-model="keyword" :prefix-icon="Search" placeholder="客户名称、编号或联系人" clearable />
          </div>
    </template>
          <el-table class="customer-register-table" :data="data?.items" row-key="customer_id" :default-sort="sort==='updated_desc'?{}:{prop:'customer_name',order:sort==='name_asc'?'ascending':'descending'}" @sort-change="sortChanged" :row-class-name="({row}) => row.customer_id === customerId ? 'crm-row-selected' : ''"
            @row-click="rowClick">
            <el-table-column prop="customer_name" label="客户名称 / 编号" sortable="custom" min-width="240"><template #default="{row}">
              <el-button class="crm-customer-name" link type="primary" @click.stop="nameClick(row)">{{ row.customer_name }}</el-button>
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
            <el-table-column v-if="canWrite" label="操作" width="64" fixed="right"><template #default="{row}">
              <RowActions :label="row.customer_name" :disabled="deleting" @command="command=>command==='delete'?remove(row):edit(row)">
                <template #menu><el-dropdown-item command="edit">编辑客户</el-dropdown-item><el-dropdown-item command="delete" divided><span class="danger">删除客户</span></el-dropdown-item></template>
              </RowActions>
            </template></el-table-column>
            <template #empty>
              <div class="crm-empty">
                <h3>{{ filtersActive ? '没有找到匹配的客户' : '还没有客户档案' }}</h3>
                <p>{{ filtersActive ? '试试其他关键词，或重置筛选条件。' : canWrite?'从下方新增客户，开始维护客户资料。':'暂无客户档案，请联系具有客户维护权限的人员新增。' }}</p>
              </div>
            </template>
          </el-table>
  </ListWorkspace>
  <template #document>
    <header class="customer-summary">
      <div class="customer-identity"><div class="customer-name-line"><h1>{{detail.customer_name}}</h1><span class="crm-status" :data-tone="statusTone(detail.status)">{{detail.status}}</span></div>
      <p><span>客户编号 {{detail.customer_code}}</span><span>销售负责人 {{detail.owner_name||'未分配'}}</span></p></div>
      <div class="customer-summary-actions" v-if="canWrite"><el-button :disabled="loading||!!error" @click="edit(detail)">编辑客户</el-button><el-button type="primary" :icon="Plus" :disabled="loading||!!error" @click="newQuote">新建报价</el-button></div>
    </header>
    <el-tabs class="customer-tabs" v-model="activeTab" stretch aria-label="客户业务资料">
      <el-tab-pane label="客户概览" name="overview">
        <div class="customer-overview">
          <section class="customer-info-card customer-profile" aria-labelledby="customer-profile-title"><h2 id="customer-profile-title">客户资料</h2>
            <dl v-if="profileFields.length" class="customer-fields"><div v-for="field in profileFields" :key="field.key" :class="{wide:field.wide}"><dt>{{field.label}}</dt><dd><CopyText v-if="field.key==='tax_id'" :value="detail[field.key]" label="税号"/><a v-else-if="field.key==='website'&&websiteHref(detail.website)" :href="websiteHref(detail.website)" target="_blank" rel="noopener noreferrer">{{detail.website}}</a><template v-else>{{fieldValue(field)}}</template></dd></div></dl><p v-else class="muted customer-empty">未填写客户资料</p>
          </section>
          <section class="customer-info-card customer-contact" aria-labelledby="customer-contact-title"><h2 id="customer-contact-title">主要联系人</h2>
            <p v-if="hasValue(detail.contact_name)||hasValue(detail.contact_title)" class="customer-contact-person"><strong v-if="hasValue(detail.contact_name)">{{detail.contact_name}}</strong><span v-if="hasValue(detail.contact_title)">{{detail.contact_title}}</span></p>
            <dl class="customer-fields"><div v-if="hasValue(detail.phone)" class="wide"><dt>联系电话</dt><dd><CopyText :value="detail.phone" label="联系电话" :href="contactHref('phone',detail.phone)"/></dd></div><div v-if="hasValue(detail.email)" class="wide"><dt>电子邮箱</dt><dd><CopyText :value="detail.email" label="电子邮箱" :href="contactHref('email',detail.email)"/></dd></div></dl>
            <el-button v-if="!hasValue(detail.phone)&&canWrite" link type="primary" :icon="Plus" @click="edit(detail,'phone')">补充电话</el-button><p v-else-if="!hasValue(detail.phone)&&!hasValue(detail.email)" class="muted customer-empty">未填写联系方式</p>
          </section>
          <section class="customer-info-card customer-wide" aria-labelledby="customer-address-title"><div class="customer-card-heading"><h2 id="customer-address-title">地址信息</h2><template v-if="!address&&!hasValue(detail.billing_address)&&!hasValue(detail.shipping_address)&&!hasValue(detail.postal_code)"><span class="muted">未填写</span><el-button v-if="canWrite" link type="primary" :icon="Plus" @click="edit(detail,'address')">补充</el-button></template></div>
            <dl v-if="address||hasValue(detail.postal_code)||hasValue(detail.billing_address)||hasValue(detail.shipping_address)" class="customer-fields"><div v-if="address" class="wide"><dt>详细地址</dt><dd><CopyText :value="address" label="详细地址"/></dd></div><div v-if="hasValue(detail.postal_code)"><dt>邮政编码</dt><dd>{{detail.postal_code}}</dd></div><div v-for="[key,label] in extraAddresses" :key="key" class="wide"><dt>{{label}}</dt><dd><CopyText :value="detail[key]" :label="label"/></dd></div></dl>
          </section>
          <section class="customer-info-card customer-wide" aria-labelledby="customer-business-title"><div class="customer-card-heading"><h2 id="customer-business-title">商务信息</h2><template v-if="!businessFields.length"><span class="muted">未填写</span><el-button v-if="canWrite" link type="primary" :icon="Plus" @click="edit(detail,'payment_terms')">补充</el-button></template></div>
            <dl v-if="businessFields.length" class="customer-fields"><div v-for="field in businessFields" :key="field.key" :class="{wide:field.key==='remark'}"><dt>{{field.label}}</dt><dd>{{fieldValue(field)}}</dd></div></dl>
          </section>
        </div>
      </el-tab-pane>
      <el-tab-pane label="跟进与收款" name="follow" lazy><SalesAccount :key="customerId" customer :id="customerId" @quote="newQuote"/></el-tab-pane>
      <el-tab-pane :label="'报价记录（'+countLabel('quotes')+'）'" name="quotes" lazy><CustomerBusinessRecords :customer-id="customerId" kind="quotes" :active="activeTab==='quotes'" @total="recordTotal('quotes',$event)"/></el-tab-pane>
      <el-tab-pane :label="'销售订单（'+countLabel('orders')+'）'" name="orders" lazy><CustomerBusinessRecords :customer-id="customerId" kind="orders" :active="activeTab==='orders'" @total="recordTotal('orders',$event)"/></el-tab-pane>
    </el-tabs>
    <footer class="customer-management-meta"><span v-if="detail.created_at">创建于 {{time(detail.created_at)}}</span><span v-if="detail.created_by">创建人 {{detail.created_by}}</span><span v-if="detail.updated_at">更新于 {{time(detail.updated_at)}}</span><span v-if="detail.updated_by">修改人 {{detail.updated_by}}</span></footer>
  </template>
  </DocumentWorkspace>
</template>

<style scoped>
.customer-summary{display:flex;align-items:flex-start;justify-content:space-between;gap:20px;margin:8px 0 20px;min-width:0}.customer-identity{min-width:0}.customer-name-line{display:flex;align-items:center;flex-wrap:wrap;gap:10px}.customer-name-line h1{font-size:24px;line-height:1.4;font-weight:650;margin:0;overflow-wrap:anywhere;min-width:0}.customer-identity p{display:flex;flex-wrap:wrap;gap:8px 24px;margin:8px 0 0;color:var(--muted);font-size:13px}.customer-summary-actions{display:flex;flex:none;gap:8px}.customer-summary-actions .el-button+.el-button{margin:0}.customer-tabs{min-width:0}.customer-tabs :deep(.el-tabs__header){margin:0 0 16px}.customer-tabs :deep(.el-tabs__item){font-size:14px}.customer-overview{display:grid;grid-template-columns:minmax(0,11fr) minmax(0,9fr);gap:16px;align-items:start}.customer-info-card{background:var(--surface);border:1px solid var(--edge);border-radius:12px;padding:20px;min-width:0}.customer-info-card h2{font-size:16px;font-weight:600;line-height:24px;margin:0}.customer-wide{grid-column:1/-1}.customer-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px 24px;margin:16px 0 0}.customer-fields>div{min-width:0}.customer-fields .wide{grid-column:1/-1}.customer-fields>div:empty{display:none}.customer-fields dt{font-size:13px;color:var(--muted);margin:0 0 5px}.customer-fields dd{font-size:14px;line-height:1.6;overflow-wrap:anywhere;white-space:pre-wrap;margin:0}.customer-fields a{color:var(--accent);text-decoration:underline;text-underline-offset:3px}.customer-contact-person{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px;margin:18px 0 0;overflow-wrap:anywhere}.customer-contact-person strong{font-size:18px;font-weight:600}.customer-contact-person span{color:var(--muted);font-size:13px}.customer-card-heading{display:flex;align-items:center;flex-wrap:wrap;gap:12px}.customer-card-heading>.muted{font-size:13px}.customer-empty{font-size:13px;margin:12px 0 0}.customer-management-meta{display:flex;flex-wrap:wrap;gap:8px 24px;margin:20px 0 8px;color:var(--muted);font-size:12px}.customer-register-table :deep(.el-table__body .el-table__row){cursor:pointer}.customer-register-table :deep(.el-table__body tr:hover>td.el-table__cell){background:var(--hover)}.customer-register-table :deep(.crm-customer-name){font-weight:600;color:var(--text);max-width:100%;white-space:normal;text-align:left;line-height:1.5;user-select:text}.customer-register-table :deep(.crm-customer-code){font-size:12px}.customer-register-table :deep(.cell){overflow-wrap:anywhere}
@container (max-width:800px){.customer-overview{grid-template-columns:1fr}.customer-summary{flex-wrap:wrap}.customer-summary-actions{width:100%;justify-content:flex-start}.customer-info-card{padding:16px}.customer-fields{gap:14px 20px}.customer-name-line h1{font-size:22px}}
@container (max-width:460px){.customer-tabs :deep(.el-tabs__item){padding-inline:6px;font-size:12px}.customer-tabs :deep(.el-tabs__nav){width:100%;display:flex}.customer-tabs :deep(.el-tabs__item){flex:1;justify-content:center}.customer-fields{grid-template-columns:1fr}.customer-summary{gap:14px}.customer-summary-actions .el-button{flex:1}.customer-summary-actions{min-width:0}.customer-overview{gap:12px}}
</style>
