<script setup>
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import DocumentDrawer from '../../components/common/DocumentDrawer.vue'
import DocumentSpecs from '../../components/common/DocumentSpecs.vue'
import RequestState from '../../components/RequestState.vue'
import { useResource } from '../../composables/useResource.js'
import { present, quotationDisplayStatus, quotationVersions } from '../../utils/documentDetails.js'
import ColumnFilter from '../../components/common/ColumnFilter.vue'
import { useQueryFilterReset } from '../../composables/useQueryFilterReset.js'
import { canSell as canWrite } from '../../stores/auth.js'
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowDown, Search } from '@element-plus/icons-vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRoute, useRouter } from 'vue-router'
import QuoteDelivery from '../../components/QuoteDelivery.vue'
const control=ref(null)
const delivery = ref(null)
import QuotationEditor from '../../components/QuotationEditor.vue'
import { printQuotation } from '../../utils/quotation.js'
import { quotationCustomer } from '../../utils/quotationCustomer.js'
import { quotationProgress } from '../../utils/quotationProgress.js'
const route = useRoute()
const router = useRouter()
const keyword = usePageQuery('keyword')
const category = usePageQuery('category')
const customer = usePageQuery('customer')
const owner = usePageQuery('owner')
const dateFrom = usePageQuery('date_from')
const dateTo = usePageQuery('date_to')
const selectedId = usePageQuery('quote', { record:true })
const {data,loading,error,refresh} = useRegister('/api/quotations',
  () => ({keyword:keyword.value,category:category.value,customer:customer.value,owner:owner.value,
    date_from:dateFrom.value,date_to:dateTo.value}),selectedId,{retainData:true})
const detail = computed(() => data.value?.selected?.quotation_id === selectedId.value ? data.value.selected : null)
const terms = computed(() => Object.entries({
  付款条件:detail.value?.payment_terms, 交货地点:detail.value?.delivery_address, 修订原因:detail.value?.revision_reason,
  客户反馈:detail.value?.feedback, 备注:detail.value?.remark
}).filter(([,value]) => present(value)))
const editorOpen = ref(false)
const editing = ref(null)
const initialCustomer=ref(null)
let prefillRequest
onBeforeUnmount(()=>prefillRequest?.abort())
const busy = ref(false)
const historyOpen = ref(false)
const versions = useResource((number, signal) => quotationVersions(number, async page =>
  (await axios.get('/api/quotations',{params:{keyword:number,page}, signal, timeout:15000})).data, signal))
