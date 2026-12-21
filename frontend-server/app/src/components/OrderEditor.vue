<script setup>
import {vFieldFeedback} from '../utils/fieldFeedback.js'
import {computed,ref,watch,onMounted} from 'vue'
import baseAxios from 'axios'
import {getSales} from '../composables/useSalesFlow.js'
import {addDays} from '../utils/quoteDocument.js'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import {currentUser} from '../stores/auth.js'
import AutoNumberField from './AutoNumberField.vue'
import CustomerPicker from './CustomerPicker.vue'
import ProductPicker from './ProductPicker.vue'
import QuotationProductPicker from './QuotationProductPicker.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import SalesLineHint from './SalesLineHint.vue'
import EditableDocumentTable from './common/EditableDocumentTable.vue'
import DocumentHeader from './common/DocumentHeader.vue'
import DocumentFooter from './common/DocumentFooter.vue'
import DocumentSummary from './common/DocumentSummary.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import {useEditProtection} from '../composables/useEditProtection.js'
import {loadBaseData,defaultCode} from '../stores/baseData.js'
import {quantityRules} from '../utils/orderQuantity.js'
import {quoteAmounts} from '../utils/quotation.js'
import '../assets/styles/sales-workspace.css'
import '../assets/styles/business-document.css'
const props=defineProps({order:Object}),emit=defineEmits(['close','saved'])
const numbering=useNumberReservation('orders',Boolean(props.order),()=>emit('close'))
const axios=numbering.client(baseAxios)
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date())
const legacy=props.order?.pricing_mode==='legacy',source=Boolean(props.order?.source_quotation_id)
const form=ref({price_reason:'',commitment_reason:'',customer_id:props.order?.customer_id||null,owner_name:props.order?props.order.owner_name||'':currentUser.value?.username||'',order_date:props.order?.order_date||today,
 payment_terms:props.order?.payment_terms||'',delivery_address:props.order?.delivery_address||'',shipping_fee:legacy?null:props.order?.shipping_fee??'0',remark:props.order?.remark||''})
const statuses=['待生产','生产中','待发运','已交付','已取消']
const defaultDueDate=ref(props.order?.due_date||'')
let previousDefaultDueDate=defaultDueDate.value
const newItem=()=>({line_id:null,product_id:null,product:'',product_model:'',quantity:1,unit:defaultCode('unit')||'台',line_unit_price:'',discount_percent:'0',tax_percent:'',
 status:'待生产',due_date:defaultDueDate.value,estimated_delivery_date:'',actual_delivery_date:'',priority:3,remark:'',_product_snapshot:null,_source:false,_legacy_note:false})
const items=ref(props.order?.items?.map(row=>({...newItem(),...Object.fromEntries(Object.keys(newItem()).filter(k=>k in row).map(k=>[k,row[k]])),line_id:row.line_id||row.order_id,
 line_unit_price:(legacy?row.unit_price:row.line_unit_price)??'',tax_percent:row.tax_percent??'',status:row.registered_status??row.status,actual_delivery_date:row.registered_status?row.registered_date:row.actual_delivery_date,
 _stage:row.status,_product_snapshot:row.product_snapshot,_source:Boolean(row.source_quotation_item_id),
 _legacy_note:legacy&&Boolean(row.remark?.includes('"报价单"')&&row.remark?.includes('"报价单运费"'))}))||[newItem()])
