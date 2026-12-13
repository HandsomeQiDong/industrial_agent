<script setup>
import AutoNumberField from './AutoNumberField.vue'
import StatusLabel from './common/StatusLabel.vue'
import EditableDocumentTable from './common/EditableDocumentTable.vue'
import QuotationProductPicker from './QuotationProductPicker.vue'
import { computed, ref } from 'vue'
import axios from 'axios'
import '../assets/styles/sales-workspace.css'
import '../assets/styles/quotation-editor.css'
import { brand } from '../config/platform.js'
import { currentUser } from '../stores/auth.js'
import { quoteAmounts } from '../utils/quotation.js'
import CustomerPicker from './CustomerPicker.vue'
import EditorDraftNotice from './EditorDraftNotice.vue'
import { useEditProtection } from '../composables/useEditProtection.js'
const props = defineProps({ quote: Object })
const emit = defineEmits(['close','saved'])
const today = new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Shanghai'}).format(new Date())
const defaults = { title:'', customer_id:'', seller_name:brand.company, owner_name:currentUser.value?.username || '',
  quote_date:today, valid_until:today, delivery_date:today, delivery_address:'', payment_terms:'', shipping_fee:'0', remark:'' }
const form = ref(Object.fromEntries(Object.keys(defaults).map(k => [k, props.quote?.[k] ?? defaults[k]])))
const newItem = () => ({product:'',product_model:'',dn:'',pressure:'',material:'',connection:'',actuator:'',
  technical_requirements:'',quantity:1,unit:'台',unit_price:'0',discount_percent:'0',tax_percent:'0'})
const items = ref(props.quote ? props.quote.items.map(i => Object.fromEntries(Object.keys(newItem()).map(k => [k,i[k] ?? '']))) : [newItem()])
const totals = computed(() => quoteAmounts(items.value, form.value.shipping_fee))
const busy = ref(false)
const error = ref('')
const guard = useEditProtection({ key: 'quotation:' + (props.quote?.quotation_id || 'new'), version: props.quote?.version || '',
  state: () => ({ form: form.value, items: items.value }),
  restore: saved => { if (saved.form && Array.isArray(saved.items)) { form.value = { ...form.value, ...saved.form }; items.value = saved.items.length ? saved.items.map(item => ({...newItem(), ...item})) : [newItem()] } },
  busy, close: () => emit('close') })
