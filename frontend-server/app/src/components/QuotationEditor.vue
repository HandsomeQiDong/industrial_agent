<script setup>
import {vFieldFeedback} from '../utils/fieldFeedback.js'
import CompactForm from './common/CompactForm.vue'
import FormField from './common/FormField.vue'
import DictionarySelect from './common/DictionarySelect.vue'
import DocumentHeader from './common/DocumentHeader.vue'
import DocumentFooter from './common/DocumentFooter.vue'
import DocumentSummary from './common/DocumentSummary.vue'
import { Tickets, Document, Box, Van } from '@element-plus/icons-vue'
import { ElMessageBox } from 'element-plus'
import { baseData, baseDataError, loadBaseData, defaultCode, currencyLabel, currencySymbol, formatAmount } from '../stores/baseData.js'
import '../assets/styles/business-document.css'
import SalesLineHint from './SalesLineHint.vue'
import {getSales} from '../composables/useSalesFlow.js'
import EditableDocumentTable from './common/EditableDocumentTable.vue'
import ProductAttributes from './ProductAttributes.vue'
import QuotationProductPicker from './QuotationProductPicker.vue'
import { computed, ref, onBeforeUnmount, onMounted, nextTick, watch } from 'vue'
import baseAxios from 'axios'
import {useNumberReservation} from '../composables/useNumberReservation.js'
import '../assets/styles/sales-workspace.css'
import '../assets/styles/quotation-editor.css'
import { brand } from '../config/platform.js'
import { canSell, currentUser } from '../stores/auth.js'
import { quoteAmounts } from '../utils/quotation.js'
import { quantityRules, quantityError } from '../utils/orderQuantity.js'
import { quotationCustomer } from '../utils/quotationCustomer.js'
import CustomerPicker from './CustomerPicker.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
const props = defineProps({ quote: Object, initialCustomer:Object, light:Boolean, copyFrom:Object, draftClient:Object })
const emit = defineEmits(['close','saved'])
const numbering=useNumberReservation('quotations',Boolean(props.quote),()=>emit('close'),props.draftClient?.reservationConfig)
const axios=numbering.client(props.draftClient || baseAxios)
const today = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Shanghai'}).format(new Date())
function plusDays(iso,days){
 if(!iso||days==null)return ''
 const d=new Date(iso+'T00:00:00Z')
 d.setUTCDate(d.getUTCDate()+days)
 return d.toISOString().slice(0,10)
}
const rules=ref({validity_days:30,lead_days:null})
const selections=new WeakMap()
function suggest(item,info,token){
 if(selections.get(item)!==token || busy.value || token.currency!==form.value.currency)return
 if(item.unit_price===token.price && info.price!=null)item.unit_price=token.price=String(info.price)
 if(item.tax_percent===token.tax && info.tax!=null)item.tax_percent=token.tax=String(info.tax)
}
const defaults = {price_reason:'', title:'', customer_id:props.initialCustomer?.customer_id||'', seller_name:brand.company, owner_name:props.initialCustomer?.owner_name||currentUser.value?.username || '',
  currency:props.quote?.currency || defaultCode('currency'), quote_date:today, valid_until:plusDays(today,30), delivery_date:'', delivery_address:props.initialCustomer?.shipping_address||props.initialCustomer?.address||'', payment_terms:props.initialCustomer?.payment_terms||'', shipping_fee:'0', remark:'' }
if (props.light) defaults.title = (props.initialCustomer?.customer_name || '') + '报价'
// Copy commercial terms and editable lines only. A copy gets its own dates, reservation and draft.
const source = props.quote || props.copyFrom
const resetForCopy = ['quote_date', 'valid_until', 'delivery_date', 'price_reason', 'customer_id']
const form = ref(Object.fromEntries(Object.keys(defaults).map(k => [k,
  !props.quote && resetForCopy.includes(k) ? defaults[k] : source?.[k] ?? defaults[k]
])))
watch(()=>[form.value.quote_date,rules.value],([day,rule],[oldDay,oldRule])=>{
 if(props.quote||!day)return
 for(const [field,key] of [['valid_until','validity_days'],['delivery_date','lead_days']]){
   if(form.value[field]===plusDays(oldDay,oldRule[key]))form.value[field]=plusDays(day,rule[key])
 }
},{flush:'sync'})
const newItem = () => ({_product_snapshot:null,product_id:null,product:'',product_model:'',dn:'',pressure:'',material:'',connection:'',actuator:'',
  technical_requirements:'',quantity:1,unit:defaultCode('unit'),unit_price:'0',discount_percent:'0',tax_percent:'0'})
