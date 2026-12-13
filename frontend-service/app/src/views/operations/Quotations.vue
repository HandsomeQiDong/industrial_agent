<script setup>
import ProductAttributes from '../../components/ProductAttributes.vue'
import ResetFiltersButton from '../../components/common/ResetFiltersButton.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import TableToolbar from '../../components/common/TableToolbar.vue'
import { canWrite } from '../../stores/auth.js'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRoute, useRouter } from 'vue-router'
import '../../assets/styles/sales-workspace.css'
import AddRecordRow from '../../components/common/AddRecordRow.vue'
import RequestState from '../../components/RequestState.vue'
import QuotationEditor from '../../components/QuotationEditor.vue'
import { printQuotation } from '../../utils/quotation.js'
const route = useRoute()
const router = useRouter()
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const customer = usePageQuery('customer')
const owner = usePageQuery('owner')
const dateFrom = usePageQuery('date_from')
const dateTo = usePageQuery('date_to')
const selectedId = usePageQuery('quote')
const {data,loading,error,refresh} = useRegister('/api/quotations',
  () => ({keyword:keyword.value,category:category.value,customer:customer.value,owner:owner.value,
    date_from:dateFrom.value,date_to:dateTo.value}),selectedId)
const detail = computed(() => data.value?.selected)
const editorOpen = ref(false)
const editing = ref(null)
const busy = ref(false)
const detailPanel = ref(null)
let revealedQuote = ''
watch([selectedId, () => data.value?.selected], async ([id, selected]) => {
  if (!id) { revealedQuote = ''; return }
  if (selected?.quotation_id !== id || revealedQuote === id) return
  await nextTick()
  if (selectedId.value !== id) return
  detailPanel.value?.scrollIntoView({ block: 'start' })
  revealedQuote = id
}, { immediate: true })
function statusTone(status) {
  return { '草稿': 'neutral', '已报价': 'info', '已接受': 'success', '已拒绝': 'warning', '已作废': 'neutral', '已修订': 'neutral' }[status] || 'neutral'
}
const customers = ref([])
let searchId = 0
async function searchCustomers(keyword = '') {
  const id = ++searchId
  try { const {data} = await axios.get('/api/customers',{params:{keyword,selected:customer.value || undefined},timeout:15000})
    if(id === searchId) {
      customers.value=data.items
      if(data.selected && !data.items.some(row => row.customer_id===data.selected.customer_id)) customers.value.unshift(data.selected)
    }
  } catch { ElMessage.error('客户选项读取失败') }
}
onMounted(() => searchCustomers())
function edit(quote = null) { editing.value=quote; editorOpen.value=true }
async function saved(id) {
  editorOpen.value=false
  if(selectedId.value === id) await refresh()
  else selectedId.value=id
  ElMessage.success('报价草稿已保存')
}
const statuses = ['草稿','已报价','已接受','已拒绝','已作废','已修订']
const permittedActions = computed(() => {
  if(!canWrite.value)return []
  const q=detail.value
  if(!q) return []
  if(q.status==='草稿') return [['publish','确认已报价'],['cancel','作废']]
  if(q.status==='已报价') return [['accept','记录接受'],['reject','记录拒绝'],['revise','修订报价'],['cancel','作废']]
  if(q.status==='已拒绝') return [['revise','修订报价'],['cancel','作废']]
  if(q.status==='已接受' && !q.converted_at && (q.currency||'CNY')==='CNY') return [['convert','生成销售订单']]
  return []
})
async function act(action,label) {
  if(busy.value) return
  busy.value=true
  try {
    const body={quotation_id:detail.value.quotation_id,version:detail.value.version,action}
    if(action==='revise') {
      const {value}=await ElMessageBox.prompt('填写本次议价或修订的原因','修订报价',
        {inputValidator:v=>Boolean(v?.trim()) || '请填写修订原因',confirmButtonText:'创建新版本',cancelButtonText:'取消'})
      body.revision_reason=value
    } else if(action==='accept' || action==='reject') {
      const {value}=await ElMessageBox.prompt('填写客户反馈（可选）',label,{confirmButtonText:'确认',cancelButtonText:'取消'})
      body.feedback=value || ''
    } else {
      await ElMessageBox.confirm(action==='convert'
        ? '将整份报价生成一张销售订单，每条产品对应一行明细；沿用成交价格、折扣、税率和商务条款，整单运费只计一次。确认生成？'
        : '确认执行「'+label+'」？',label,{confirmButtonText:'确认',cancelButtonText:'取消'})
    }
    const {data:result}=await axios.patch('/api/quotations',body)
    if(selectedId.value===result.quotation_id) await refresh()
    else selectedId.value=result.quotation_id
    ElMessage.success('报价已更新')
  } catch(cause) {
    if(cause==='cancel'||cause==='close') return
    ElMessage.error(cause.response?.data?.error||'操作失败，请刷新后重试')
    await refresh()
  } finally {busy.value=false}
}
async function removeDraft() {
  busy.value=true
  try {
    await ElMessageBox.confirm('确认删除当前草稿及产品明细？','删除报价草稿',{confirmButtonText:'确认删除',cancelButtonText:'取消',type:'warning'})
    await axios.delete('/api/quotations',{data:{quotation_id:detail.value.quotation_id,version:detail.value.version}})
    selectedId.value=''
  } catch(cause) {
    if(cause!=='cancel'&&cause!=='close') ElMessage.error(cause.response?.data?.error||'删除失败')
  } finally {busy.value=false}
}
function print() { try{printQuotation(detail.value)}catch(cause){ElMessage.error(cause.message)} }
function showHistory() {
  router.replace({query:{quote:selectedId.value,keyword:detail.value.quotation_number}})
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,customer,owner,date_from:dateFrom,date_to:dateTo})
</script>
<template>
  <div class="crm-workspace quotations-workspace">
  <header class="crm-heading"><div><h1>产品报价</h1></div></header>
  <QuotationEditor v-if="editorOpen" :quote="editing" @close="editorOpen=false" @saved="saved" />
  <div class="crm-layout">
  <section class="crm-register" aria-label="报价档案">

    <TableToolbar class="crm-filters quote-filters" :loading="loading" :refresh="()=>refresh()">
      <div class="crm-search-field"><label for="quote-search">搜索报价</label><el-input id="quote-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="单号、客户或主题" aria-label="搜索报价" /></div>
      <div class="crm-status-field"><label for="quote-status">报价状态</label><el-select id="quote-status" v-model="category" clearable placeholder="全部状态" aria-label="报价状态"><el-option v-for="s in statuses" :key="s" :value="s" /></el-select></div>
      <div class="quote-customer-field"><label for="quote-customer">报价客户</label><el-select id="quote-customer" v-model="customer" clearable filterable remote :remote-method="searchCustomers" placeholder="全部客户" aria-label="筛选报价客户">
        <el-option v-for="c in customers" :key="c.customer_id" :value="c.customer_id" :label="c.customer_name" />
      </el-select></div>
      <div class="quote-owner-field"><label for="quote-owner">销售负责人</label><el-input id="quote-owner" v-model="owner" clearable placeholder="全部负责人" aria-label="筛选负责人" /></div>
      <div class="quote-date-field"><label for="quote-date-from">报价起日</label><input id="quote-date-from" v-model="dateFrom" type="date" /></div>
      <div class="quote-date-field"><label for="quote-date-to">报价止日</label><input id="quote-date-to" v-model="dateTo" type="date" /></div>
      <ResetFiltersButton :active="filtersActive" :action="resetFilters" />
    <span v-if="data" class="crm-result-count" role="status">{{ keyword||category||customer||owner||dateFrom||dateTo ? '筛选结果' : '共' }} <b>{{data.total}}</b> 条报价版本</span>
        </TableToolbar>
    <RequestState :loading="loading" :error="error" :has-data="Boolean(data)" @retry="refresh()">
      <el-table :data="data?.items" row-key="quotation_id" :row-class-name="({row}) => row.quotation_id === selectedId ? 'crm-row-selected' : ''" @row-click="q=>selectedId=q.quotation_id">
        <el-table-column label="报价单 / 主题" min-width="240"><template #default="{row}">
          <el-button class="crm-record-link" link type="primary" @click.stop="selectedId=row.quotation_id">{{row.quotation_number}} / V{{row.revision}}</el-button>
          <span class="crm-secondary">{{row.title}}</span>
        </template></el-table-column>
        <el-table-column label="客户 / 负责人" min-width="190"><template #default="{row}"><span>{{row.customer_snapshot.customer_name}}</span><span class="crm-secondary">{{row.owner_name || '未分配'}}</span></template></el-table-column>
        <el-table-column label="状态" min-width="120"><template #default="{row}"><span class="crm-status" :data-tone="statusTone(row.status)">{{row.status}}</span><span v-if="row.expired && ['草稿','已报价'].includes(row.status)" class="crm-secondary sales-warning">已过期</span></template></el-table-column>
        <el-table-column prop="item_count" label="产品项数" min-width="100" align="right" />
        <el-table-column label="含税总额 / 币种" min-width="160" align="right"><template #default="{row}"><span class="sales-amount">{{row.grand_total}} {{row.currency || 'CNY'}}</span></template></el-table-column>
        <el-table-column prop="quote_date" label="报价日期" min-width="120" />
        <el-table-column prop="valid_until" label="有效期至" min-width="120" />
        <template #empty><div class="crm-empty"><h3>{{ keyword||category||customer||owner||dateFrom||dateTo ? '没有找到匹配的报价' : '还没有产品报价' }}</h3><p>{{ keyword||category||customer||owner||dateFrom||dateTo ? '试试其他关键词，或重置筛选条件。' : '从下方新建报价，开始维护报价与产品明细。' }}</p></div></template>
      </el-table>
    </RequestState>
    <AddRecordRow label="新建报价" @create="edit()" />
        <div class="crm-register-footer"><p class="crm-table-hint">左右滑动表格，查看完整报价资料</p>

    <el-pagination v-if="data && data.total>data.page_size" layout="prev,pager,next" :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
    </div>
  </section>
  <section v-if="selectedId" ref="detailPanel" class="crm-detail sales-detail quotation-detail" aria-label="报价详情">
    <div class="crm-detail-toolbar"><h2>报价详情</h2><el-button text @click="selectedId=''">收起</el-button></div>
    <template v-if="detail">
      <div class="quote-actions">
        <el-button v-if="canWrite&&detail.status==='草稿'" :disabled="busy" @click="edit(detail)">编辑草稿</el-button>
        <el-button v-for="[action,label] in permittedActions" :key="action" :disabled="busy" @click="act(action,label)">{{label}}</el-button>
        <el-button @click="print">打印 / 保存 PDF</el-button>
        <el-button v-if="canWrite&&detail.status==='草稿'" type="danger" text :disabled="busy" @click="removeDraft">删除草稿</el-button>
        <el-button text @click="showHistory">查看历史版本</el-button>
      </div>
      <dl class="sales-info-grid">
        <div><dt>报价单</dt><dd>{{detail.quotation_number}} / V{{detail.revision}}</dd></div>
        <div><dt>报价企业</dt><dd>{{detail.seller_name}}</dd></div>
        <div><dt>客户</dt><dd>{{detail.customer_snapshot.customer_name}}</dd></div>
        <div><dt>联系人</dt><dd>{{detail.customer_snapshot.contact_name || '—'}} / {{detail.customer_snapshot.phone || '—'}}</dd></div>
        <div><dt>报价主题</dt><dd>{{detail.title}}</dd></div>
        <div><dt>状态</dt><dd>{{detail.status}}{{detail.converted_at ? ' · 已转单' : ''}}</dd></div>
        <div><dt>报价日期</dt><dd>{{detail.quote_date}}</dd></div>
        <div><dt>有效期至</dt><dd>{{detail.valid_until}}</dd></div>
        <div><dt>计划交付</dt><dd>{{detail.delivery_date}}</dd></div>
        <div><dt>销售负责人</dt><dd>{{detail.owner_name}}</dd></div>
        <div><dt>付款条件</dt><dd>{{detail.payment_terms || '—'}}</dd></div>
        <div><dt>交货地点</dt><dd>{{detail.delivery_address || '—'}}</dd></div>
        <div><dt>修订原因</dt><dd>{{detail.revision_reason || '—'}}</dd></div>
        <div><dt>客户反馈</dt><dd>{{detail.feedback || '—'}}</dd></div>
      </dl>
      <el-table :data="detail.items">
        <el-table-column type="expand"><template #default="{row}"><ProductAttributes v-if="row.product_snapshot?.attribute_schema" class="quote-snapshot-attributes" :schema="row.product_snapshot.attribute_schema" :model-value="row.product_snapshot.attributes" readonly/><p class="technical-details"><template v-if="!row.product_snapshot?.attribute_schema">{{[row.dn,row.pressure,row.material,row.connection,row.actuator].filter(Boolean).join(' / ') || '无技术规格'}}<br></template>{{row.technical_requirements}}</p></template></el-table-column>
        <el-table-column label="产品" min-width="140"><template #default="{row}"><router-link v-if="row.product_id" :to="{name:'process.products',query:{product:row.product_id}}">{{row.product}}</router-link><span v-else>{{row.product}}<small class="crm-secondary">未关联产品档案</small></span></template></el-table-column><el-table-column prop="product_model" label="型号" />
        <el-table-column label="数量"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
        <el-table-column prop="unit_price" label="未税单价" min-width="110" />
        <el-table-column prop="discount_percent" label="折扣 %" />
        <el-table-column prop="net_amount" label="未税金额" min-width="110" />
        <el-table-column prop="tax_percent" label="税率 %" />
        <el-table-column prop="tax_amount" label="税额" />
        <el-table-column label="关联订单" min-width="150"><template #default="{row}">
          <router-link v-if="row.generated_order_id" :to="{name:'sales.orders',query:{order:row.generated_document_id||row.generated_order_id}}">{{row.generated_document_id||row.generated_order_id}}</router-link><span v-else>—</span>
        </template></el-table-column>
      </el-table>
      <p v-if="detail.currency && detail.currency!=='CNY'" class="sales-remark">报价币种：{{detail.currency}}，不自动换汇；销售订单当前仅支持人民币，外币报价暂不可转单。</p>
      <dl class="sales-totals"><div><dt>未税金额</dt><dd>{{detail.net_total}}</dd></div><div><dt>税额</dt><dd>{{detail.tax_total}}</dd></div><div><dt>运费（含税）</dt><dd>{{detail.shipping_fee}}</dd></div><div class="sales-total-final"><dt>含税总额（{{detail.currency || 'CNY'}}）</dt><dd>{{detail.grand_total}}</dd></div></dl>
      <p class="sales-remark">{{detail.remark}}</p>
    </template>
    <el-skeleton v-else-if="loading" :rows="3" animated aria-label="正在读取报价详情" />
    <el-alert v-else-if="error" :title="error" type="error" :closable="false" />
    <el-empty v-else-if="data" description="未找到该报价" />
  </section>
  </div>
  </div>
</template>
<style scoped>
.quote-actions {display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;}
.quote-actions .el-button {margin-left:0;}
.technical-details {white-space:pre-wrap;padding:12px 24px;}
</style>