const totals=computed(()=>quoteAmounts(items.value.map(row=>({...row,unit_price:row.line_unit_price,discount_percent:legacy?'0':row.discount_percent,tax_percent:legacy?'0':row.tax_percent})),legacy?'0':form.value.shipping_fee))
function applyDefaultDueDate(){for(const row of items.value)if(!row.line_id&&(!row.due_date||row.due_date===previousDefaultDueDate))row.due_date=defaultDueDate.value;previousDefaultDueDate=defaultDueDate.value}
const busy=ref(false),error=ref(''),ready=ref(false)
const guard=useEditProtection({numbering,key:'sales-document:'+(props.order?.order_id||'new'),version:props.order?.version||'',state:()=>({form:form.value,items:items.value,defaultDueDate:defaultDueDate.value}),restore:saved=>{form.value={...form.value,...saved.form};items.value=saved.items||items.value;defaultDueDate.value=saved.defaultDueDate||'';previousDefaultDueDate=defaultDueDate.value},busy,close:()=>emit('close')})
onMounted(async()=>{try{await loadBaseData();ready.value=true}catch{error.value='单位字典读取失败，请关闭后重新打开；输入已保留'}})
const rules=ref(null)
onMounted(async()=>{
 if(props.order)return
 try{rules.value=await getSales('settings')}catch{error.value='销售规则读取失败，请核对税率及承诺交期'}
})
watch([rules,()=>form.value.order_date],([settings,date],old)=>{
 if(!settings?.lead_days||!date||props.order)return
 if(!defaultDueDate.value||defaultDueDate.value===addDays(old[1],settings.lead_days)){
  defaultDueDate.value=addDays(date,settings.lead_days)
  applyDefaultDueDate()
 }
})
function customerSelected(c){
 if(!c||source)return
 form.value.payment_terms=c.payment_terms||''
 form.value.delivery_address=c.shipping_address||c.address||''
 for(const row of items.value)if(row.product_id&&!row.line_id)priceSelection(row)
}
function priceSelection(row){
 row._selection={product:row.product_id,customer:form.value.customer_id,price:row.line_unit_price,tax:row.tax_percent}
}
function suggest(row,data,key){
 if(key!==row._selection||key.product!==row.product_id||key.customer!==form.value.customer_id||source)return
 if(row.line_unit_price===key.price) row.line_unit_price=data.price??''
 if(row.tax_percent===key.tax) row.tax_percent=data.tax??''
 row._selection=null
}
function choose(row,product){if(product){row.product_id=product.product_id;row.product=product.product_name;row.product_model=product.product_model||'';row.unit=product.unit;row._product_snapshot=product
 if(!source&&!legacy){row.line_unit_price='';row.tax_percent='';priceSelection(row)}
}}
function copy(row){return {...JSON.parse(JSON.stringify(row)),line_id:null,_source:false}}
const columns=[{key:'product',label:'产品',width:240,expand:true,required:true},{key:'product_model',label:'规格型号',width:130},
 {key:'quantity',label:'数量',width:90,type:'number',numeric:true,required:true},{key:'unit',label:'单位',width:80,required:true},
 {key:'line_unit_price',label:legacy?'单价（元）':'未税原价',width:120,numeric:true},{key:'discount_percent',label:'折扣率 %',width:90,numeric:true},
 {key:'tax_percent',label:'税率 %',width:90,numeric:true},{key:'net',label:'货款',width:120,numeric:true,readonly:true}]
