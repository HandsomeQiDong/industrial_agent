<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import QuotationTechnicalDetails from '../../components/QuotationTechnicalDetails.vue'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { canWrite } from '../../stores/auth.js'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Search } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRoute, useRouter } from 'vue-router'
import QuotationEditor from '../../components/QuotationEditor.vue'
import { printQuotation } from '../../utils/quotation.js'
import { quotationCustomer } from '../../utils/quotationCustomer.js'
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
    date_from:dateFrom.value,date_to:dateTo.value}),selectedId,{retainData:true})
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
const customerDraft = ref('')
const dateDraft = ref({ from: '', to: '' })
const customerSummary = computed(() => customer.value
  ? '报价客户：'+(customers.value.find(row=>row.customer_id===customer.value)?.customer_name || customer.value)
  : '筛选报价客户')
const dateSummary = computed(() => dateFrom.value || dateTo.value
  ? '报价日期：'+(dateFrom.value || '不限')+' 至 '+(dateTo.value || '不限')
  : '筛选报价日期')
function applyColumnFilters(values) {
  const query = { ...route.query }
  for (const [key, value] of Object.entries(values)) query[key] = value || undefined
  delete query.page
  return router.replace({ query })
}
function openCustomerFilter() { customerDraft.value = customer.value; searchCustomers() }
function applyCustomerFilter({ clear }) { return applyColumnFilters({ customer: clear ? '' : customerDraft.value }) }
function applyDateFilter({ clear }) {
  return applyColumnFilters({ date_from: clear ? '' : dateDraft.value.from, date_to: clear ? '' : dateDraft.value.to })
}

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
  <ListWorkspace class="list-workspace--cards" title="产品报价" register-label="报价档案" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" count-unit="条报价版本" :page="data?.page" :page-size="data?.page_size"
    :refresh="()=>refresh()" :disabled="busy" :filters-active="filtersActive" :reset-filters="resetFilters"
    create-label="新建报价" :detail-active="Boolean(selectedId)" stacked-detail table-hint="左右滑动表格，查看完整报价资料"
    @create="edit()" @page-change="refresh">
    <template #dialogs><QuotationEditor v-if="editorOpen" :quote="editing" @close="editorOpen=false" @saved="saved" /></template>
    <template #filters>
      <div class="crm-search-field"><label for="quote-search">搜索报价</label><el-input id="quote-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="单号、客户或主题" aria-label="搜索报价" /></div>
    </template>
      <el-table :data="data?.items" row-key="quotation_id" :row-class-name="({row}) => row.quotation_id === selectedId ? 'crm-row-selected' : ''" @row-click="q=>selectedId=q.quotation_id">
        <el-table-column label="报价单 / 主题" min-width="240"><template #default="{row}">
          <el-button class="crm-record-link" link type="primary" @click.stop="selectedId=row.quotation_id">{{row.quotation_number}} / V{{row.revision}}</el-button>
          <span class="crm-secondary">{{row.title}}</span>
        </template></el-table-column>
        <el-table-column label="客户 / 负责人" min-width="190">
          <template #header><div class="quote-party-filters">
            <ColumnFilter label="客户" :active-override="Boolean(customer)" :summary="customerSummary" :width="300" @open="openCustomerFilter" @apply="applyCustomerFilter">
              <template #fields><label class="column-filter-field" for="quote-customer-filter">报价客户</label>
                <el-select id="quote-customer-filter" v-model="customerDraft" clearable filterable remote :remote-method="searchCustomers" :teleported="false" placeholder="全部客户" aria-label="筛选报价客户" class="quote-customer-select">
                  <el-option v-for="c in customers" :key="c.customer_id" :value="c.customer_id" :label="c.customer_name" />
                </el-select>
              </template>
            </ColumnFilter>
            <span class="muted" aria-hidden="true">/</span>
            <ColumnFilter label="负责人" :model-value="owner" :allow-empty="false" placeholder="输入销售负责人姓名" @apply="({value})=>applyColumnFilters({owner:value})" />
          </div></template>
          <template #default="{row}"><span>{{quotationCustomer(row).customer_name}}</span><span class="crm-secondary">{{row.owner_name || '未分配'}}</span></template></el-table-column>
        <el-table-column label="状态" min-width="120"><template #header>
          <ColumnFilter label="状态" :model-value="category" :options="statuses" @apply="({value})=>applyColumnFilters({category:value})" />
        </template><template #default="{row}"><span class="crm-status" :data-tone="statusTone(row.status)">{{row.status}}</span><span v-if="row.converted_at" class="crm-secondary">已转单</span><span v-if="row.expired && ['草稿','已报价'].includes(row.status)" class="crm-secondary sales-warning">已过期</span></template></el-table-column>
        <el-table-column prop="item_count" label="产品项数" min-width="100" align="right" />
        <el-table-column label="含税总额 / 币种" min-width="160" align="right"><template #default="{row}"><span class="sales-amount">{{row.grand_total}} {{row.currency || 'CNY'}}</span></template></el-table-column>
        <el-table-column prop="quote_date" label="报价日期" min-width="150"><template #header>
          <ColumnFilter label="报价日期" :active-override="Boolean(dateFrom||dateTo)" :summary="dateSummary" :width="280"
            @open="dateDraft={from:dateFrom,to:dateTo}" @apply="applyDateFilter">
            <template #fields>
              <label class="column-filter-field">起始日期<input v-model="dateDraft.from" type="date" :max="dateDraft.to || undefined" aria-label="报价起始日期" /></label>
              <label class="column-filter-field">截止日期<input v-model="dateDraft.to" type="date" :min="dateDraft.from || undefined" aria-label="报价截止日期" /></label>
            </template>
          </ColumnFilter>
        </template></el-table-column>
        <el-table-column prop="valid_until" label="有效期至" min-width="120" />
        <template #empty><div class="crm-empty"><h3>{{ keyword||category||customer||owner||dateFrom||dateTo ? '没有找到匹配的报价' : '还没有产品报价' }}</h3><p>{{ keyword||category||customer||owner||dateFrom||dateTo ? '试试其他关键词，或重置筛选条件。' : canWrite?'从下方新建报价，开始维护报价与产品明细。':'请联系具有报价维护权限的人员新建报价。' }}</p></div></template>
      </el-table>
    <template #detail>
  <section v-if="selectedId" ref="detailPanel" class="crm-detail sales-detail quotation-detail" aria-label="报价详情">
    <div class="crm-detail-toolbar quote-detail-heading">
      <h2>{{detail ? detail.quotation_number+' / V'+detail.revision : '报价详情'}}</h2>
      <span v-if="detail" class="crm-status" :data-tone="statusTone(detail.status)">{{detail.status}}</span>
      <span v-if="detail?.converted_at" class="crm-secondary">已转单</span>
      <el-button text @click="selectedId=''">收起</el-button>
    </div>
    <template v-if="detail">
      <p class="quote-context">{{quotationCustomer(detail).customer_name}} · {{detail.title}}</p>
      <div class="quote-actions" role="group" aria-label="报价操作">
        <el-button v-if="canWrite&&detail.status==='草稿'" :disabled="busy || loading || Boolean(error)" @click="edit(detail)">编辑草稿</el-button>
        <el-button v-for="[action,label] in permittedActions" :key="action" :disabled="busy || loading || Boolean(error)" @click="act(action,label)">{{label}}</el-button>
        <el-button :disabled="loading || Boolean(error)" @click="print">打印 / 保存 PDF</el-button>
        <el-button v-if="canWrite&&detail.status==='草稿'" type="danger" text :disabled="busy || loading || Boolean(error)" @click="removeDraft">删除草稿</el-button>
        <el-button text :disabled="loading || Boolean(error)" @click="showHistory">查看历史版本</el-button>
      </div>
      <dl class="quote-facts">
        <div><dt>报价企业</dt><dd>{{detail.seller_name}}</dd></div>
        <div><dt>联系人</dt><dd>{{quotationCustomer(detail).contact_name || '—'}} / {{quotationCustomer(detail).phone || '—'}}</dd></div>
        <div><dt>报价日期</dt><dd>{{detail.quote_date}}</dd></div>
        <div><dt>有效期至</dt><dd>{{detail.valid_until}}</dd></div>
        <div><dt>计划交付</dt><dd>{{detail.delivery_date}}</dd></div>
        <div><dt>销售负责人</dt><dd>{{detail.owner_name || '未分配'}}</dd></div>
      </dl>
      <details :key="detail.quotation_id" class="quote-commercial"><summary>商务条款与反馈</summary>
        <dl class="quote-facts">
          <div><dt>付款条件</dt><dd>{{detail.payment_terms || '—'}}</dd></div>
          <div><dt>交货地点</dt><dd>{{detail.delivery_address || '—'}}</dd></div>
          <div><dt>修订原因</dt><dd>{{detail.revision_reason || '—'}}</dd></div>
          <div><dt>客户反馈</dt><dd>{{detail.feedback || '—'}}</dd></div>
          <div><dt>备注</dt><dd>{{detail.remark || '—'}}</dd></div>
        </dl>
      </details>
      <el-table :key="detail.quotation_id" :data="detail.items" :default-expand-all="false" class="quote-items">
        <el-table-column type="expand" width="44"><template #default="{row}"><QuotationTechnicalDetails :item="row" /></template></el-table-column>
        <el-table-column label="产品" min-width="140"><template #default="{row}"><router-link v-if="row.product_id" :to="{name:'process.products',query:{product:row.product_id}}">{{row.product}}</router-link><span v-else>{{row.product}}<small class="crm-secondary">未关联产品档案</small></span></template></el-table-column><el-table-column prop="product_model" label="型号" />
        <el-table-column label="数量" align="right"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
        <el-table-column prop="unit_price" label="未税单价" align="right" min-width="110" />
        <el-table-column prop="discount_percent" label="折扣 %" align="right" />
        <el-table-column prop="net_amount" label="未税金额" align="right" min-width="110" />
        <el-table-column prop="tax_percent" label="税率 %" align="right" />
        <el-table-column prop="tax_amount" label="税额" align="right" />
        <el-table-column label="关联订单" min-width="150"><template #default="{row}">
          <router-link v-if="row.generated_order_id" :to="{name:'sales.orders',query:{order:row.generated_document_id||row.generated_order_id}}">{{row.generated_document_id||row.generated_order_id}}</router-link><span v-else>—</span>
        </template></el-table-column>
      </el-table>
      <p v-if="detail.currency && detail.currency!=='CNY'" class="sales-remark">报价币种：{{detail.currency}}，不自动换汇；销售订单当前仅支持人民币，外币报价暂不可转单。</p>
      <dl class="sales-totals quote-totals" aria-label="报价金额汇总"><div><dt>未税金额</dt><dd>{{detail.net_total}}</dd></div><div><dt>税额</dt><dd>{{detail.tax_total}}</dd></div><div><dt>运费（含税）</dt><dd>{{detail.shipping_fee}}</dd></div><div class="sales-total-final"><dt>含税总额（{{detail.currency || 'CNY'}}）</dt><dd>{{detail.grand_total}}</dd></div></dl>

    </template>
    <el-skeleton v-else-if="loading" :rows="3" animated aria-label="正在读取报价详情" />
    <el-alert v-else-if="error" :title="error" type="error" :closable="false" role="alert"><el-button size="small" @click="refresh()">重新加载</el-button></el-alert>
    <el-empty v-else-if="data" description="未找到该报价" />
  </section>
    </template>
  </ListWorkspace>