function editableItem(item) {
  const row = newItem()
  for (const key of Object.keys(row)) row[key] = item[key] ?? ''
  row.product_id = item.product_id || null
  row._product_snapshot = item.product_snapshot || null
  if (props.copyFrom && row._product_snapshot) row._product_snapshot = JSON.parse(JSON.stringify(row._product_snapshot))
  return row
}
const items = ref(source?.items?.length ? source.items.map(editableItem) : [newItem()])
const totals = computed(() => quoteAmounts(items.value, form.value.shipping_fee))
const quantityIssue = computed(() => {
  for (const [index, item] of items.value.entries()) {
    const message = quantityError(item.quantity, item.unit)
    if (message) return '产品 ' + (index + 1) + '：' + message
  }
  return ''
})
const busy = ref(false)
const error = ref(''), catalogReady = ref(false), changingCurrency = ref(false)
async function readCatalog(force=false) {
  const pristine=!guard.dirty.value, hadDraft=Boolean(guard.draft.value)
  try {
    const current=form.value
    const [,config]=await Promise.all([loadBaseData(force),getSales('settings').catch(()=>null)])
    const untouched=pristine && !hadDraft && current===form.value && !guard.dirty.value
    if(config&&current===form.value&&!props.quote)rules.value=config
    if(!form.value.currency)form.value.currency=defaultCode('currency')
    items.value.forEach(item=>{if(!item.unit)item.unit=defaultCode('unit')})
    catalogReady.value=true
    // Async defaults are not user edits. Never discard a stored restorable draft.
    if(untouched)guard.markSaved()
  } catch { catalogReady.value=false }
}
onMounted(()=>{readCatalog();nextTick(resizeRemark)})
function historicalUnit(item) {
  return props.quote?.items?.find(i=>i.product===item.product && (i.product_model||'')===(item.product_model||'') && i.unit===item.unit)?.unit
}
const choicesValid=computed(()=>{
  if(!catalogReady.value || !form.value.currency || !items.value.length)return false
  const active=(category,code)=>baseData.value.some(i=>i.category===category && i.code===code && i.is_active)
  if(!active('currency',form.value.currency) && form.value.currency!==(props.quote?.currency||null))return false
  const legacyCounts=new Map()
  for(const item of props.quote?.items||[]){const key=JSON.stringify([item.product,item.product_model||'',item.unit]);legacyCounts.set(key,(legacyCounts.get(key)||0)+1)}
  return items.value.every(item=>{
    if(active('unit',item.unit))return true
    const key=JSON.stringify([item.product,item.product_model||'',item.unit]),count=legacyCounts.get(key)||0
    legacyCounts.set(key,count-1);return count>0
  })
})
async function changeCurrency(code) {
  if(code===form.value.currency || changingCurrency.value || busy.value)return
  changingCurrency.value=true
  try {
    if(items.value.some(i=>/[1-9]/.test(String(i.unit_price))) || /[1-9]/.test(form.value.shipping_fee))
      await ElMessageBox.confirm('切换为 '+currencyLabel(code)+' 后不会自动换算数量、单价或运费，请核对现有金额。','核对报价币种',{confirmButtonText:'切换并核对',cancelButtonText:'取消',type:'warning'})
    form.value.currency=code
  } catch { /* Keep the previous currency when cancelled. */ }
  finally { changingCurrency.value=false }
}
const remarkInput=ref(null)
function resizeRemark(){const el=remarkInput.value;if(el){el.style.height='auto';el.style.height=Math.min(84,Math.max(30,el.scrollHeight+2))+'px'}}
watch(()=>form.value.remark,()=>nextTick(resizeRemark))
const draftId = props.quote?.quotation_id || (props.copyFrom ? 'copy:'+props.copyFrom.quotation_id :
  props.initialCustomer?.customer_id ? 'new:'+props.initialCustomer.customer_id : 'new')
const guard = useEditProtection({numbering, key: (props.light ? 'sales-lite:quotation:' : 'quotation:') + draftId, version: source?.version || '',
  state: () => ({ form: form.value, items: items.value }),
  restore: saved => { if (saved.form && Array.isArray(saved.items)) { form.value = { ...form.value, ...saved.form }; items.value = saved.items.length ? saved.items.map(item => ({...newItem(), ...item})) : [newItem()] } },
  busy, close: () => emit('close') })