async function save(){if(busy.value||!ready.value)return;busy.value=true;error.value='';try{
 const rows=items.value.map(row=>Object.fromEntries(Object.entries(row).filter(([key])=>!key.startsWith('_')).map(([key,value])=>[key,['line_unit_price','tax_percent','estimated_delivery_date','actual_delivery_date'].includes(key)&&value===''?null:value])))
 const body={...form.value,items:rows,...(props.order?{order_id:props.order.order_id,version:props.order.version}:{})}
 const {data}=await axios[props.order?'put':'post']('/api/sales-orders',body);guard.markSaved();emit('saved',data.order_id)
}catch(cause){error.value=cause.response?.data?.error||'订单保存失败，输入已保留，请重试'}finally{busy.value=false}}
</script>
<template><el-dialog append-to-body v-if="numbering.ready.value" class="crm-editor-dialog business-document order-document-dialog" :class="{'source-document':source||legacy}" data-density="compact" :model-value="true" :title="order?'编辑销售订单':'新增销售订单'" width="min(1440px,96vw)" top="3vh" :before-close="guard.requestClose">
<template #header="{titleId}"><DocumentHeader :title-id="titleId" :title="order?'编辑销售订单':'新增销售订单'" :identity="'订单编号：'+(order?.order_id||numbering.number.value)"/></template>
<form v-field-feedback @submit.prevent="save"><EditorDraftNotice :guard="guard"/><div class="order-editor-scroll"><section class="order-editor-card" aria-labelledby="order-basic-title"><h3 id="order-basic-title">基础信息</h3><fieldset :disabled="busy" aria-labelledby="order-basic-title">
<label><span>客户档案 <span class="required-mark">*</span></span><CustomerPicker v-model="form.customer_id" @select="customerSelected" :snapshot="order?.customer_snapshot" :disabled="busy||source"/></label>
<label>销售负责人<input v-model="form.owner_name" aria-label="销售负责人" maxlength="100"/></label><label><span>下单日期 <span class="required-mark">*</span></span><input v-model="form.order_date" aria-label="下单日期" type="date" required/></label>
<label v-if="!order"><span>默认承诺交付 <span class="required-mark">*</span></span><input v-model="defaultDueDate" required type="date" :min="form.order_date" aria-label="默认承诺交付日期" @change="applyDefaultDueDate"/></label>
</fieldset></section><section class="order-editor-card" aria-labelledby="order-items-title"><p v-if="!order&&rules&&!rules.lead_days" role="alert">销售规则未配置计划交付天数，请手动确认交期。</p><h3 id="order-items-title">产品明细</h3><p class="order-editor-note">重量、长度、面积和体积单位支持小数数量，最多6位；件、套等按整数填写。</p><p v-if="source" class="order-editor-note">产品、数量、计价资料和商务条款沿用已接受报价。交付安排及跟进资料可按实际维护。</p><p v-if="legacy" class="order-editor-note">历史单产品订单保留原货款口径，税额和整份报价运费未分摊；原成交快照与执行关联保持。</p>
<EditableDocumentTable v-model:rows="items" :columns="columns" :new-row="newItem" :copy-row="copy" :min-rows="source||legacy?items.length:1" :max-rows="source||legacy?items.length:100" :disabled="busy||!ready" label="订单产品明细" details-label="交付与说明" add-label="添加产品">
<template #cell-product="{row,index}"><QuotationProductPicker :model-value="row.product" :linked="Boolean(row.product_id)" :disabled="busy||source" :label="'产品 '+(index+1)" @select="choose(row,$event)" @unlink="row.product_id=null" @update:model-value="value=>{if(value!==row.product)row.product_id=null;row.product=value}"/></template>
<template #cell-product_model="{row,index}"><input v-model="row.product_model" :readonly="Boolean(row.product_id)||source" :disabled="busy" maxlength="100" :aria-label="'规格型号 '+(index+1)"/></template>
<template #cell-quantity="{row,index}"><input v-model="row.quantity" required type="number" :min="quantityRules(row.unit).min" max="2147483647" :step="quantityRules(row.unit).step" :inputmode="quantityRules(row.unit).step==='1'?'numeric':'decimal'" :readonly="source" :disabled="busy" :aria-label="'数量 '+(index+1)"/></template>
<template #cell-unit="{row,index}"><DictionarySelect v-model="row.unit" category="unit" :label="'单位 '+(index+1)" :historical="row._product_snapshot?.unit||order?.items?.find(item=>item.order_id===row.line_id)?.unit" :disabled="busy||Boolean(row.product_id)||source" required/></template>
<template v-for="key in ['line_unit_price','discount_percent','tax_percent']" :key="key" #[`cell-${key}`]="{row,index}"><input v-if="!legacy||key==='line_unit_price'" v-model="row[key]" :required="!legacy" inputmode="decimal" :readonly="source" :disabled="busy" :aria-label="columns.find(c=>c.key===key).label+' '+(index+1)" :placeholder="key==='line_unit_price'?'未定价':''" :pattern="key==='line_unit_price'?'[0-9]{1,12}([.][0-9]{1,4})?':'[0-9]{1,3}([.][0-9]{1,2})?'"/><span v-else>未单独登记</span></template>
<template #cell-net="{index}"><span>{{totals?.rows[index]?.net??'未定价'}}</span></template>
<template #details="{row,index}"><div class="order-line-fields"><label v-if="source&&!row.product_id" class="wide">核对并关联相同产品档案<ProductPicker :snapshot="row._product_snapshot" usage="sell" :disabled="busy" :label="'明细产品档案 '+(index+1)" @select="choose(row,$event)"/></label><label v-if="row._stage==='已签收'||row._stage==='已出库'">履约阶段<strong>{{row._stage}}</strong></label><label v-else>登记状态<select v-model="row.status" :disabled="busy" :aria-label="'明细状态 '+(index+1)" @change="row.status!=='已交付'&&(row.actual_delivery_date='')"><option v-for="status in statuses" :key="status">{{status}}</option></select></label>
<label><span>承诺交付日期 <span class="required-mark">*</span></span><input v-model="row.due_date" type="date" required :min="form.order_date" :disabled="busy" :aria-label="'承诺交付日期 '+(index+1)"/></label>
<label>预计交付日期<input v-model="row.estimated_delivery_date" type="date" :min="form.order_date" :disabled="busy" :aria-label="'预计交付日期 '+(index+1)"/></label>
<label v-if="row.status==='已交付'"><span>实际交付日期 <span class="required-mark">*</span></span><input v-model="row.actual_delivery_date" type="date" :min="form.order_date" required :disabled="busy" :aria-label="'实际交付日期 '+(index+1)"/></label>
<label>优先级<select v-model.number="row.priority" :disabled="busy" :aria-label="'优先级 '+(index+1)"><option v-for="(name,n) in ['最低','较低','普通','较高','最高']" :key="n" :value="n+1">{{name}}</option></select></label>
<label v-if="!row._legacy_note" class="wide">明细说明<textarea v-model="row.remark" rows="2" :disabled="busy" :aria-label="'明细说明 '+(index+1)" maxlength="10000"/></label><p v-else class="order-editor-note">历史转单资料保留原值，新增说明可填写在订单备注中。</p></div></template>
</EditableDocumentTable>
<template v-for="(item,i) in items" :key="i">
 <SalesLineHint v-if="item.product_id" :item="item" :index="i" :customer="form.customer_id" currency="CNY" :selection="item._selection" @suggest="(d,k)=>suggest(item,d,k)"/>
 <small v-else-if="item.product">第 {{i+1}} 行未关联产品档案，请先关联以核对库存和 BOM。</small>