function chooseCustomer(customer) {
  if(customer) {
    form.value.delivery_address = customer.shipping_address || customer.address || ''
    form.value.payment_terms = customer.payment_terms || ''
  }
}
async function save() {
  if(busy.value) return
  busy.value = true
  error.value = ''
  try {
    const body = {...form.value,items:items.value}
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
  {key:'product',label:'产品',width:260,required:true,expand:true},
  {key:'product_model',label:'型号',width:120,maxlength:100},
  {key:'quantity',label:'数量',width:88,required:true,type:'number',min:1,max:2147483647,step:1,numeric:true},
  {key:'unit',label:'单位',width:64,required:true,maxlength:20},
  {key:'unit_price',label:'未税单价',width:112,required:true,inputmode:'decimal',numeric:true},
  {key:'discount_percent',label:'折扣率 %',width:84,required:true,inputmode:'decimal',numeric:true},
  {key:'tax_percent',label:'税率 %',width:84,required:true,inputmode:'decimal',numeric:true},
  {key:'net_amount',label:'未税金额',width:120,readonly:true,numeric:true},
]
function selectProduct(item, product) {
  item.product = product.product_name
  item.product_model = product.product_model || ''
  item.unit = product.unit || item.unit
}
function technicalStatus(item) {
  const count = technicalFields.filter(([key]) => String(item[key] || '').trim()).length
  return count ? '已填 '+count+'/6' : '未填写'
}
const technicalFields = [['dn','DN'],['pressure','公称压力'],['material','阀体材质'],['connection','连接方式'],['actuator','驱动方式'],['technical_requirements','技术要求']]
</script>
<template>
  <el-dialog class="crm-editor-dialog quote-editor-dialog" :model-value="true" width="min(1440px,96vw)" top="3vh" :before-close="guard.requestClose">
    <template #header="{titleId}"><div class="quote-document-heading">
      <h2 :id="titleId">{{quote ? '编辑报价草稿' : '新建报价'}}</h2><StatusLabel tone="neutral">草稿</StatusLabel>
      <AutoNumberField class="quote-identity" label="报价编号 / 版本" :value="quote ? quote.quotation_number+' / V'+quote.revision : undefined" placeholder="保存后自动生成 / V1" />
    </div></template>
    <form @submit.prevent="save" class="quote-editor">
      <EditorDraftNotice v-if="guard.draft.value" :guard="guard" />
      <div class="quote-document-scroll">
        <fieldset class="quote-head-fields" :disabled="busy"><legend>基础信息</legend>
          <label><span>客户 <span class="required-mark" aria-hidden="true">*</span></span>
            <CustomerPicker v-model="form.customer_id" :disabled="busy" :snapshot="quote?.customer_snapshot" @select="chooseCustomer" />
          </label>
          <label v-for="[key,label,type] in headerFields" :key="key"><span>{{label}} <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model="form[key]" :aria-label="label" :type="type" required :min="type==='date' && key!=='quote_date' ? form.quote_date : undefined" :maxlength="key==='owner_name' ? 100 : 200" />
          </label>
          <label>币种<input value="CNY 人民币" disabled aria-label="币种" /></label>
        </fieldset>
        <section class="quote-products" aria-labelledby="quote-line-title">
          <div class="quote-section-heading"><h3 id="quote-line-title">产品明细 <small>{{items.length}} 项产品</small></h3><span>人民币 · 未税单价</span></div>
          <EditableDocumentTable v-model:rows="items" :columns="columns" :new-row="newItem" :disabled="busy" :detail-status="technicalStatus">
            <template #cell-product="{row,index,disabled}"><QuotationProductPicker v-model="row.product" :label="'产品 '+(index+1)" :disabled="disabled" @select="selectProduct(row,$event)" /></template>
            <template #cell-net_amount="{index}"><output class="quote-line-amount" :aria-label="'未税金额 '+(index+1)">{{totals?.rows[index]?.net ?? '—'}}</output></template>
            <template #details="{row,index,disabled}">
              <div class="quote-technical-heading"><strong>产品 {{index+1}} · 技术规格</strong><span>仅编辑本行产品参数</span></div>
              <div class="quote-technical-fields">
                <label v-for="[key,label] in technicalFields" :key="key" :class="{'technical-wide':key==='technical_requirements'}"><span>{{label}}</span>
                  <textarea v-if="key==='technical_requirements'" v-model="row[key]" :disabled="disabled" rows="2" :aria-label="label+' '+(index+1)" />
                  <input v-else v-model="row[key]" :disabled="disabled" :maxlength="['dn','pressure'].includes(key) ? 50 : 100" :aria-label="label+' '+(index+1)" />
                </label>
              </div>
            </template>
          </EditableDocumentTable>
          <p class="quote-keyboard-hint">Tab / Enter 切换单元格，Alt + ↑↓ 切换产品行；技术规格可逐行展开。</p>
        </section>
        <fieldset class="quote-commercial-fields" :disabled="busy"><legend>商务与交付</legend>
          <label><span>运费（含税，元） <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.shipping_fee" inputmode="decimal" required aria-label="含税运费" /></label>
          <label>付款条件<input v-model="form.payment_terms" aria-label="付款条件" /></label>
          <label>交货地点<input v-model="form.delivery_address" aria-label="交货地点" /></label>
          <label class="quote-remark">报价备注<textarea v-model="form.remark" rows="2" aria-label="报价备注" /></label>
        </fieldset>
      </div>
      <footer class="quote-document-footer">
        <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
        <dl class="quote-summary" aria-label="报价金额汇总" aria-live="polite">
          <div class="quote-product-count"><dt>产品明细</dt><dd>{{items.length}} 项</dd></div>
          <div><dt>未税总额</dt><dd>{{totals?.net ?? '—'}}</dd></div><div><dt>税额合计</dt><dd>{{totals?.tax ?? '—'}}</dd></div>
          <div><dt>运费（含税）</dt><dd>{{form.shipping_fee || '—'}}</dd></div><div class="quote-grand-total"><dt>含税总额（元）</dt><dd>{{totals?.total ?? '—'}}</dd></div>
        </dl>
        <div class="quote-document-actions"><p class="quote-draft-state" role="status">{{guard.dirty.value ? guard.stored.value ? '草稿已保存在本标签页' : '修改尚未保存' : quote ? '已保存的报价草稿' : '尚未保存'}}<small v-if="!totals">请检查数量、单价、折扣、税率和运费格式</small></p>
          <div><el-button :disabled="busy" @click="guard.requestClose">取消</el-button><el-button type="primary" native-type="submit" :loading="busy" :disabled="!totals || !form.customer_id">保存草稿</el-button></div>
        </div>
      </footer>
    </form>
  </el-dialog>
</template>
