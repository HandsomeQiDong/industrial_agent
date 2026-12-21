<script setup>
import {ref,computed,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import axios from 'axios'
import {ElMessage,ElMessageBox} from 'element-plus'
import ListWorkspace from '../../components/common/ListWorkspace.vue'
import DocumentWorkspace from '../../components/common/DocumentWorkspace.vue'
import RowActions from '../../components/common/RowActions.vue'
import QuoteDocumentEditor from '../../components/QuoteDocumentEditor.vue'
import {useResource} from '../../composables/useResource.js'
import {usePageQuery} from '../../composables/usePageQuery.js'
import {currentUser,canSell} from '../../stores/auth.js'
import {addDays,blankLine,states,storedGross} from '../../utils/quoteDocument.js'

const api='/api/quotes'
const route=useRoute(),router=useRouter()
const selected=usePageQuery('document',{record:true})
const legacy=usePageQuery('quote',{record:true,clear:['customer']})
const activeId=computed(()=>legacy.value||selected.value)
const empty=()=>({keyword:'',status:'',dates:[],valid:[]})
const filters=ref(empty()),page=ref(1),busy=ref(false),editor=ref(null),options=ref(null)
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
const detail=useResource(async(id,historical,signal)=>{
  if(!historical)return (await axios.get(api+'/'+id,{signal})).data
  // Preserve inbound links to historical snapshots, without exposing legacy actions.
  const {data:{selected:q}}=await axios.get('/api/quotations',{params:{selected:id},signal})
  if(!q)return null
  const customer=q.customer_snapshot||{}
  return {quote_no:q.quotation_number,title:q.title,quote_company_name:q.seller_name,
    quote_date:q.quote_date,valid_until:q.valid_until,customer_name:customer.customer_name,
    contact_name:customer.contact_name,contact_phone:customer.phone,sales_owner:q.owner_name,
    currency:q.currency,items:(q.items||[]).map(i=>({...i,product_name:i.product,model_spec:[i.product_model,i.dn,i.pressure,i.material,i.connection,i.actuator,i.technical_requirements].filter(Boolean).join('\n'),
      gross_amount:storedGross(i),
      discount_rate:i.discount_percent,tax_rate:i.tax_percent})),net_total:q.net_total,tax_total:q.tax_total,
    freight_amount:q.shipping_fee,gross_total:q.grand_total,payment_terms:q.payment_terms,
    delivery_place:q.delivery_address,delivery_period:q.delivery_date,quote_note:q.remark}
})
const {data:doc}=detail
function loadDoc(){if(activeId.value)detail.load(activeId.value,!!legacy.value);else detail.reset()}
watch([selected,legacy],loadDoc,{immediate:true})
function select(id){
  if(legacy.value&&!canSell.value){
    if(route.query.customer)router.replace({name:'sales.customers',query:{customer:route.query.customer}})
    else router.replace({name:'sales.orders'})
  }else if(legacy.value)legacy.value=''
  else selected.value=id
}
function printUrl(id,action){return api+'/'+id+'/'+action}
function newForm(o,no,c){
  return {title:'产品报价单',quote_no:no,quote_company_name:o.company_name,customer_id:c?.customer_id||null,
    customer_name:c?.customer_name||'',contact_name:c?.contact_name||'',contact_phone:c?.phone||'',
    quote_date:o.today,valid_until:addDays(o.today,o.validity_days),sales_owner_id:currentUser.value.user_id,
    currency:'CNY',freight_amount:'0',items:[blankLine()],payment_terms:c?.payment_terms||'月结30天',
    delivery_place:c?.shipping_address||c?.address||'',delivery_period:'',warranty:'',quote_note:'',internal_remark:''}
}
async function act(action,row,customerId=''){
  if(busy.value||!canSell.value)return
  if(action==='view'){select(row.id);return}
  const path=row&&api+'/'+row.id
  if(action==='print'||action==='pdf'){window.open(printUrl(row.id,action),'_blank','noopener');return}
  busy.value=true
  try{
    if(action==='void'){
      const {value}=await ElMessageBox.prompt('作废后内容锁定，打印将显示作废水印。','作废 '+row.quote_no,
        {inputPlaceholder:'作废原因（选填）',inputValidator:v=>!v||v.length<=500||'最多 500 字',confirmButtonText:'确认作废',type:'warning'})
      await axios.post(path+'/void',{version:row.version,void_reason:value||''})
      ElMessage.success('报价单已作废')
      refresh();loadDoc();return
    }
    options.value=(await axios.get(api+'/options')).data
    if(action==='copy'){
      if(row.status==='VOID')await ElMessageBox.confirm('来源已作废，仍要复制为新草稿吗？','复制报价单')
      editor.value=(await axios.post(path+'/copy')).data
      ElMessage.success('已复制为新草稿')
      refresh()
    }else if(action==='edit'){
      const {data:q}=await axios.get(path)
      if(q.status!=='DRAFT'){refresh();loadDoc();ElMessage.warning('报价单已锁定');return}
      editor.value=q
    }else{
      const c=customerId?(await axios.get('/api/customers',{params:{selected:customerId}})).data.selected:null
      if(customerId&&c?.customer_id!==customerId){ElMessage.error('请核对客户档案');return}
      const {data:{quote_no}}=await axios.post(api+'/reserve')
      editor.value=newForm(options.value,quote_no,c)
    }
  }catch(e){
    if(!['cancel','close'].includes(e))ElMessage.error(e.response?.data?.error||'操作失败，请刷新后重试')
  }finally{busy.value=false}
}
watch(()=>route.query.create,async flag=>{
  if(flag!=='1'||!canSell.value)return
  const customer=route.query.customer
  await router.replace({query:{}})
  if(route.name==='sales.quotes')act('new',null,customer)
},{immediate:true})
function saved(q){
  refresh()
  if(q.status==='FINALIZED'){
    editor.value=null
    if(selected.value===q.id)loadDoc()
    else selected.value=q.id
  }else{
    editor.value=q
    if(selected.value===q.id)loadDoc()
  }
}
function close(){
  const id=editor.value?.id
  editor.value=null
  if(selected.value&&id&&selected.value!==id)selected.value=id
}
const columns=[
 ['product_name','产品名称',135],['model_spec','型号 / 技术规格',155],['unit','单位',65],['quantity','数量',90],
 ['unit_price','未税单价',95],['discount_rate','折扣率 %',88],['net_amount','未税金额',105],
 ['tax_rate','税率 %',82],['tax_amount','税额',88],['gross_amount','含税金额',110],['line_remark','行备注',120]
]
</script>
<template>
<DocumentWorkspace label="产品报价" :selected="activeId" :rows="legacy?[]:data?.items||[]" id-key="id"
  :loading="detail.loading.value" :ready="!!doc" :error="detail.error.value" :busy="busy" @select="select" @retry="loadDoc">
 <ListWorkspace title="产品报价" register-label="报价单列表" :loading="loading" :error="error" :has-data="!!data"
  :total="data?.total||0" count-unit="张报价单" :page="data?.page||1" :page-size="20" :refresh="refresh"
  :filters-active="filtered" :reset-filters="()=>filters=empty()" :disabled="busy"
  :create-label="canSell?'新建报价单':''" @create="act('new')" @page-change="changePage">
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
      <el-dropdown-item v-if="row.status==='DRAFT'" command="edit">编辑</el-dropdown-item>
      <el-dropdown-item command="copy">复制为新报价单</el-dropdown-item>
      <el-dropdown-item command="print">{{row.status==='DRAFT'?'打印预览':'打印'}}</el-dropdown-item>
      <el-dropdown-item command="pdf">下载 PDF</el-dropdown-item>
      <el-dropdown-item v-if="row.status!=='VOID'" divided command="void"><span class="danger">作废</span></el-dropdown-item>
     </template>
    </RowActions>
   </template></el-table-column>
  </el-table>
 </ListWorkspace>
 <template #document>
  <div class="document-title">
   <h2>{{doc.title}}　<span :class="['state',doc.status]">{{legacy?'历史报价':states[doc.status]}}</span>
    <small v-if="doc.expired" class="expired">已过期</small></h2>
   <div v-if="!legacy" class="workspace-actions">
    <el-button v-if="doc.status==='DRAFT'" type="primary" :disabled="busy" @click="act('edit',doc)">编辑草稿</el-button>
    <el-button :disabled="busy" @click="act('copy',doc)">复制为新报价单</el-button>
    <el-button @click="act('print',doc)">{{doc.status==='DRAFT'?'打印预览':'打印'}}</el-button>
    <el-button @click="act('pdf',doc)">下载 PDF</el-button>
    <el-button v-if="doc.status!=='VOID'" :disabled="busy" type="danger" text @click="act('void',doc)">作废</el-button>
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
<QuoteDocumentEditor v-if="editor" :key="editor.id?editor.id+'-'+editor.version:editor.quote_no" :initial="editor" :options="options" @close="close" @saved="saved"/>
</template>
<style scoped>
label{display:grid;gap:6px;color:var(--muted);font-size:13px;font-weight:550}
.state{font-size:13px;color:var(--muted)}.state:before{content:'';display:inline-block;width:6px;height:6px;border-radius:50%;background:currentColor;margin-right:6px;vertical-align:middle}
.FINALIZED{color:var(--accent)}.danger,.VOID{color:var(--el-color-danger)}
.expired{display:block;font-size:12px;color:var(--el-color-warning-dark-2)}
h3{font-size:16px;margin:20px 0 12px}.words{text-align:right;color:var(--muted)}.break{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