watch(selectedId, () => { historyOpen.value = false;control.value=null })
function statusTone(status) {
  return { '草稿': 'neutral', '已报价': 'info', '已接受': 'success', '已转单': 'success', '已拒绝': 'warning', '已作废': 'neutral', '已修订': 'neutral' }[status] || 'neutral'
}
const linkedOrder = computed(() => detail.value?.items?.find(item => item.generated_order_id))
const linkedOrderId = computed(() => linkedOrder.value?.generated_document_id || linkedOrder.value?.generated_order_id || detail.value?.converted_order_id)
const progress = computed(() => quotationProgress(control.value?.events, detail.value))
const progressTime = value => {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '时间未知' : new Intl.DateTimeFormat('zh-CN', {
    timeZone:'Asia/Shanghai', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hour12:false
  }).format(date)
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
onMounted(() => {if(route.query.create!=='1')searchCustomers()})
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

function edit(quote = null) { if(!canWrite.value)return;initialCustomer.value=null;editing.value=quote; editorOpen.value=true }
watch(()=>[route.query.create,customer.value,canWrite.value],async([create,id,allowed])=>{
 prefillRequest?.abort()
 if(create!=='1'||!id)return
 if(!allowed)return
 const request=new AbortController();prefillRequest=request
 try{
  const {data}=await axios.get('/api/customers',{params:{selected:id,page_size:20},signal:request.signal,timeout:15000})
  if(request.signal.aborted)return
  if(data.selected?.customer_id!==id)throw Error('客户不存在或已删除，请返回客户列表核对')
  customers.value=data.items||[]
  if(!customers.value.some(row=>row.customer_id===id))customers.value.unshift(data.selected)
  initialCustomer.value=data.selected;editing.value=null;editorOpen.value=true
  const query={...route.query};delete query.create
  await router.replace({query})
 }catch(cause){if(!request.signal.aborted)ElMessage.error(cause.response?.data?.error||cause.message||'客户资料读取失败，请重试')}
},{immediate:true})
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
  if(q.status==='草稿') return [['publish','标记已报价']]
  if(q.status==='已报价') return [['accept','记录接受'],['reject','记录拒绝'],['revise','修订'],['cancel','作废报价']]
  if(q.status==='已拒绝') return [['revise','修订'],['cancel','作废报价']]
  if(q.status==='已接受' && !q.converted_at && (q.currency||'CNY')==='CNY') return [['convert','生成订单']]
  return []
})
const feedbackActions=computed(()=>permittedActions.value.filter(([action])=>['accept','reject'].includes(action)))
const mainActions=computed(()=>permittedActions.value.filter(([action])=>!['accept','reject','cancel'].includes(action)))
const secondaryActions=computed(()=>permittedActions.value.filter(([action])=>action==='cancel'))
const actionsDisabled=computed(()=>busy.value||loading.value||Boolean(error.value))
function menuAction(action){
  if(actionsDisabled.value)return
  if(action==='history')return showHistory()
  if(action==='delete')return removeDraft()
  const entry=permittedActions.value.find(([key])=>key===action)
  if(entry)return act(...entry)
}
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
        : action==='publish'
          ? '将草稿标记为已报价，后续修改需创建修订版本。此操作不会自动发送给客户。确认继续？'
          : action==='cancel'
            ? '作废后保留报价记录，该版本不能继续成交或转单。确认作废？'
            : '确认执行「'+label+'」？',label,{confirmButtonText:'确认',cancelButtonText:'取消'})
    }
    const {data:result}=await axios.patch('/api/quotations',body)
    if(selectedId.value===result.quotation_id) await refresh()
    else selectedId.value=result.quotation_id
    if(result.order_id) await router.push({name:'sales.orders',query:{order:result.order_id}})
    ElMessage.success('报价已更新')
  } catch(cause) {
    if(cause==='cancel'||cause==='close') return
    if(cause.response?.data?.order_id){
      ElMessage.info('此版本已转单，正在打开已有订单')
      return router.push({name:'sales.orders',query:{order:cause.response.data.order_id}})
    }
    ElMessage.error(cause.response?.data?.error||'操作失败，请刷新后重试')
    await refresh()
  } finally {busy.value=false}
}
async function removeDraft() {
  if(actionsDisabled.value)return
  busy.value=true
  try {
    await ElMessageBox.confirm('删除后无法恢复。确认删除当前草稿及产品明细？','删除报价草稿',{confirmButtonText:'确认删除',cancelButtonText:'取消',type:'warning'})
    await axios.delete('/api/quotations',{data:{quotation_id:detail.value.quotation_id,version:detail.value.version}})
    selectedId.value=''
  } catch(cause) {
    if(cause!=='cancel'&&cause!=='close') ElMessage.error(cause.response?.data?.error||'删除失败')
  } finally {busy.value=false}
}
function print() { try{printQuotation(detail.value)}catch(cause){ElMessage.error(cause.message)} }
function showHistory() {
  historyOpen.value = true
  versions.load(detail.value.quotation_number)
}
const { filtersActive, resetFilters } = useQueryFilterReset({keyword,category,customer,owner,date_from:dateFrom,date_to:dateTo})
</script>
<template>
  <QuotationEditor v-if="editorOpen" :quote="editing" :initial-customer="initialCustomer" @close="editorOpen=false" @saved="saved" />
  <DocumentWorkspace label="产品报价" variant="quotation" :selected="selectedId" :rows="data?.items" id-key="quotation_id"
    :busy="busy" :ready="Boolean(detail)" :loading="loading" :error="error" @select="selectedId=$event" @retry="refresh()">
  <ListWorkspace title="产品报价" register-label="报价档案" :loading="loading" :error="error"
    :has-data="Boolean(data)" :total="data?.total" count-unit="条报价版本" :page="data?.page" :page-size="data?.page_size"
    :refresh="()=>refresh()" :disabled="busy" :filters-active="filtersActive" :reset-filters="resetFilters"
    :create-label="canWrite?'新建报价':undefined" table-hint="左右滑动表格，查看完整报价资料"
    @create="edit()" @page-change="refresh">
    <template #filters>
      <div class="crm-search-field"><label for="quote-search">搜索报价</label><el-input id="quote-search" v-model="keyword" :prefix-icon="Search" clearable placeholder="单号、客户或主题" aria-label="搜索报价" /></div>
    </template>
    <template v-if="canWrite" #toolbar-actions><router-link :to="{name:'sales.quote-documents'}"><el-button>历史报价单</el-button></router-link></template>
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
  </ListWorkspace>
  <template #document>
    <template v-if="detail">
      <section class="quote-card" aria-label="报价基本信息">
      <header class="document-title">
        <h2>{{detail.title || '产品报价单'}}</h2>
        <span class="crm-status" :data-tone="statusTone(quotationDisplayStatus(detail))">{{quotationDisplayStatus(detail)}}</span>
        <span v-if="!detail.expired&&['已报价','草稿'].includes(detail.status)&&Date.parse(detail.valid_until+'T23:59:59+08:00')-Date.now()<3*86400000" class="sales-warning">即将过期</span>
        <span v-if="detail.expired && ['草稿','已报价'].includes(detail.status)" class="sales-warning">已过期</span>
        <div class="workspace-actions quote-actions" role="group" aria-label="报价操作">
          <el-button v-if="canWrite&&detail.status==='草稿'" :disabled="actionsDisabled" @click="edit(detail)">编辑</el-button>
          <el-dropdown v-if="feedbackActions.length" trigger="click" :disabled="actionsDisabled" @command="menuAction">
            <el-button type="primary" :disabled="actionsDisabled">客户反馈<el-icon><ArrowDown/></el-icon></el-button>
            <template #dropdown><el-dropdown-menu><el-dropdown-item v-for="[action,label] in feedbackActions" :key="action" :command="action">{{label}}</el-dropdown-item></el-dropdown-menu></template>
          </el-dropdown>
          <el-button v-for="([action,label],index) in mainActions" :type="index===0&&!feedbackActions.length?'primary':undefined" :key="action" :disabled="actionsDisabled||(action==='convert'&&(!control||control.pending||control.blocked))" @click="act(action,label)">{{label}}</el-button>
          <el-button :disabled="actionsDisabled" title="打开打印预览，可打印或另存为 PDF" @click="print">打印 / PDF</el-button>
          <router-link v-if="linkedOrderId" :to="{name:'sales.orders',query:{order:linkedOrderId}}"><el-button>查看订单</el-button></router-link>
          <el-dropdown trigger="click" :disabled="actionsDisabled" @command="menuAction">
            <el-button :disabled="actionsDisabled">更多<el-icon><ArrowDown/></el-icon></el-button>
            <template #dropdown><el-dropdown-menu>
              <el-dropdown-item command="history">历史报价记录</el-dropdown-item>
              <el-dropdown-item v-for="[action,label] in secondaryActions" :key="action" :command="action" class="quote-danger">{{label}}</el-dropdown-item>
              <el-dropdown-item v-if="canWrite&&detail.status==='草稿'" command="delete" class="quote-danger">删除草稿</el-dropdown-item>
            </el-dropdown-menu></template>
          </el-dropdown>
        </div>
      </header>
      <QuoteDelivery ref="delivery" :key="detail.quotation_id+detail.version" :quote="detail" @control="control=$event"/>
      <div class="quote-context">
        <div><strong>{{quotationCustomer(detail).customer_name}}</strong>
          <span>{{detail.quotation_number}}</span>
        </div>
      </div>
      <dl class="document-facts">
        <div><dt>报价企业</dt><dd>{{detail.seller_name}}</dd></div>
        <div><dt>联系人 / 电话</dt><dd>{{[quotationCustomer(detail).contact_name,quotationCustomer(detail).phone].filter(Boolean).join(' / ') || '—'}}</dd></div>
        <div><dt>报价日期</dt><dd>{{detail.quote_date}}</dd></div>
        <div><dt>有效期至</dt><dd>{{detail.valid_until}}</dd></div>
        <div><dt>计划交付</dt><dd>{{detail.delivery_date}}</dd></div>
        <div><dt>销售负责人</dt><dd>{{detail.owner_name || '未分配'}}</dd></div>
      </dl>
      </section>
      <section class="quote-card" aria-label="报价产品明细">
      <h3 class="quote-section">产品明细 · {{detail.items?.length || 0}} 项</h3>
      <el-table :key="detail.quotation_id" :data="detail.items || []" class="quote-items">
        <el-table-column label="产品" min-width="140"><template #default="{row}"><router-link v-if="row.product_id" :to="{name:'process.products',query:{product:row.product_id}}">{{row.product}}</router-link><span v-else>{{row.product}}<small class="crm-secondary">未关联产品档案</small></span></template></el-table-column><el-table-column label="型号 / 技术规格" min-width="190"><template #default="{row}">
          {{row.product_model || '—'}}<div><DocumentSpecs :item="row" inline /></div>
        </template></el-table-column>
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
      </section>

      <div class="quote-followup">
        <section class="quote-followup-section">
          <h3 class="quote-section">商务条款与反馈</h3>
          <dl v-if="terms.length" class="document-facts"><div v-for="[key,value] in terms" :key="key"><dt>{{key}}</dt><dd>{{value}}</dd></div></dl>
          <p v-else class="muted">暂无商务条款</p>
        </section>
        <section class="quote-followup-section" aria-label="报价进展">
          <div class="quote-followup-heading"><h3 class="quote-section">报价进展</h3>
            <el-button v-if="control?.events?.length" link type="primary" @click="delivery?.openEvents()">全部记录（{{control.events.length}}）</el-button>
          </div>
          <template v-if="control">
            <p v-if="['已拒绝','已作废','已修订'].includes(detail.status)" class="muted">当前状态：{{detail.status}}</p>
            <ol v-if="progress.length" class="quote-timeline">
              <li v-for="event in progress" :key="event.label" :class="{'is-current':event.current}">
                <span class="quote-timeline-dot" aria-hidden="true"></span>
                <strong>{{event.label}}</strong><span class="quote-event-meta">{{progressTime(event.created_at)}}<template v-if="event.actor"> · {{event.actor}}</template></span>
                <div v-if="event.label==='已生成订单' && linkedOrderId"><router-link :to="{name:'sales.orders',query:{order:linkedOrderId}}">查看关联订单</router-link></div>
              </li>
            </ol>
            <p v-else class="muted">暂无可展示的报价进展</p>
          </template>
          <p v-else class="muted">跟进记录读取中，或读取失败请在上方重试。</p>
        </section>
      </div>
      <DocumentDrawer :open="historyOpen" title="报价历史版本" @close="historyOpen=false">
        <p class="muted">{{detail.quotation_number}}</p>
        <RequestState :loading="versions.loading.value" :error="versions.error.value" @retry="showHistory">
          <div v-for="version in versions.data.value" :key="version.quotation_id" class="version-row">
            <div>
              <strong>V{{version.revision}} · {{version.status}}</strong>
              <span>{{version.quote_date}} · {{version.grand_total}} {{version.currency || 'CNY'}}</span>
              <span v-if="version.revision_reason">{{version.revision_reason}}</span>
            </div>
            <span v-if="version.quotation_id===selectedId" class="muted">当前查看</span>
            <el-button v-else link type="primary" @click="selectedId=version.quotation_id">查看此版本</el-button>
          </div>
          <el-empty v-if="!versions.data.value?.length" description="没有找到报价版本" />
        </RequestState>
      </DocumentDrawer>
    </template>
  </template>
  </DocumentWorkspace>
