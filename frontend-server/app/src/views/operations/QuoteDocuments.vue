<script setup>
import {ref,computed,watch} from 'vue'
import axios from 'axios'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import RowActions from '../../components/common/RowActions.vue'
import {useResource} from '../../composables/useResource.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {canSell} from '../../stores/auth.js'
import {states} from '../../utils/quoteDocument.js'

const api='/api/quotes'
const selected=usePageQuery('document',{record:true})
const activeId=selected
const empty=()=>({keyword:'',status:'',dates:[],valid:[]})
const filters=ref(empty()),page=ref(1),busy=ref(false)
const filtered=computed(()=>Object.values(filters.value).some(v=>v?.length))
const list=useResource(async (params,signal)=>(await axios.get(api,{params,signal})).data,
  {retainData:(next,prev)=>JSON.stringify(next)===JSON.stringify(prev)})
const {data,loading,error}=list
let timer
function refresh(){
  clearTimeout(timer)
  if(!canSell.value)return
  const {keyword,status,dates,valid}=filters.value
  return list.load({keyword,status,from:dates?.[0],to:dates?.[1],valid_from:valid?.[0],valid_to:valid?.[1],page:page.value})
}
watch(filters,(_,prev,cleanup)=>{
  page.value=1
  list.reset()
  timer=setTimeout(refresh,240)
  cleanup(()=>clearTimeout(timer))
},{deep:true,immediate:true})
function changePage(n){page.value=n;refresh()}
const detail=useResource(async(id,signal)=>(await axios.get(api+'/'+id,{signal})).data)
const {data:doc}=detail
function loadDoc(){if(selected.value)detail.load(selected.value);else detail.reset()}
watch(selected,loadDoc,{immediate:true})
function select(id){selected.value=id}
function printUrl(id,action){return api+'/'+id+'/'+action}
function act(action,row){
  if(busy.value||!canSell.value)return
  if(action==='view'){select(row.id);return}
  if(action==='print'||action==='pdf'){window.open(printUrl(row.id,action),'_blank','noopener');return}
}
const columns=[
 ['product_name','产品名称',135],['model_spec','型号 / 技术规格',155],['unit','单位',65],['quantity','数量',90],
 ['unit_price','未税单价',95],['discount_rate','折扣率 %',88],['net_amount','未税金额',105],
 ['tax_rate','税率 %',82],['tax_amount','税额',88],['gross_amount','含税金额',110],['line_remark','行备注',120]
]
</script>
<template>
<DocumentWorkspace label="历史报价单" :selected="activeId" :rows="data?.items||[]" id-key="id"
  :loading="detail.loading.value" :ready="!!doc" :error="detail.error.value" :busy="busy" @select="select" @retry="loadDoc">
 <ListWorkspace title="历史报价单" register-label="历史报价单列表" :loading="loading" :error="error" :has-data="!!data"
  :total="data?.total||0" count-unit="张报价单" :page="data?.page||1" :page-size="20" :refresh="refresh"
  :filters-active="filtered" :reset-filters="()=>filters=empty()" :disabled="busy"
  @page-change="changePage">
  <template #heading-actions><router-link :to="{name:'sales.quotes'}"><el-button>返回产品报价</el-button></router-link></template>
  <template #filters>
   <label class="crm-search-field">搜索报价单<el-input v-model="filters.keyword" clearable placeholder="单号、标题或客户名称"/></label>
   <label>状态<el-select v-model="filters.status" clearable placeholder="全部状态" style="width:128px">
     <el-option v-for="(s,k) in states" :key="k" :value="k" :label="s"/></el-select></label>
   <label v-for="[key,label] in [['dates','报价日期'],['valid','有效期至']]" :key="key">{{label}}
    <el-date-picker v-model="filters[key]" type="daterange" range-separator="至" start-placeholder="起始日期" end-placeholder="结束日期" value-format="YYYY-MM-DD" style="width:246px"/>
   </label>
  </template>
  <el-table :data="data?.items||[]" row-key="id" :empty-text="filtered?'暂无符合条件的报价单':'暂无报价单'" @row-click="r=>select(r.id)">
   <el-table-column label="报价单号 / 报价标题" min-width="210">
    <template #default="{row}"><el-button link type="primary" @click.stop="select(row.id)">{{row.quote_no}}</el-button><small class="crm-secondary">{{row.title}}</small></template>
   </el-table-column>
   <el-table-column label="客户名称" min-width="190"><template #default="{row}">{{row.customer_name||'—'}}</template></el-table-column>
   <el-table-column prop="quote_date" label="报价日期" width="118"/>
   <el-table-column label="有效期至" width="128"><template #default="{row}">{{row.valid_until}}<small v-if="row.expired" class="expired">已过期</small></template></el-table-column>
   <el-table-column prop="gross_total" label="含税总额（元）" align="right" min-width="144"/>
   <el-table-column label="状态" width="108"><template #default="{row}"><span :class="['state',row.status]">{{states[row.status]}}</span></template></el-table-column>
   <el-table-column prop="sales_owner" label="销售负责人" min-width="116"/>
   <el-table-column label="操作" width="80" align="center" fixed="right"><template #default="{row}">
    <RowActions :label="row.quote_no" :disabled="busy" @command="cmd=>act(cmd,row)">
     <template #menu>
      <el-dropdown-item command="view">查看</el-dropdown-item>
      <el-dropdown-item command="print">{{row.status==='DRAFT'?'打印预览':'打印'}}</el-dropdown-item>
      <el-dropdown-item command="pdf">下载 PDF</el-dropdown-item>
     </template>
    </RowActions>
   </template></el-table-column>
  </el-table>
 </ListWorkspace>
 <template #document>
  <div class="document-title">
   <h2>{{doc.title}}　<span :class="['state',doc.status]">{{states[doc.status]}}</span>
    <small v-if="doc.expired" class="expired">已过期</small></h2>
   <div class="workspace-actions">
    <el-button @click="act('print',doc)">{{doc.status==='DRAFT'?'打印预览':'打印'}}</el-button>
    <el-button @click="act('pdf',doc)">下载 PDF</el-button>
   </div>
  </div>
  <h3>{{doc.quote_company_name}}</h3>
  <dl class="document-facts"><div v-for="[k,label] in [['quote_no','报价单号'],['quote_date','报价日期'],['valid_until','有效期至'],['sales_owner','销售负责人'],['customer_name','客户名称'],['contact_name','联系人'],['contact_phone','联系电话'],['currency','币种']]" :key="k"><dt>{{label}}</dt><dd>{{doc[k]||'—'}}</dd></div></dl>
  <el-table :data="doc.items" empty-text="暂无产品明细">
    <el-table-column v-for="([k,label,w],i) in columns" :key="k" :label="label" :min-width="w" :align="i>=3&&i<=9?'right':'left'">
      <template #default="{row}"><span class="break">{{row[k]??'—'}}</span></template>
    </el-table-column>
  </el-table>
  <dl class="sales-totals"><div><dt>未税合计</dt><dd>{{doc.net_total}}</dd></div><div><dt>税额合计</dt><dd>{{doc.tax_total}}</dd></div>
    <div><dt>运费 / 其他费用（含税）</dt><dd>{{doc.freight_amount}}</dd></div><div class="sales-total-final"><dt>含税总额（{{doc.currency}}）</dt><dd>{{doc.gross_total}}</dd></div></dl>
  <p v-if="doc.amount_in_words" class="words">人民币大写　{{doc.amount_in_words}}</p>
  <h3>商务条款</h3>
  <dl class="document-facts"><div v-for="[k,label] in [['payment_terms','付款条件'],['delivery_place','交货地点'],['delivery_period','交货周期'],['warranty','质保期']]" :key="k"><dt>{{label}}</dt><dd>{{doc[k]||'—'}}</dd></div></dl>
  <p class="break" v-if="doc.quote_note">报价说明　{{doc.quote_note}}</p>
  <p class="break" v-if="doc.internal_remark">内部备注　{{doc.internal_remark}}</p>
  <p class="break" v-if="doc.void_reason">作废原因　{{doc.void_reason}}</p>
 </template>
</DocumentWorkspace>
</template>
<style scoped>
label{display:grid;gap:6px;color:var(--muted);font-size:13px;font-weight:550}
.state{font-size:13px;color:var(--muted)}.state:before{content:'';display:inline-block;width:6px;height:6px;border-radius:50%;background:currentColor;margin-right:6px;vertical-align:middle}
.FINALIZED{color:var(--accent)}.danger,.VOID{color:var(--el-color-danger)}
.expired{display:block;font-size:12px;color:var(--el-color-warning-dark-2)}
h3{font-size:16px;margin:20px 0 12px}.words{text-align:right;color:var(--muted)}.break{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
