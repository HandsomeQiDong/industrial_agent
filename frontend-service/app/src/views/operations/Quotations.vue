<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRegister } from '../../composables/useRegister.js'
import { usePageQuery } from '../../composables/usePageQuery.js'
import { useRoute, useRouter } from 'vue-router'
import PageHeading from '../../components/common/PageHeading.vue'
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
const customers = ref([])
let searchId = 0
async function searchCustomers(keyword = '') {
  const id = ++searchId
  try { const {data} = await axios.get('/api/customers',{params:{keyword}})
    if(id === searchId) customers.value=data.items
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
  const q=detail.value
  if(!q) return []
  if(q.status==='草稿') return [['publish','确认已报价'],['cancel','作废']]
  if(q.status==='已报价') return [['accept','记录接受'],['reject','记录拒绝'],['revise','修订报价'],['cancel','作废']]
  if(q.status==='已拒绝') return [['revise','修订报价'],['cancel','作废']]
  if(q.status==='已接受' && !q.converted_at) return [['convert','生成销售订单']]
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
        ? '将为每条产品明细生成一笔未税商品订单，税额、运费及商务条款保留在报价中。确认生成？'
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
function clearFilters() {router.replace({query:{quote:selectedId.value || undefined}})}
function showHistory() {
  router.replace({query:{quote:selectedId.value,keyword:detail.value.quotation_number}})
}
</script>
<template>
  <PageHeading title="产品报价"><el-button @click="refresh()">刷新</el-button></PageHeading>
  <QuotationEditor v-if="editorOpen" :quote="editing" @close="editorOpen=false" @saved="saved" />
  <section class="panel">
    <div class="filter-row">
      <el-input v-model="keyword" clearable placeholder="搜索单号、客户或主题" aria-label="搜索报价" />
      <el-select v-model="category" clearable placeholder="全部状态" aria-label="报价状态"><el-option v-for="s in statuses" :key="s" :value="s" /></el-select>
      <el-select v-model="customer" clearable filterable remote :remote-method="searchCustomers" placeholder="全部客户" aria-label="筛选报价客户">
        <el-option v-for="c in customers" :key="c.customer_id" :value="c.customer_id" :label="c.customer_name" />
      </el-select>
      <el-input v-model="owner" clearable placeholder="销售负责人" aria-label="筛选负责人" />
      <label>报价起日<input v-model="dateFrom" type="date" /></label><label>报价止日<input v-model="dateTo" type="date" /></label>
      <el-button v-if="keyword||category||customer||owner||dateFrom||dateTo" text @click="clearFilters">清除筛选</el-button>
      <small v-if="data" class="result-count">{{data.total}} 条报价版本</small>
    </div>
    <RequestState :loading="loading" :error="error" @retry="refresh()">
      <el-table :data="data?.items" row-key="quotation_id" empty-text="暂无匹配报价" @row-click="q=>selectedId=q.quotation_id">
        <el-table-column label="报价单号 / 版本" min-width="210"><template #default="{row}">
          <el-button link type="primary" @click.stop="selectedId=row.quotation_id">{{row.quotation_number}} / V{{row.revision}}</el-button>
        </template></el-table-column>
        <el-table-column prop="title" label="报价主题" min-width="150" />
        <el-table-column label="客户" min-width="120"><template #default="{row}">{{row.customer_snapshot.customer_name}}</template></el-table-column>
        <el-table-column label="状态" min-width="110"><template #default="{row}">{{row.status}} <small v-if="row.expired && ['草稿','已报价'].includes(row.status)">· 已过期</small></template></el-table-column>
        <el-table-column prop="item_count" label="产品项数" width="85" />
        <el-table-column prop="grand_total" label="含税总额（元）" min-width="130" />
        <el-table-column prop="quote_date" label="报价日期" min-width="110" />
        <el-table-column prop="valid_until" label="有效期至" min-width="110" />
        <el-table-column prop="owner_name" label="负责人" />
      </el-table>
    </RequestState>
    <el-tooltip content="点击新建报价" placement="top" effect="light" :trigger-keys="[]">
      <button type="button" class="inline-create-quotation" aria-label="新建报价" @click="edit()">
        <span aria-hidden="true">+</span> 新建报价
      </button>
    </el-tooltip>
    <el-pagination v-if="data && data.total>data.page_size" layout="prev,pager,next" :current-page="data.page" :page-size="data.page_size" :total="data.total" @current-change="refresh" />
  </section>
  <section v-if="selectedId" class="panel quotation-detail">
    <div class="toolbar"><h2>报价详情</h2><el-button text @click="selectedId=''">收起</el-button></div>
    <template v-if="detail">
      <div class="quote-actions">
        <el-button v-if="detail.status==='草稿'" :disabled="busy" @click="edit(detail)">编辑草稿</el-button>
        <el-button v-for="[action,label] in permittedActions" :key="action" :disabled="busy" @click="act(action,label)">{{label}}</el-button>
        <el-button @click="print">打印 / 保存 PDF</el-button>
        <el-button v-if="detail.status==='草稿'" type="danger" text :disabled="busy" @click="removeDraft">删除草稿</el-button>
        <el-button text @click="showHistory">查看历史版本</el-button>
      </div>
      <el-descriptions :column="2" border>
        <el-descriptions-item label="报价单">{{detail.quotation_number}} / V{{detail.revision}}</el-descriptions-item>
        <el-descriptions-item label="报价企业">{{detail.seller_name}}</el-descriptions-item>
        <el-descriptions-item label="客户">{{detail.customer_snapshot.customer_name}}</el-descriptions-item>
        <el-descriptions-item label="联系人">{{detail.customer_snapshot.contact_name || '—'}} / {{detail.customer_snapshot.phone || '—'}}</el-descriptions-item>
        <el-descriptions-item label="报价主题">{{detail.title}}</el-descriptions-item>
        <el-descriptions-item label="状态">{{detail.status}}{{detail.converted_at ? ' · 已转单' : ''}}</el-descriptions-item>
        <el-descriptions-item label="报价日期">{{detail.quote_date}}</el-descriptions-item>
        <el-descriptions-item label="有效期至">{{detail.valid_until}}</el-descriptions-item>
        <el-descriptions-item label="计划交付">{{detail.delivery_date}}</el-descriptions-item>
        <el-descriptions-item label="销售负责人">{{detail.owner_name}}</el-descriptions-item>
        <el-descriptions-item label="付款条件">{{detail.payment_terms || '—'}}</el-descriptions-item>
        <el-descriptions-item label="交货地点">{{detail.delivery_address || '—'}}</el-descriptions-item>
        <el-descriptions-item label="修订原因">{{detail.revision_reason || '—'}}</el-descriptions-item>
        <el-descriptions-item label="客户反馈">{{detail.feedback || '—'}}</el-descriptions-item>
      </el-descriptions>
      <el-table :data="detail.items">
        <el-table-column type="expand"><template #default="{row}"><p class="technical-details">{{[row.dn,row.pressure,row.material,row.connection,row.actuator].filter(Boolean).join(' / ') || '无技术规格'}}<br>{{row.technical_requirements}}</p></template></el-table-column>
        <el-table-column prop="product" label="产品" min-width="100" /><el-table-column prop="product_model" label="型号" />
        <el-table-column label="数量"><template #default="{row}">{{row.quantity}} {{row.unit}}</template></el-table-column>
        <el-table-column prop="unit_price" label="未税单价" min-width="110" />
        <el-table-column prop="discount_percent" label="折扣 %" />
        <el-table-column prop="net_amount" label="未税金额" min-width="110" />
        <el-table-column prop="tax_percent" label="税率 %" />
        <el-table-column prop="tax_amount" label="税额" />
        <el-table-column label="关联订单" min-width="150"><template #default="{row}">
          <router-link v-if="row.generated_order_id" :to="{name:'sales.orders',query:{order:row.generated_order_id}}">{{row.generated_order_id}}</router-link><span v-else>—</span>
        </template></el-table-column>
      </el-table>
      <p class="quote-summary">未税金额 {{detail.net_total}}　税额 {{detail.tax_total}}　运费（含税）{{detail.shipping_fee}}　<b>含税总额 {{detail.grand_total}} CNY</b></p>
      <p>{{detail.remark}}</p>
    </template>
    <el-empty v-else-if="data" description="未找到该报价" />
  </section>
</template>
<style scoped>
.inline-create-quotation { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 44px; box-sizing: border-box; margin-top: 8px; border: 1px dashed var(--edge); border-radius: 4px; background: var(--surface); color: var(--accent); font: inherit; cursor: pointer; }
.inline-create-quotation:hover { background: var(--soft); border-color: var(--accent); }
.inline-create-quotation:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.filter-row {flex-wrap:wrap;}
.filter-row label {display:flex;align-items:center;gap:8px;font-size:12px;}
.filter-row input {font:inherit;color:var(--text);background:var(--surface);border:1px solid var(--edge);padding:6px;border-radius:4px;}
.quote-actions {display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px;}
.quote-actions .el-button {margin-left:0;}
.quote-summary {text-align:right;line-height:2;}
.technical-details {white-space:pre-wrap;padding:12px 24px;}
</style>
