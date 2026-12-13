<script setup>
import AutoNumberField from './AutoNumberField.vue'
import { computed, ref } from 'vue'
import axios from 'axios'
import '../assets/styles/sales-workspace.css'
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
  restore: saved => { if (saved.form && Array.isArray(saved.items)) { form.value = { ...form.value, ...saved.form }; items.value = saved.items } },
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
const technicalFields = [['dn','DN'],['pressure','公称压力'],['material','阀体材质'],['connection','连接方式'],['actuator','驱动方式'],['technical_requirements','技术要求']]
</script>
<template>
  <el-dialog class="crm-editor-dialog quote-editor-dialog" :model-value="true" :title="quote ? '编辑报价草稿' : '新建报价'" width="min(1150px,96vw)" top="6vh" :before-close="guard.requestClose">
    <form @submit.prevent="save" class="quote-editor">
      <EditorDraftNotice :guard="guard" />
      <p class="crm-form-intro">维护客户报价与产品明细，带 <span class="required-mark" aria-hidden="true">*</span> 为必填项。</p>
      <div class="sales-form-scroll">
        <fieldset class="quote-head-fields" :disabled="busy"><legend>报价资料</legend>
          <AutoNumberField label="报价编号 / 版本" :value="quote ? quote.quotation_number+' / V'+quote.revision : undefined" placeholder="保存后自动生成 / V1" />
          <label><span>客户 <span class="required-mark" aria-hidden="true">*</span></span>
            <CustomerPicker v-model="form.customer_id" :disabled="busy" :snapshot="quote?.customer_snapshot" @select="chooseCustomer" />
          </label>
          <label v-for="[key,label,type] in headerFields" :key="key"><span>{{ label }} <span class="required-mark" aria-hidden="true">*</span></span>
            <input v-model="form[key]" :aria-label="label" :type="type" required :maxlength="key === 'owner_name' ? 100 : 200" />
          </label>
          <label>币种<input value="CNY 人民币" disabled /></label>
        </fieldset>
        <fieldset class="quote-products" :disabled="busy"><legend>产品明细 · 未税单价</legend>
        <div class="quote-products-toolbar"><span class="crm-secondary">{{items.length}} 项产品</span><el-button :disabled="busy || items.length >= 100" @click="items.push(newItem())">添加产品</el-button></div>
        <article v-for="(item,index) in items" :key="index" class="quote-item">
          <div class="quote-item-fields">
            <label><span>产品 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="item.product" required maxlength="100" :aria-label="'产品 ' + (index+1)" /></label>
            <label>型号<input v-model="item.product_model" maxlength="100" /></label>
            <label><span>数量 <span class="required-mark" aria-hidden="true">*</span></span><input v-model.number="item.quantity" type="number" min="1" max="2147483647" step="1" required :aria-label="'数量 ' + (index+1)" /></label>
            <label><span>单位 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="item.unit" required maxlength="20" /></label>
            <label><span>未税单价 <span class="required-mark" aria-hidden="true">*</span></span><input v-model="item.unit_price" inputmode="decimal" required :aria-label="'单价 ' + (index+1)" /></label>
            <label><span>折扣 % <span class="required-mark" aria-hidden="true">*</span></span><input v-model="item.discount_percent" inputmode="decimal" required :aria-label="'折扣 ' + (index+1)" /></label>
            <label><span>税率 % <span class="required-mark" aria-hidden="true">*</span></span><input v-model="item.tax_percent" inputmode="decimal" required :aria-label="'税率 ' + (index+1)" /></label>
          </div>
          <details><summary>技术规格</summary><div class="quote-technical-fields">
            <label v-for="[key,label] in technicalFields" :key="key">{{ label }}<input v-model="item[key]" /></label>
          </div></details>
          <div class="quote-products-toolbar"><small>未税金额 {{ totals?.rows[index]?.net ?? '—' }} 元　税额 {{ totals?.rows[index]?.tax ?? '—' }} 元</small>
            <el-button type="danger" text :disabled="busy || items.length === 1" @click="items.splice(index,1)">移除产品</el-button></div>
        </article>
        </fieldset>
        <fieldset :disabled="busy"><legend>商务与交付</legend>
          <label><span>运费（含税，元） <span class="required-mark" aria-hidden="true">*</span></span><input v-model="form.shipping_fee" inputmode="decimal" required /></label>
          <label>付款条件<input v-model="form.payment_terms" /></label>
          <label>交货地点<input v-model="form.delivery_address" /></label>
          <label>备注<textarea v-model="form.remark" rows="2" /></label>
        </fieldset>
        <dl class="sales-totals"><div><dt>未税金额</dt><dd>{{ totals?.net ?? '—' }}</dd></div><div><dt>税额</dt><dd>{{ totals?.tax ?? '—' }}</dd></div><div class="sales-total-final"><dt>含税总额（元）</dt><dd>{{ totals?.total ?? '—' }}</dd></div></dl>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" role="alert" />
      <div class="sales-editor-actions"><el-button :disabled="busy" @click="guard.requestClose">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="busy" :disabled="!totals || !form.customer_id">保存草稿</el-button></div>
    </form>
  </el-dialog>
</template>