</template>
</section><section class="order-editor-card" aria-labelledby="order-terms-title"><h3 id="order-terms-title">商务条款</h3><fieldset :disabled="busy" aria-labelledby="order-terms-title"><label>付款条件<input v-model="form.payment_terms" :readonly="source" aria-label="付款条件" maxlength="10000"/></label><label>交货地点<input v-model="form.delivery_address" :readonly="source" aria-label="交货地点" maxlength="10000"/></label><label v-if="!legacy">运费（含税）<input v-model="form.shipping_fee" :readonly="source" required inputmode="decimal" pattern="[0-9]{1,14}(\.[0-9]{1,2})?" aria-label="含税运费"/></label><label v-if="items.some(row=>row.line_id&&row.due_date!==order?.items?.find(x=>(x.line_id||x.order_id)===row.line_id)?.due_date)" class="wide">承诺交期变更原因<input v-model="form.commitment_reason" required maxlength="500"/></label><label v-if="!source&&!legacy" class="wide">调价原因<input v-model="form.price_reason" maxlength="500" placeholder="调整建议售价时必填，特价请先走产品报价审批"/></label><label class="wide">订单备注<textarea v-model="form.remark" rows="2" aria-label="订单备注" maxlength="10000"/></label></fieldset></section>
</div><DocumentFooter><template #notice><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert"/></template><template #state>{{items.length}} 项产品<p>{{guard.dirty.value?(guard.stored.value?'修改未提交 · 本地草稿已保存':'修改未提交'):'资料未修改'}}</p></template>
<template #summary><DocumentSummary v-if="!legacy" :net="totals?.net" :tax="totals?.tax" :shipping="form.shipping_fee" :total="totals?.total" currency="CNY"/><span v-else>历史货款：{{totals?.net??'未定价'}} 元</span></template><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!ready">保存订单</el-button></DocumentFooter></form></el-dialog></template>
<style scoped>
.order-document-dialog form{display:flex;flex-direction:column;min-height:0}.order-editor-scroll{display:flex;flex-direction:column;gap:14px;background:var(--canvas);padding:16px 20px;max-height:66vh;overflow:auto;container-type:inline-size}.order-editor-scroll fieldset{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px 20px;padding:0;margin:0;border:0}.order-editor-card{flex:none;min-width:0;padding:18px;background:var(--surface);border:1px solid var(--edge);border-radius:12px}.order-editor-card h3{font-size:14px;font-weight:650;line-height:22px;margin:0 0 14px}.order-editor-card h3+.order-editor-note{margin-top:-6px}.order-editor-scroll label{gap:6px;font-size:13px}.order-editor-scroll .wide{grid-column:1/-1}.order-editor-note{font-size:12px;color:var(--muted);line-height:1.8;margin:8px 0 12px}.order-line-fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px 20px}.order-line-fields label{display:flex;flex-direction:column}.order-line-fields :is(input,select,textarea){width:100%;min-width:0;background:var(--surface);color:var(--text);border:1px solid var(--edge);border-radius:4px;font:inherit}.source-document :deep(.document-add-line){display:none}.order-editor-scroll :deep(input[readonly]){background:var(--canvas);color:var(--muted)}@media(max-width:800px){.order-editor-scroll fieldset,.order-line-fields{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:500px){.order-editor-scroll fieldset,.order-line-fields{grid-template-columns:1fr}.order-editor-scroll{padding:12px;gap:12px}.order-editor-card{padding:14px}}
</style>

<style>
.crm-editor-dialog.order-document-dialog{display:flex;flex-direction:column;max-height:94dvh;padding:0;margin-block:3dvh}.order-document-dialog .el-dialog__header{flex:0 0 auto;padding:0 20px;border-bottom:1px solid var(--edge)}.order-document-dialog .el-dialog__headerbtn{top:2px;right:4px}.order-document-dialog .el-dialog__body{display:flex;flex:1 1 auto;min-height:0;overflow:hidden}.order-document-dialog .el-dialog__body>form{flex:1;min-width:0;min-height:0}.order-document-dialog .editor-draft-notice{margin:8px 20px 0}
</style>