</template>
<style scoped>
.quote-party-filters { display:inline-flex; align-items:center; gap:4px; }
.quote-customer-select { width:100%; }
.column-filter-field { display:flex; flex-direction:column; gap:6px; margin-bottom:12px; color:var(--muted); font-size:var(--type-small); }
.column-filter-field input { box-sizing:border-box; width:100%; min-height:var(--control-height); padding:5px 8px; border:1px solid var(--edge); border-radius:var(--radius-control); background:var(--surface); color:var(--text); font:inherit; }
.column-filter-field input:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }

.quote-actions {display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;}
.quote-actions .el-button {margin-left:0;}


.quotation-detail { container-type:inline-size; }
.quote-detail-heading { justify-content:flex-start; flex-wrap:wrap; gap:var(--s2); margin-bottom:var(--s1); }
.quote-detail-heading h2 { overflow-wrap:anywhere; }
.quote-detail-heading .el-button { margin-left:auto; }
.quote-context { margin:0 0 var(--s3); color:var(--muted); overflow-wrap:anywhere; }
.quote-facts { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr)); gap:var(--s2) var(--s5); margin:var(--s3) 0; }
.quote-facts > div { display:grid; grid-template-columns:84px minmax(0,1fr); gap:var(--s2); align-items:baseline; }
.quote-facts dt { color:var(--muted); }
.quote-facts dd { margin:0; white-space:pre-wrap; overflow-wrap:anywhere; }
.quote-commercial { margin-bottom:var(--s3); }
.quote-commercial summary { width:fit-content; padding-block:var(--s1); color:var(--muted); cursor:pointer; }
.quote-totals { position:sticky; bottom:0; z-index:2; background:var(--surface); margin-top:0; padding-block:var(--s3); gap:var(--s3) var(--s6); }
@container (max-width:700px) { .quote-totals { position:static; } }
</style>