function chooseCustomer(customer) {
  if(customer) {
    form.value.delivery_address = customer.shipping_address || customer.address || ''
    form.value.payment_terms = customer.payment_terms || ''
  }
}
const disabledReason=computed(()=>!form.value.customer_id?'请先选择客户':!choicesValid.value?'请核对币种和单位':changingCurrency.value?'正在更新币种':!totals.value?quantityIssue.value||'请核对明细数量、单价、税率和运费':'')
async function save() {
  if(busy.value || changingCurrency.value || !choicesValid.value) return
  if(props.light && (!canSell.value || !props.draftClient)) return
  if(props.light && (form.value.customer_id !== props.initialCustomer?.customer_id || (props.quote && props.quote.status !== '草稿'))) {
    error.value='客户或报价状态已变化，请重新打开报价'
    return
  }
  if(quantityIssue.value){error.value=quantityIssue.value;return}
  busy.value = true
  error.value = ''
  try {
    const body = {...form.value,items:items.value.map(({_product_snapshot,...item})=>item)}
    let result
    if(props.quote) result = await axios.put('/api/quotations',{...body,quotation_id:props.quote.quotation_id,version:props.quote.version})
    else result = await axios.post('/api/quotations',body)
    guard.markSaved()
    emit('saved',result.data.quotation_id)
  } catch(cause) { error.value = cause.response?.data?.error || '报价保存失败' }
  finally { busy.value = false }
}
const headerFields = [
  ['title','报价主题','text'],['seller_name','报价企业','text'],['owner_name','销售负责人','text'],
  ['quote_date','报价日期','date'],['valid_until','有效期至','date'],['delivery_date','计划交付','date'],
]
const columns = [
  {key:'product',label:'产品',width:210,required:true,expand:true},
  {key:'product_model',label:'型号',width:144,maxlength:100},
  {key:'quantity',label:'数量',width:84,required:true,numeric:true},
  {key:'unit',label:'单位',width:78,required:true,maxlength:20},
  {key:'unit_price',label:'未税单价',width:120,required:true,inputmode:'decimal',numeric:true},
  {key:'discount_percent',label:'折扣率 %',width:78,required:true,inputmode:'decimal',numeric:true},
  {key:'tax_percent',label:'税率 %',width:78,required:true,inputmode:'decimal',numeric:true},
  {key:'net_amount',label:'未税金额',width:116,readonly:true,numeric:true},
]
const suggestions = new AbortController()
onBeforeUnmount(()=>suggestions.abort())
async function selectProduct(item, product) {
  if(props.light || (item.product_id && item.product_id!==product.product_id)){
    item.unit_price=props.light?'':'0'
    item.tax_percent=props.light?'':'0'
  }
  selections.set(item,{price:item.unit_price,tax:item.tax_percent,currency:form.value.currency})
  item._product_snapshot=JSON.parse(JSON.stringify(product))
  item.product_id=product.product_id
  item.product = product.product_name
  item.product_model = product.product_model || ''
  item.unit = product.unit
  for(const key of ['dn','pressure','material','connection','actuator'])item[key]=product[key]||''
  if(!item.technical_requirements)item.technical_requirements=product.technical_requirements||''
  if(props.light){
    const token=selections.get(item)
    try {
      const info=await getSales('product',{product_id:product.product_id,customer_id:form.value.customer_id,currency:token.currency},suggestions.signal)
      if(item.product_id===product.product_id) suggest(item,info,token)
    } catch {
      // Keep price and tax blank for manual entry when no suggestion is available.
    }
  }
}
function technicalStatus(item) {
  if(item.product_id&&item._product_snapshot?.attribute_schema)return '档案属性 '+item._product_snapshot.attribute_schema.length+' 项'
  const count = technicalFields.filter(([key]) => String(item[key] || '').trim()).length
  return count ? '已填 '+count+'/6' : '未填写'
}
const technicalFields = [['dn','DN'],['pressure','公称压力'],['material','阀体材质'],['connection','连接方式'],['actuator','驱动方式'],['technical_requirements','技术要求']]
</script>
<template>
  <el-dialog v-if="numbering.ready.value" class="crm-editor-dialog quote-editor-dialog business-document" data-density="compact" append-to-body align-center :model-value="true" width="min(1680px,90vw)" :before-close="guard.requestClose">
    <template #header="{titleId}"><DocumentHeader :title-id="titleId" :title="quote ? '编辑报价草稿' : copyFrom ? '复制为新报价' : '新建报价'" :identity="'报价编号：'+(quote ? quote.quotation_number : numbering.number.value)" :version="'V'+(quote?.revision??1)" /></template>
    <form v-field-feedback @submit.prevent="save" class="quote-editor">
      <EditorDraftNotice v-if="guard.draft.value" :guard="guard" />
      <div class="quote-document-scroll">
        <p v-if="baseDataError" class="quote-catalog-error" role="alert">{{baseDataError}} <el-button text :disabled="busy" @click="readCatalog(true)">重新读取</el-button></p>
        <section class="quote-form-card" aria-labelledby="quote-basic-title"><div class="quote-card-heading"><el-icon aria-hidden="true"><Document/></el-icon><h3 id="quote-basic-title">基础信息</h3></div>
        <p v-if="!quote&&!rules.lead_days" class="quote-catalog-error">尚未设置计划交付天数，请填写计划交付日期。</p>
        <CompactForm title="基础信息" class="quote-head-fields" :disabled="busy">
          <FormField label="客户" required>
            <input v-if="light" :value="initialCustomer.customer_name" readonly aria-label="客户" />
            <CustomerPicker v-else v-model="form.customer_id" search-icon :disabled="busy" :snapshot="quote ? quotationCustomer(quote) : initialCustomer" @select="chooseCustomer" />
          </FormField>
          <FormField v-for="[key,label,type] in headerFields" :key="key" :label="label" required>
            <input v-model="form[key]" :aria-label="label" :title="type==='text'?form[key]:undefined" :type="type" required :min="type==='date' && key!=='quote_date' ? form.quote_date : undefined" :maxlength="key==='owner_name' ? 100 : 200" />
          </FormField>
          <FormField label="币种" required><DictionarySelect :model-value="form.currency" category="currency" label="币种" :historical="quote?.currency" :disabled="busy || !catalogReady || changingCurrency" required @update:model-value="changeCurrency" /></FormField>
        </CompactForm></section>
        <section class="quote-form-card quote-products" aria-labelledby="quote-line-title">
          <EditableDocumentTable v-model:rows="items" :columns="columns" :new-row="newItem" :copy-row="row=>JSON.parse(JSON.stringify(row))" :disabled="busy || !catalogReady" :detail-status="technicalStatus" :detail-filled="item=>Boolean(item.product_id&&item._product_snapshot?.attribute_schema?.length)||technicalFields.some(([key])=>String(item[key]||'').trim())" add-at-top>
            <template #heading><div class="quote-card-heading quote-products-heading"><el-icon aria-hidden="true"><Box/></el-icon><h3 id="quote-line-title">产品明细</h3><span class="quote-line-count" aria-live="polite">{{items.length}} 项</span></div></template>
            <template #tools><el-popover trigger="click" :width="280"><template #reference><button type="button" class="quote-keyboard-help" aria-label="键盘操作帮助"><el-icon aria-hidden="true"><Tickets /></el-icon></button></template><p>Tab / Enter 切换单元格；Shift 反向切换；Alt + ↑↓ 切换产品行。下拉展开时由选项列表处理按键。</p></el-popover></template>
            <template #cell-product="{row,index,disabled}"><QuotationProductPicker :model-value="row.product" :linked="Boolean(row.product_id)" @unlink="row.product_id=null" @update:model-value="value=>{if(value!==row.product)row.product_id=null;row.product=value}" :label="'产品 '+(index+1)" :disabled="disabled" @select="selectProduct(row,$event)" /></template>
            <template #cell-product_model="{row,index,disabled}"><input v-model="row.product_model" :readonly="Boolean(row.product_id)" :tabindex="row.product_id?-1:0" :disabled="disabled" maxlength="100" :aria-label="'型号 '+(index+1)" :title="row.product_id?'型号沿用产品档案，修改产品名称可解除关联':undefined" /></template>
            <template #cell-quantity="{row,index,disabled}"><input :value="row.quantity" @input="row.quantity=$event.target.value" required type="number" :min="quantityRules(row.unit).min" max="2147483647" :step="quantityRules(row.unit).step" :inputmode="quantityRules(row.unit).step==='1'?'numeric':'decimal'" :disabled="disabled" :aria-label="'数量 '+(index+1)" :aria-invalid="quantityError(row.quantity,row.unit)?'true':undefined"/></template>
            <template #cell-unit="{row,index,disabled}"><DictionarySelect v-model="row.unit" category="unit" :label="'单位 '+(index+1)" :historical="historicalUnit(row)" :disabled="disabled || Boolean(row.product_id)" required /></template>
            <template #cell-net_amount="{index}"><output class="quote-line-amount" :aria-label="'未税金额 '+(index+1)">{{formatAmount(totals?.rows[index]?.net)}}</output></template>
            <template #details="{row,index,disabled}">
              <div class="quote-technical-heading"><strong>产品 {{index+1}} · 技术规格</strong><span>{{row.product_id?'关键规格沿用产品档案；客户特殊要求填写在技术要求中':'仅编辑本行临时产品参数'}}</span></div>
              <ProductAttributes v-if="row.product_id&&row._product_snapshot?.attribute_schema" :schema="row._product_snapshot.attribute_schema" :model-value="row._product_snapshot.attributes" readonly/>
              <div class="quote-technical-fields">
                <FormField v-for="[key,label] in technicalFields.filter(([key])=>!row.product_id||!row._product_snapshot?.attribute_schema||key==='technical_requirements')" :key="key" :label="label" :class="{'technical-wide':key==='technical_requirements'}">
                  <textarea v-if="key==='technical_requirements'" v-model="row[key]" :disabled="disabled" rows="1" :aria-label="label+' '+(index+1)" />
                  <input v-else v-model="row[key]" :readonly="Boolean(row.product_id)" :class="{'system-number':row.product_id}" :disabled="disabled" :maxlength="['dn','pressure'].includes(key) ? 50 : 100" :aria-label="label+' '+(index+1)" />
                </FormField>
              </div>
            </template>
          </EditableDocumentTable>
          <template v-if="!light">
            <template v-for="(item,i) in items" :key="i">
              <SalesLineHint v-if="item.product_id" :item="item" :index="i" :customer="form.customer_id" :currency="form.currency" :selection="selections.get(item)" @suggest="(info,token)=>suggest(item,info,token)" />
              <small v-else-if="item.product">第 {{i+1}} 行未关联产品档案，请先关联以核对库存和 BOM。</small>
            </template>
          </template>
        </section>
        <section class="quote-form-card" aria-labelledby="quote-commercial-title"><div class="quote-card-heading"><el-icon aria-hidden="true"><Van/></el-icon><h3 id="quote-commercial-title">商务与交付</h3></div>
        <CompactForm title="商务与交付" class="quote-commercial-fields" :disabled="busy">
          <FormField label="运费（含税）" required><span class="quote-money-input"><span v-if="currencySymbol(form.currency)" aria-hidden="true">{{currencySymbol(form.currency)}}</span><input v-model="form.shipping_fee" inputmode="decimal" required aria-label="含税运费" :title="'含税运费 · '+currencyLabel(form.currency)" /></span></FormField>
          <FormField label="付款条件"><input v-model="form.payment_terms" aria-label="付款条件" :title="form.payment_terms" /></FormField>
          <FormField label="交货地点"><input v-model="form.delivery_address" aria-label="交货地点" :title="form.delivery_address" /></FormField>
          <FormField class="quote-remark" :label="light?'调价说明':'调价原因'" v-if="light || items.some(i=>i.product_id)"><input v-model="form.price_reason" maxlength="500" placeholder="修改建议单价时填写" /></FormField>
          <FormField class="quote-remark" label="报价备注"><textarea ref="remarkInput" v-model="form.remark" rows="2" aria-label="报价备注" @input="resizeRemark" /></FormField>
        </CompactForm></section>
      </div>
      <DocumentFooter>
        <template #notice><p v-if="quantityIssue" class="quote-catalog-error" role="alert">{{quantityIssue}}</p><el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" /><p v-if="catalogReady && !choicesValid" class="quote-catalog-error" role="alert">币种或单位未启用，请选择启用的选项；历史停用单位仅能由原产品行保留。</p><p v-if="!totals" class="quote-catalog-error" role="alert">请检查数量、单价、折扣、税率和运费格式</p></template>
        <template #summary><DocumentSummary show-symbol :net="totals?.net" :tax="totals?.tax" :shipping="form.shipping_fee" :total="totals?.total" :currency="form.currency" /></template>
        <small v-if="disabledReason" role="status">{{disabledReason}}</small>
        <el-button :disabled="busy || changingCurrency" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!totals || !form.customer_id || !choicesValid || changingCurrency">保存草稿</el-button>
      </DocumentFooter>
    </form>
  </el-dialog>
</template>