</template>
<style scoped>
.quote-actions .el-button+.el-button{margin-left:0}
.quote-actions .el-icon{margin-left:6px}
.quote-danger{color:var(--danger)}

.quote-party-filters { display:inline-flex; align-items:center; gap:4px; }
.quote-customer-select { width:100%; }
.column-filter-field { display:flex; flex-direction:column; gap:6px; margin-bottom:12px; color:var(--muted); font-size:var(--type-small); }
.column-filter-field input { box-sizing:border-box; width:100%; min-height:var(--control-height); padding:5px 8px; border:1px solid var(--edge); border-radius:var(--radius-control); background:var(--surface); color:var(--text); font:inherit; }
.column-filter-field input:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }

.quote-context, .version-row { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; border-bottom:1px solid var(--edge); padding-block:var(--s3); color:var(--muted); }
.quote-context { padding-top:0; }
.quote-context > div { display:flex; gap:var(--s3); flex-wrap:wrap; align-items:baseline; overflow-wrap:anywhere; }
.quote-context strong, .version-row strong { color:var(--text); }
.quote-context .quote-amount { font-size:20px; color:var(--accent); font-variant-numeric:tabular-nums; }
.version-row > div { display:grid; gap:var(--s1); overflow-wrap:anywhere; }
.quote-card, .quote-followup-section { min-width:0; padding:var(--workspace-spacing); border:1px solid var(--edge); border-radius:var(--radius-workspace); background:var(--surface); }
.quote-card { margin-bottom:var(--workspace-spacing); }
.quote-card > .quote-section { margin-top:0; }
.quote-section { font-size:14px; margin:var(--s5) 0 var(--s2); }
.quote-totals { background:var(--surface); margin-top:0; padding-block:var(--s3); gap:var(--s3) var(--s6); }
.quote-followup { display:grid; grid-template-columns:1fr 1fr; gap:var(--workspace-spacing); }
.quote-followup-section .quote-section { margin:0; }
.quote-followup-heading { display:flex; justify-content:space-between; align-items:center; gap:var(--s2); }
.quote-timeline { list-style:none; padding:0; margin:var(--s3) 0 0 7px; }
.quote-timeline li { position:relative; border-left:1px solid var(--edge); padding:0 0 var(--s4) 20px; overflow-wrap:anywhere; }
.quote-timeline li:last-child { border-color:transparent; padding-bottom:0; }
.quote-timeline-dot { position:absolute; top:5px; left:-4px; width:7px; height:7px; border-radius:50%; background:var(--muted); }
.quote-timeline .is-current .quote-timeline-dot { left:-6px; top:3px; width:11px; height:11px; background:var(--accent); box-shadow:0 0 0 4px color-mix(in srgb, var(--accent) 13%, transparent); }
.quote-event-meta { margin-left:var(--s2); font-size:var(--type-small); color:var(--muted); }
@container (max-width:700px) { .quote-followup { grid-template-columns:1fr; } }
</style>
